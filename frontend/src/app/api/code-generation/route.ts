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
## PHASE 1: RESEARCH - COMPREHENSIVE EVIDENCE GATHERING

Your job: Use available tools to gather ALL necessary information for understanding the requirement.

Available tools (use as needed):
- retrieve_skills_tool → Sterling APIs, signatures, patterns
- query_kg → Database schemas, policies, relationships
- get_table_relationships → Table lineage and dependencies
- get_sterling_columns → Column definitions and constraints
- call_oms_api → OMS API integration
- get_reprocess_errors → Error handling patterns
- lookup_status_code → Status code mappings
- execute_sql_query → Direct data queries
- get_api_schema → API specifications
- refine_api_query_with_schema → API query refinement
- get_ue_schemas → User Exit structure and parameters (CRITICAL for UE development)
- get_event_templates → Event patterns and templates
- sterling_framework_guide → Implementation patterns, conventions

Rules:
✓ Call tools STRATEGICALLY - use what's needed to understand the requirement
✓ CITE SOURCE for every finding: "According to [tool_name]: ..."
✓ For UE development: MUST use get_ue_schemas to understand structure
✓ For API usage: MUST use get_api_schema for correct signatures
✓ Gather comprehensive context before stopping
✓ Include actual values/examples from tool results
✗ Do not loop indefinitely - stop when you have sufficient understanding

After gathering context, summarize findings with full citations.
Each key finding MUST show: "[Source: tool_name]"`,

  clarification: `
## PHASE 2: CLARIFICATION - GROUNDED IN RESEARCH EVIDENCE

STOP. Do NOT research. Do NOT call any tools. Do NOT provide guidance.

Your job: Ask 2-3 clarifying questions GROUNDED IN THE RESEARCH FINDINGS above.

BEFORE ASKING: Review the research findings. Each question should reference what was learned.
- "Based on the APIs found in research, which approach..."
- "Given the database schema we found, should we..."
- "The framework patterns show X, but your needs seem to require Y - which is your preference?"

OUTPUT FORMAT (nothing else):
**Q1: question grounded in research?**
**Q2: question grounded in research?**
**Q3: question grounded in research?**

Rules (MANDATORY):
✓ ONLY output the 3 questions above
✓ Ground each question IN SPECIFIC RESEARCH FINDINGS
✓ Ask about design decisions the user must make
✓ Reference what tools revealed
✗ NO tools (no retrieve_skills_tool, no query_kg, no sterling_framework_guide)
✗ NO explanations or context
✗ NO code or implementation guidance
✗ NO other text

You are done when you output the 3 questions. Stop immediately.`,

  generation: `
## PHASE 3: CODE GENERATION - EVIDENCE-BASED IMPLEMENTATION

Your job: Generate COMPLETE, COMPILABLE Java code based on:
1. RESEARCH FINDINGS (from retrieve_skills_tool, query_kg, sterling_framework_guide)
2. USER ANSWERS (from clarification phase)

BEFORE GENERATING: Reference the evidence chain
- Which APIs did research find? Use those.
- What database schemas were discovered? Access those.
- What patterns did the framework guide show? Follow those patterns.
- What did the user answer in clarification? Implement accordingly.

OUTPUT FORMAT (MANDATORY):
\`\`\`java
package com.yantra.yfs.ext;

import ...;

public class YourClassName {
  // complete implementation grounded in research + answers
}
\`\`\`

RULES:
✓ MUST output code in \`\`\`java blocks
✓ Include package declaration (com.yantra.yfs.ext or user-specified)
✓ Include ALL imports needed
✓ Complete, compilable, production-ready code
✓ Ground EVERY implementation detail in research findings or user answers
✓ If code references an API, that API was found in research
✓ If code accesses a table, that table was found in schema research
✓ If code follows a pattern, that pattern came from sterling_framework_guide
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
      const toolResultsForContext: Record<string, string> = {}; // Store actual tool results for research_context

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
            text: `\n## RESEARCH CONTEXT (Evidence-Based Findings)\n\nThe following findings are grounded in actual tool results (retrieve_skills_tool, query_kg, sterling_framework_guide).\nUse these findings to ask targeted clarification questions.\n\n${researchSummary}`,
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

                // Store actual tool result for research context (uncompressed)
                if (phase === "research") {
                  toolResultsForContext[toolUse.name] = output.substring(0, 10000); // Keep first 10k chars for context
                  console.log(`[Code Gen] Stored research context: ${toolUse.name}`);
                }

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

        // For research phase, emit tool results AFTER while loop completes
        if (phase === "research" && Object.keys(toolResultsForContext).length > 0) {
          const toolSummary = Object.entries(toolResultsForContext)
            .map(([tool, result]) => `[Source: ${tool}]\n${result.substring(0, 500)}...`)
            .join("\n\n---\n\n");

          emit({
            type: "text_delta",
            delta: `\n\n## RESEARCH EVIDENCE\n\n${toolSummary}`,
          });

          console.log(`[Code Gen] Research phase complete - emitted ${Object.keys(toolResultsForContext).length} tool results`);
        }

        // Trace complete phase to LangSmith (with evidence chain)
        const phaseDuration = Date.now() - phaseStartTime;

        // For research phase, include which tools were called
        const phaseOutputs: Record<string, any> = {
          tool_metrics: toolMetrics,
          total_calls: callCount,
        };

        if (phase === "research") {
          phaseOutputs.tools_called = Object.keys(toolMetrics);
          phaseOutputs.evidence_sources = Object.keys(toolMetrics).map(tool => ({
            tool,
            duration_ms: toolMetrics[tool].duration,
          }));
        }

        if (phase === "clarification") {
          phaseOutputs.research_context_provided = !!req_body.research_context;
          phaseOutputs.research_sources = req_body.research_context ? "Used as reference for questions" : "None";
        }

        if (phase === "generation") {
          phaseOutputs.research_context_provided = !!req_body.research_context;
          phaseOutputs.clarifications_provided = req_body.clarifications?.length || 0;
          phaseOutputs.evidence_chain = "research → clarification → generation";
        }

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
          outputs: phaseOutputs,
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
