import type { Tool, MessageParam, ToolUseBlock } from "@anthropic-ai/sdk/resources/messages.js";
import { anthropic, MODEL } from "@/lib/anthropic";
import { getMCPClient, resetMCPClient } from "@/lib/mcp-client";
import type { StreamEvent } from "@/lib/types";
import { structureToolResult } from "@/lib/tool-results";
import { tracer } from "@/lib/langsmith-trace";

export const maxDuration = 300;

// ============================================================================
// TYPE DEFINITIONS - Explicit Phase Passing
// ============================================================================

type CodeGenPhase = "research" | "clarification" | "generation";

interface CodeGenerationRequest {
  messages: Array<{ role: "user" | "assistant"; content: string }>;
  phase?: CodeGenPhase;
  session_id?: string;
  research_context?: Record<string, any>;
  clarifications?: Array<{ question: string; answer: string }>;
}

// ============================================================================
// TOOL RESULT CACHING - Instead of Tool Blocking
// ============================================================================

class ToolResultCache {
  private cache = new Map<string, string>();

  getCacheKey(toolName: string, input: unknown): string {
    return `${toolName}:${JSON.stringify(input)}`;
  }

  has(key: string): boolean {
    return this.cache.has(key);
  }

  get(key: string): string | undefined {
    return this.cache.get(key);
  }

  set(key: string, value: string): void {
    this.cache.set(key, value);
  }

  clear(): void {
    this.cache.clear();
  }
}

// ============================================================================
// UTILITIES
// ============================================================================

function send(controller: ReadableStreamDefaultController, event: StreamEvent, encoder: TextEncoder) {
  controller.enqueue(encoder.encode(`data: ${JSON.stringify(event)}\n\n`));
}

function makeTimer() {
  const start = performance.now();
  let last = start;
  return (label: string) => {
    const now = performance.now();
    const step = (now - last).toFixed(0);
    const total = (now - start).toFixed(0);
    console.log(`[Code Gen] ${label.padEnd(40)} step: ${step.padStart(6)}ms  total: ${total.padStart(6)}ms`);
    last = now;
  };
}

function mcpToolToAnthropic(mcpTool: { name: string; description?: string; inputSchema: unknown }): Tool {
  return {
    name: mcpTool.name,
    description: mcpTool.description ?? "",
    input_schema: mcpTool.inputSchema as Tool["input_schema"],
  };
}

// ============================================================================
// SYSTEM PROMPT - Clean, Phase-Aware
// ============================================================================

const SYSTEM_PROMPT = `You are a Java code generation expert for Sterling framework projects.

Your job: Research → Ask clarifying questions → Generate code

PHASE INSTRUCTIONS WILL BE PROVIDED SEPARATELY IN THIS REQUEST.
Follow the phase exactly as specified. Do not deviate.

## General Rules

1. All generated Java code MUST include package declaration at the top
2. Use ONLY Sterling APIs and patterns you verify through tools
3. Code must be complete and compilable (not templates or pseudocode)
4. Ask clarifying questions in format: **Q1: question?** **Q2: question?** **Q3: question?**
5. When tools are available and you're not sure, call them rather than guessing`;

// ============================================================================
// PHASE-SPECIFIC SYSTEM PROMPTS
// ============================================================================

const PHASE_PROMPTS: Record<CodeGenPhase, string> = {
  research: `
## PHASE 1: RESEARCH

Call EXACTLY these 3 tools, ONE TIME EACH (any order):
1. retrieve_skills_tool → Sterling APIs, signatures, patterns
2. query_kg → Database schemas, policies, relationships
3. sterling_framework_guide → Implementation patterns, conventions

Rules:
✓ Each tool called exactly once (caching handles duplicates)
✓ Gather full context before stopping
✗ Do not loop or re-call tools

After you've called all 3 tools, you're done with research phase. Summarize findings.`,

  clarification: `
## PHASE 2: CLARIFICATION - ASK QUESTIONS ONLY

STOP. Do NOT research. Do NOT call any tools. Do NOT provide guidance.

Your job: Ask 2-3 clarifying questions to narrow down the implementation.

OUTPUT FORMAT (nothing else):
**Q1: question?**
**Q2: question?**
**Q3: question?**

Rules (MANDATORY):
✓ ONLY output the 3 questions above
✓ Ask about design decisions the user must make
✓ Refer to research findings already gathered
✗ NO tools (no retrieve_skills_tool, no query_kg, no sterling_framework_guide)
✗ NO explanations or context
✗ NO code or implementation guidance
✗ NO other text

You are done when you output the 3 questions. Stop immediately.`,

  generation: `
## PHASE 3: CODE GENERATION

Your job: Generate COMPLETE, COMPILABLE Java code based on research + user answers.

OUTPUT FORMAT (MANDATORY):
\`\`\`java
package com.yantra.yfs.ext;

import ...;

public class YourClassName {
  // complete implementation
}
\`\`\`

RULES:
✓ MUST output code in \`\`\`java blocks
✓ Include package declaration (com.yantra.yfs.ext or user-specified)
✓ Include ALL imports needed
✓ Complete, compilable, production-ready code
✓ Ground implementation in research findings + user answers
✓ MAY call verification tools to validate your code
✗ Do NOT call tools to gather new information (only verify generation)
✗ Do NOT ask questions
✗ Do NOT provide guidance or explanations - ONLY CODE

Generate now. You're done when the last \`\`\` closes.`,
};

// ============================================================================
// ROUTE HANDLER
// ============================================================================

export async function POST(req: Request) {
  let body: any;
  const contentType = req.headers.get("content-type");

  try {
    if (!contentType?.includes("application/json")) {
      return new Response(JSON.stringify({ error: "Content-Type must be application/json" }), {
        status: 400,
        headers: { "Content-Type": "application/json" },
      });
    }

    const text = await req.text();
    if (!text) {
      return new Response(JSON.stringify({ error: "Request body cannot be empty" }), {
        status: 400,
        headers: { "Content-Type": "application/json" },
      });
    }

    body = JSON.parse(text);
  } catch (e) {
    return new Response(JSON.stringify({ error: `Invalid JSON: ${e instanceof Error ? e.message : String(e)}` }), {
      status: 400,
      headers: { "Content-Type": "application/json" },
    });
  }

  if (!body.messages || !Array.isArray(body.messages)) {
    return new Response(JSON.stringify({ error: "messages array is required" }), {
      status: 400,
      headers: { "Content-Type": "application/json" },
    });
  }

  const req_body = body as CodeGenerationRequest;
  const phase = req_body.phase || "research";
  const encoder = new TextEncoder();

  const stream = new ReadableStream({
    async start(controller) {
      const emit = (event: StreamEvent) => send(controller, event, encoder);
      const timer = makeTimer();
      const toolCache = new ToolResultCache();
      const sessionId = req_body.session_id || `session-${Date.now()}`;
      const phaseStartTime = Date.now();
      const toolMetrics: Record<string, { duration: number; tokens?: number }> = {};

      try {
        // Get MCP client and tools
        let mcp: any = await getMCPClient();
        let mcpTools: any[];
        try {
          ({ tools: mcpTools } = await mcp.listTools());
        } catch {
          await resetMCPClient();
          mcp = await getMCPClient();
          ({ tools: mcpTools } = await mcp.listTools());
        }
        timer(`MCP ready + tools listed (${mcpTools.length})`);

        const anthropicTools = mcpTools.map(mcpToolToAnthropic);

        // Tools per phase (per architectural plan)
        let phaseTools = anthropicTools;
        if (phase === "clarification") {
          // Clarification phase: NO tools. Claude must ask questions, not research.
          phaseTools = [];
        } else if (phase === "generation") {
          // Generation phase: NO tools. Claude has research context + user answers.
          // Must generate code, not call more tools.
          phaseTools = [];
          console.log(`[Code Gen] Generation phase - tools disabled (no tools available)`);
        }

        // Build system prompt with phase-specific instructions
        const systemBlocks: any[] = [
          { type: "text" as const, text: SYSTEM_PROMPT, cache_control: { type: "ephemeral" as const } },
          { type: "text" as const, text: PHASE_PROMPTS[phase] },
        ];

        // For clarification phase, inject research context so Claude knows what was found
        if (phase === "clarification" && req_body.research_context) {
          const researchSummary = JSON.stringify(req_body.research_context, null, 2);
          systemBlocks.push({
            type: "text" as const,
            text: `\n## RESEARCH CONTEXT (Already Gathered)\n\n${researchSummary}`,
          });
        }

        timer("System prompt loaded");

        const cachedTools: Tool[] =
          phaseTools.length > 0
            ? [
                ...phaseTools.slice(0, -1),
                { ...phaseTools[phaseTools.length - 1], cache_control: { type: "ephemeral" as const } },
              ]
            : phaseTools;

        // Prepare messages - keep lean history (~6 messages, ~500 tokens)
        // Research phase doesn't need long history; keep it brief to save tokens for large tool results
        const messagesToUse = req_body.messages.slice(-6);

        const anthropicMessages: MessageParam[] = messagesToUse.map((m, i) => {
          const isHistoryBoundary = i === messagesToUse.length - 2 && messagesToUse.length > 1;
          if (isHistoryBoundary && typeof m.content === "string" && m.content.trim().length > 0) {
            return {
              role: m.role,
              content: [{ type: "text" as const, text: m.content, cache_control: { type: "ephemeral" as const } }],
            };
          }
          return { role: m.role, content: m.content };
        });

        // Research phase: max 1 call (gather tools)
        // Clarification phase: max 2 calls per question
        // Generation phase: max 2 calls (generate + optional verification)
        let callCount = 0;
        const MAX_CALLS_PER_PHASE = 1;

        while (callCount < MAX_CALLS_PER_PHASE) {
          callCount++;
          console.log(`[Code Gen] Phase: ${phase}, Call: ${callCount}`);

          const callStartTime = Date.now();

          const streamResponse = anthropic.messages.stream({
            model: MODEL,
            max_tokens: 16000,
            tools: cachedTools,
            system: systemBlocks,
            messages: anthropicMessages,
          });

          const toolUseBlocks: ToolUseBlock[] = [];
          const toolInputBuffers = new Map<string, string>();
          const toolUseBlockIds: string[] = [];

          // Collect streaming events
          for await (const event of streamResponse) {
            if (event.type === "content_block_start") {
              if (event.content_block.type === "tool_use") {
                const { id, name } = event.content_block;
                toolInputBuffers.set(id, "");
                toolUseBlockIds.push(id);
                emit({
                  type: "tool_start",
                  toolName: name,
                  toolCallId: id,
                  input: {},
                });
              }
            } else if (event.type === "content_block_delta") {
              if (event.delta.type === "text_delta") {
                emit({
                  type: "text_delta",
                  delta: event.delta.text,
                });
              } else if (event.delta.type === "input_json_delta") {
                const blockId = toolUseBlockIds[toolUseBlockIds.length - 1];
                if (blockId) {
                  toolInputBuffers.set(blockId, (toolInputBuffers.get(blockId) ?? "") + event.delta.partial_json);
                }
              }
            }
          }

          // Get final message
          const finalMessage = await streamResponse.finalMessage();
          const contentBlocks = finalMessage.content || [];

          // Extract tool use blocks
          for (const block of contentBlocks) {
            if (block.type === "tool_use") {
              toolUseBlocks.push(block as ToolUseBlock);
            }
          }

          const claudeCallDuration = Date.now() - callStartTime;

          // Trace Claude API call to LangSmith
          await tracer.logSpan({
            name: `Claude API: ${phase} (call ${callCount})`,
            runType: "llm",
            inputs: {
              model: MODEL,
              phase,
              messages_count: anthropicMessages.length,
              tools_available: cachedTools.length,
            },
            outputs: {
              stop_reason: finalMessage.stop_reason,
              content_blocks: contentBlocks.length,
              tool_calls: toolUseBlocks.length,
            },
            durationMs: claudeCallDuration,
          });

          timer(`Claude call done (${callCount})`);

          // Add to message history - always add ALL blocks (text + tool_use)
          // This ensures tool_use blocks stay paired with tool_result blocks
          if (contentBlocks.length > 0) {
            anthropicMessages.push({
              role: "assistant",
              content: contentBlocks,
            });
          }

          // If no tool calls, we're done
          if (toolUseBlocks.length === 0) {
            console.log(`[Code Gen] No tool calls - phase complete`);

            // Debug: Log what Claude returned for generation phase
            if (phase === "generation") {
              const textBlocks = contentBlocks.filter((b: any) => b.type === "text");
              if (textBlocks.length > 0) {
                const firstText = (textBlocks[0] as any).text || "";
                const msg = `Generation response (first 500 chars): ${firstText.substring(0, 500)}`;
                console.log(`[Code Gen] ${msg}`);
                emit({
                  type: "text_delta",
                  delta: `\n[DEBUG] ${msg}\n`,
                });
                emit({
                  type: "text_delta",
                  delta: `[DEBUG] Full response length: ${firstText.length}\n`,
                });
              } else {
                emit({
                  type: "text_delta",
                  delta: `\n[DEBUG] ERROR: No text blocks in generation response. Content blocks: ${JSON.stringify(contentBlocks)}\n`,
                });
              }
            }

            emit({ type: "message_stop" });
            break;
          }

          // Execute tools with caching
          const toolResults: { type: "tool_result"; tool_use_id: string; content: string }[] = [];

          for (const toolUse of toolUseBlocks) {
            const cacheKey = toolCache.getCacheKey(toolUse.name, toolUse.input);

            if (toolCache.has(cacheKey)) {
              // Return cached result
              const cachedOutput = toolCache.get(cacheKey)!;
              console.log(`[Code Gen] Tool (cached): ${toolUse.name}`);

              emit({
                type: "tool_end",
                toolCallId: toolUse.id,
                output: `[Cached result] ${cachedOutput.substring(0, 200)}...`,
              });

              toolResults.push({
                type: "tool_result",
                tool_use_id: toolUse.id,
                content: cachedOutput,
              });
            } else {
              // First call - execute and cache
              try {
                const toolStartTime = Date.now();

                const toolResult = await mcp.callTool({
                  name: toolUse.name,
                  arguments: toolUse.input as Record<string, unknown>,
                });

                const toolDuration = Date.now() - toolStartTime;
                toolMetrics[toolUse.name] = { duration: toolDuration };

                const output = typeof toolResult === "string" ? toolResult : JSON.stringify(toolResult);
                toolCache.set(cacheKey, output);

                const structuredResult = structureToolResult(toolUse.name, toolResult);
                let finalOutput =
                  typeof structuredResult === "string" ? structuredResult : JSON.stringify(structuredResult);

                // Store full output for LangSmith tracing (analysis + optimization)
                const fullOutputForTracing = finalOutput;

                // Compress large tool results to stay under token limit for Claude
                // Keep first 5000 chars of result to preserve key information
                if (finalOutput.length > 5000) {
                  finalOutput = finalOutput.substring(0, 5000) + "\n... [result truncated for token limit]";
                  console.log(`[Code Gen] Tool result compressed: ${toolUse.name} from ${output.length} to ${finalOutput.length} chars`);
                }

                emit({
                  type: "tool_end",
                  toolCallId: toolUse.id,
                  output: finalOutput,
                });

                toolResults.push({
                  type: "tool_result",
                  tool_use_id: toolUse.id,
                  content: finalOutput,
                });

                // Trace tool execution to LangSmith (with FULL uncompressed data for analysis)
                await tracer.logSpan({
                  name: `Tool: ${toolUse.name}`,
                  runType: "tool",
                  inputs: { tool: toolUse.name, input: toolUse.input },
                  outputs: {
                    full_result: fullOutputForTracing,  // Full data for analysis
                    result_length: fullOutputForTracing.length,
                    compressed_length: finalOutput.length,
                    was_compressed: fullOutputForTracing.length > finalOutput.length,
                  },
                  durationMs: toolDuration,
                });

                timer(`Tool: ${toolUse.name}`);
              } catch (error) {
                const errorMsg = error instanceof Error ? error.message : String(error);

                emit({
                  type: "tool_error",
                  toolCallId: toolUse.id,
                  error: errorMsg,
                });

                toolResults.push({
                  type: "tool_result",
                  tool_use_id: toolUse.id,
                  content: `Error: ${errorMsg}`,
                });

                timer(`Tool error: ${toolUse.name}`);
              }
            }
          }

          // Add tool results to message history
          if (toolResults.length > 0) {
            anthropicMessages.push({
              role: "user",
              content: toolResults as any,
            });
          }
        }

        // Trace complete phase to LangSmith
        const phaseDuration = Date.now() - phaseStartTime;
        await tracer.logSpan({
          name: `Code Generation Phase: ${phase}`,
          runType: "chain",
          inputs: {
            phase,
            session_id: sessionId,
            initial_messages: req_body.messages.length,
            research_context: !!req_body.research_context,
            clarifications: req_body.clarifications?.length || 0,
          },
          outputs: {
            tool_metrics: toolMetrics,
            total_calls: callCount,
          },
          durationMs: phaseDuration,
        });

        controller.close();
      } catch (error) {
        console.error("[Code Gen API] Stream error:", error);
        const errorMsg = error instanceof Error ? error.message : String(error);

        // Trace error to LangSmith
        await tracer.logSpan({
          name: `Code Generation Phase: ${phase} (ERROR)`,
          runType: "chain",
          inputs: { phase, session_id: sessionId },
          error: errorMsg,
          durationMs: Date.now() - phaseStartTime,
        });

        emit({
          type: "error",
          message: errorMsg,
        });
        controller.close();
      } finally {
        resetMCPClient();
      }
    },
  });

  return new Response(stream, {
    headers: {
      "Content-Type": "text/event-stream",
      "Cache-Control": "no-cache",
      "Connection": "keep-alive",
    },
  });
}
