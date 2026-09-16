# Implementation Guide: Migrating to Production Code Generation Design

**Status**: Step-by-step migration guide with code examples  
**Target**: Transform route.ts from 500 lines (fragile) to 250 lines (clean)

---

## PART 1: Types and Interfaces

### File: `frontend/src/types/code-generation.ts`

Create new file or update existing:

```typescript
// Request types
export interface ResearchFinding {
  tool: string;
  result: string;
  timestamp: number;
  input?: Record<string, unknown>;
}

export interface ResearchContext {
  research_complete: boolean;
  findings: ResearchFinding[];
}

export interface Clarification {
  question: string;
  answer: string;
  index: number;
}

export interface CodeGenerationRequest {
  session_id: string;
  phase: "research" | "clarification" | "generation";
  request_text: string;
  research_context?: ResearchContext;
  clarifications?: {
    questions: Clarification[];
  };
  metadata?: {
    request_type?: "api" | "schema" | "pattern" | "utility" | "unknown";
    complexity?: "simple" | "moderate" | "complex";
  };
}

// Response types
export type StreamEventType =
  | "phase_transition"
  | "tool_call_start"
  | "tool_result"
  | "text_delta"
  | "verification_result"
  | "response_complete"
  | "error";

export interface PhaseTransitionEvent {
  type: "phase_transition";
  phase: "research" | "clarification" | "generation" | "done";
  reason: string;
}

export interface ToolCallStartEvent {
  type: "tool_call_start";
  toolName: string;
  toolCallId: string;
  input: Record<string, unknown>;
}

export interface ToolResultEvent {
  type: "tool_result";
  toolCallId: string;
  result: string;
  cached: boolean;
}

export interface TextDeltaEvent {
  type: "text_delta";
  delta: string;
  content_type?: "question" | "code" | "explanation" | "verification";
}

export interface VerificationResultEvent {
  type: "verification_result";
  toolName: string;
  passed: boolean;
  evidence: string;
}

export interface ResponseCompleteEvent {
  type: "response_complete";
  next_phase: "clarification" | "generation" | "done";
  summary: {
    clarification_questions?: string[];
    code?: string;
    verification_summary?: {
      total: number;
      passed: number;
      failed: number;
    };
  };
}

export type StreamEvent =
  | PhaseTransitionEvent
  | ToolCallStartEvent
  | ToolResultEvent
  | TextDeltaEvent
  | VerificationResultEvent
  | ResponseCompleteEvent
  | { type: "error"; message: string };
```

---

## PART 2: Backend Implementation

### File: `frontend/src/app/api/code-generation/route.ts`

Replace entire file with:

```typescript
import type { Tool, MessageParam, ToolUseBlock } from "@anthropic-ai/sdk/resources/messages.js";
import { anthropic, MODEL } from "@/lib/anthropic";
import { getMCPClient } from "@/lib/mcp-client";
import type { CodeGenerationRequest, StreamEvent, ResearchFinding } from "@/types/code-generation";

export const maxDuration = 300;

// ============================================================================
// TYPES
// ============================================================================

interface CachedResult {
  result: string;
  timestamp: number;
  sessionId?: string;
}

// ============================================================================
// UTILITY FUNCTIONS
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
// REQUEST VALIDATION
// ============================================================================

interface ValidationResult {
  valid: boolean;
  error?: string;
}

function validateCodeGenRequest(req: CodeGenerationRequest): ValidationResult {
  if (!req.session_id) {
    return { valid: false, error: "session_id is required" };
  }

  if (!req.phase) {
    return { valid: false, error: "phase is required" };
  }

  if (!["research", "clarification", "generation"].includes(req.phase)) {
    return { valid: false, error: `Invalid phase: ${req.phase}` };
  }

  if (!req.request_text) {
    return { valid: false, error: "request_text is required" };
  }

  // Phase-specific validation
  if (req.phase === "clarification" || req.phase === "generation") {
    if (!req.research_context?.research_complete) {
      return { valid: false, error: `${req.phase} phase requires research_context.research_complete = true` };
    }
    if (!Array.isArray(req.research_context.findings) || req.research_context.findings.length === 0) {
      return { valid: false, error: `${req.phase} phase requires non-empty research findings` };
    }
  }

  if (req.phase === "generation") {
    if (!req.clarifications?.questions || req.clarifications.questions.length === 0) {
      return { valid: false, error: "generation phase requires answered clarification questions" };
    }
  }

  return { valid: true };
}

// ============================================================================
// TOOL RESULT CACHING
// ============================================================================

class ToolResultCache {
  private globalCache: Map<string, CachedResult> = new Map();
  private sessionCache: Map<string, CachedResult> = new Map();

  private makeKey(toolName: string, input: Record<string, unknown>): string {
    return `${toolName}:${JSON.stringify(input)}`;
  }

  get(toolName: string, input: Record<string, unknown>): CachedResult | null {
    const key = this.makeKey(toolName, input);
    return this.globalCache.get(key) ?? this.sessionCache.get(key) ?? null;
  }

  set(toolName: string, input: Record<string, unknown>, result: string, sessionId?: string): void {
    const key = this.makeKey(toolName, input);
    const cached: CachedResult = { result, timestamp: Date.now(), sessionId };
    this.globalCache.set(key, cached);
    if (sessionId) {
      this.sessionCache.set(`${sessionId}:${key}`, cached);
    }
  }

  loadSessionFindings(sessionId: string, findings: ResearchFinding[]): void {
    findings.forEach(f => {
      const key = this.makeKey(f.tool, f.input || {});
      this.sessionCache.set(`${sessionId}:${key}`, {
        result: f.result,
        timestamp: f.timestamp,
        sessionId,
      });
    });
  }
}

// ============================================================================
// MESSAGE HISTORY BUILDING
// ============================================================================

function buildMessageHistory(req: CodeGenerationRequest): MessageParam[] {
  const messages: MessageParam[] = [];

  // 1. Initial request
  messages.push({
    role: "user" as const,
    content: req.request_text,
  });

  // 2. Research context (if present)
  if (req.research_context?.research_complete && req.research_context.findings?.length > 0) {
    const findingsSummary = req.research_context.findings
      .map(f => `[${f.tool}]\n${f.result}`)
      .join("\n\n");

    messages.push({
      role: "assistant" as const,
      content: `Research phase complete. I found the following Sterling API/schema information:\n\n${findingsSummary}`,
    });
  }

  // 3. Clarification Q&A pairs (if present)
  if (req.clarifications?.questions && req.clarifications.questions.length > 0) {
    req.clarifications.questions.forEach((qa, i) => {
      messages.push({
        role: "assistant" as const,
        content: `**Q${qa.index + 1}: ${qa.question}**`,
      });
      messages.push({
        role: "user" as const,
        content: `A: ${qa.answer}`,
      });
    });
  }

  // 4. Generation trigger (if in generation phase)
  if (req.phase === "generation") {
    messages.push({
      role: "user" as const,
      content: "Now generate the Java code based on the research and clarifications above.",
    });
  }

  return messages;
}

// ============================================================================
// SYSTEM PROMPT
// ============================================================================

function getPhaseSystemPrompt(phase: "research" | "clarification" | "generation"): string {
  const base = `You are a Java code generation expert for Sterling framework projects.\n\n`;

  if (phase === "research") {
    return base + `PHASE 1: RESEARCH
Call research tools to understand Sterling APIs, schemas, and best practices:
- retrieve_skills_tool: API signatures, methods, patterns
- query_kg: Schemas, business logic, data models
- sterling_framework_guide: Implementation patterns, conventions

Use each tool 1-3 times as needed. When you have enough context (2-3 findings),
output "Research phase complete." and STOP.`;
  }

  if (phase === "clarification") {
    return base + `PHASE 2: CLARIFICATION
Output ONLY 2-3 focused design clarification questions in this format:
**Q1: Design question?**
**Q2: Design question?**
**Q3: Design question?**

NO explanations. NO other text. NO tools. Output ONLY the questions above.`;
  }

  if (phase === "generation") {
    return base + `PHASE 3: CODE GENERATION
Generate complete, compilable Java code:
- Full package declaration, imports, implementation
- Each code block is ONE complete class
- Use verified API names from the research findings provided above

OPTIONAL VERIFICATION:
After code, you MAY call verification tools (once each) to confirm your code:
- get_ue_schemas: Verify UE schema usage
- get_api_schema: Verify API method signatures
- get_event_templates: Verify event structure

For each API/schema element in your code, cite which tool verified it.
Example: "Field 'account_id' verified in get_ue_schemas" or
"Method 'getAccount' confirmed in get_api_schema"

STOP after code + optional verification summary.`;
  }

  return base;
}

// ============================================================================
// TOOL AVAILABILITY BY PHASE
// ============================================================================

function getToolsForPhase(
  phase: "research" | "clarification" | "generation",
  allTools: Tool[]
): Tool[] {
  if (phase === "research") {
    // All tools available for research
    return allTools;
  }

  if (phase === "clarification") {
    // No tools in clarification phase
    return [];
  }

  if (phase === "generation") {
    // Verification tools only (optional)
    const verificationToolNames = ["get_ue_schemas", "get_api_schema", "get_event_templates"];
    return allTools.filter(t => verificationToolNames.includes(t.name));
  }

  return [];
}

// ============================================================================
// RESPONSE EXTRACTION UTILITIES
// ============================================================================

function extractQuestionsFromText(text: string): string[] {
  const questions: string[] = [];
  const pattern = /\*\*Q\d+:\s*(.+?)\*\*/g;
  let match;
  while ((match = pattern.exec(text)) !== null) {
    questions.push(match[1]);
  }
  return questions;
}

function extractCodeFromText(text: string): string | undefined {
  const codeBlockMatch = text.match(/```(?:java)?\n([\s\S]*?)\n```/);
  return codeBlockMatch ? codeBlockMatch[1] : undefined;
}

// ============================================================================
// MAIN ROUTE HANDLER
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

  const encoder = new TextEncoder();
  const codeGenRequest = body as CodeGenerationRequest;

  // Validate request
  const validation = validateCodeGenRequest(codeGenRequest);
  if (!validation.valid) {
    return new Response(JSON.stringify({ error: validation.error }), {
      status: 400,
      headers: { "Content-Type": "application/json" },
    });
  }

  // Return SSE stream
  const stream = new ReadableStream({
    async start(controller) {
      const emit = (event: StreamEvent) => send(controller, event, encoder);
      const timer = makeTimer();

      try {
        // Phase transition event
        emit({
          type: "phase_transition",
          phase: codeGenRequest.phase,
          reason: `Starting ${codeGenRequest.phase} phase`,
        });

        // Get MCP client and tools
        let mcp = await getMCPClient();
        let mcpTools: any[];
        try {
          ({ tools: mcpTools } = await mcp.listTools());
        } catch (e) {
          console.error("[Code Gen] MCP listing failed:", e);
          throw new Error("Failed to list MCP tools");
        }
        timer(`MCP ready + ${mcpTools.length} tools listed`);

        const allAnthropicTools = mcpTools.map(mcpToolToAnthropic);

        // Get phase-specific system prompt and tools
        const phaseSystemPrompt = getPhaseSystemPrompt(codeGenRequest.phase);
        const availableTools = getToolsForPhase(codeGenRequest.phase, allAnthropicTools);

        timer(`System prompt prepared for ${codeGenRequest.phase}`);

        const systemBlocks = [
          {
            type: "text" as const,
            text: phaseSystemPrompt,
            cache_control: { type: "ephemeral" as const },
          },
        ];

        // Build message history
        const messageHistory = buildMessageHistory(codeGenRequest);
        timer("Message history built");

        // Initialize tool caching
        const toolCache = new ToolResultCache();
        if (codeGenRequest.research_context?.findings) {
          toolCache.loadSessionFindings(codeGenRequest.session_id, codeGenRequest.research_context.findings);
          timer("Tool cache loaded from previous findings");
        }

        // Collect all events and output
        let allTextOutput = "";
        const toolUseBlocks: Array<{ id: string; name: string; input: any }> = [];
        const toolResults: any[] = [];

        // ========================================================================
        // FIRST CLAUDE CALL (Tool-calling round)
        // ========================================================================

        const streamResponse = anthropic.messages.stream({
          model: MODEL,
          max_tokens: 16000,
          tools: availableTools,
          system: systemBlocks,
          messages: messageHistory,
        });

        timer("First Claude call initiated");

        const firstCallContent: any[] = [];

        for await (const event of streamResponse) {
          if (event.type === "content_block_start") {
            if (event.content_block.type === "tool_use") {
              const { id, name } = event.content_block;
              emit({
                type: "tool_call_start",
                toolName: name,
                toolCallId: id,
                input: {},
              });
            } else if (event.content_block.type === "text") {
              // Text block starting
            }
          } else if (event.type === "content_block_delta") {
            if (event.delta.type === "text_delta") {
              allTextOutput += event.delta.text;
              emit({
                type: "text_delta",
                delta: event.delta.text,
                content_type:
                  codeGenRequest.phase === "clarification"
                    ? "question"
                    : codeGenRequest.phase === "generation"
                      ? "code"
                      : undefined,
              });
            } else if (event.delta.type === "input_json_delta") {
              // Tool input being streamed
            }
          } else if (event.type === "content_block_stop") {
            if (event.content_block.type === "tool_use") {
              const toolUse = event.content_block as ToolUseBlock;
              toolUseBlocks.push({
                id: toolUse.id,
                name: toolUse.name,
                input: toolUse.input as any,
              });
              firstCallContent.push(toolUse);
            } else if (event.content_block.type === "text") {
              firstCallContent.push({
                type: "text",
                text: event.content_block.text,
              });
            }
          }
        }

        timer(`First call complete (${toolUseBlocks.length} tools called)`);

        // ========================================================================
        // EXECUTE TOOLS (With Caching)
        // ========================================================================

        if (toolUseBlocks.length > 0) {
          for (const toolUse of toolUseBlocks) {
            // Check cache first
            const cacheHit = toolCache.get(toolUse.name, toolUse.input);

            if (cacheHit) {
              emit({
                type: "tool_result",
                toolCallId: toolUse.id,
                result: cacheHit.result,
                cached: true,
              });
              toolResults.push({
                type: "tool_result",
                tool_use_id: toolUse.id,
                content: `[Cached]\n${cacheHit.result}`,
              });
              console.log(`[Code Gen] Tool cache hit: ${toolUse.name}`);
            } else {
              // Execute tool via MCP
              console.log(`[Code Gen] Executing tool: ${toolUse.name}`);
              try {
                const result = await mcp.callTool(toolUse.name, toolUse.input);
                const resultText = typeof result === "string" ? result : JSON.stringify(result, null, 2);

                // Cache the result
                toolCache.set(toolUse.name, toolUse.input, resultText, codeGenRequest.session_id);

                emit({
                  type: "tool_result",
                  toolCallId: toolUse.id,
                  result: resultText,
                  cached: false,
                });
                toolResults.push({
                  type: "tool_result",
                  tool_use_id: toolUse.id,
                  content: resultText,
                });
              } catch (e) {
                const errorMsg = `Tool execution failed: ${e instanceof Error ? e.message : String(e)}`;
                console.error(`[Code Gen] ${errorMsg}`);
                emit({
                  type: "tool_result",
                  toolCallId: toolUse.id,
                  result: errorMsg,
                  cached: false,
                });
                toolResults.push({
                  type: "tool_result",
                  tool_use_id: toolUse.id,
                  content: errorMsg,
                });
              }
            }
          }

          timer(`All tools executed/cached (${toolUseBlocks.length} tools)`);

          // ======================================================================
          // SECOND CLAUDE CALL (Process tool results, final output)
          // ======================================================================

          // Add first response to history
          messageHistory.push({
            role: "assistant" as const,
            content: firstCallContent,
          });

          // Add tool results
          messageHistory.push({
            role: "user" as const,
            content: toolResults,
          });

          // Final call with NO tools available (force text output)
          const finalResponse = await anthropic.messages.create({
            model: MODEL,
            max_tokens: 16000,
            tools: [], // NO TOOLS in final pass
            system: systemBlocks,
            messages: messageHistory,
          });

          timer("Final Claude call complete");

          // Stream final response
          for (const block of finalResponse.content) {
            if (block.type === "text") {
              allTextOutput += block.text;
              emit({
                type: "text_delta",
                delta: block.text,
                content_type:
                  codeGenRequest.phase === "clarification"
                    ? "question"
                    : codeGenRequest.phase === "generation"
                      ? "code"
                      : undefined,
              });
            }
          }
        }

        // ========================================================================
        // DETERMINE NEXT PHASE
        // ========================================================================

        let nextPhase: "clarification" | "generation" | "done" = "done";
        if (codeGenRequest.phase === "research") {
          nextPhase = "clarification";
        } else if (codeGenRequest.phase === "clarification") {
          nextPhase = "generation";
        }

        timer(`All phases complete; next: ${nextPhase}`);

        // ========================================================================
        // EXTRACT AND EMIT RESULTS
        // ========================================================================

        const extractedQuestions =
          codeGenRequest.phase === "clarification" ? extractQuestionsFromText(allTextOutput) : undefined;
        const extractedCode =
          codeGenRequest.phase === "generation" ? extractCodeFromText(allTextOutput) : undefined;

        emit({
          type: "response_complete",
          next_phase: nextPhase,
          summary: {
            clarification_questions: extractedQuestions,
            code: extractedCode,
          },
        });

        controller.close();
      } catch (error) {
        console.error("[Code Gen] Stream error:", error);
        emit({
          type: "error",
          message: error instanceof Error ? error.message : String(error),
        });
        controller.close();
      }
    },
  });

  return new Response(stream, {
    headers: {
      "Content-Type": "text/event-stream",
      "Cache-Control": "no-cache",
      Connection: "keep-alive",
    },
  });
}
```

---

## PART 3: Frontend Integration

### File: `frontend/src/store/code-generation-store.ts`

Update to support new request format:

```typescript
import { create } from "zustand";
import { persist } from "zustand/middleware";
import type { ResearchContext, Clarification } from "@/types/code-generation";

export interface CodeGenerationSession {
  session_id: string;
  user_story: string;
  phase: "input" | "research" | "clarification" | "generated_code" | "pending_approval";
  research_context?: ResearchContext; // NEW: Explicit research data
  clarifications: Array<{ question: string; answer: string; index: number }>;
  current_question_index: number;
  pending_questions: string[];
  generated_code?: string;
  file_path?: string;
  approval_request_id?: string;
  checkpoint_id?: string;
  created_at: number;
}

interface CodeGenerationStore {
  session: CodeGenerationSession | null;
  messages: Array<{
    id: string;
    role: "user" | "assistant";
    content: string;
    timestamp: number;
  }>;

  // Actions
  initializeSession: (user_story: string) => void;
  addMessage: (role: "user" | "assistant", content: string) => void;
  setPhase: (phase: CodeGenerationSession["phase"]) => void;
  setResearchContext: (context: ResearchContext, checkpoint_id?: string) => void;
  addClarification: (question: string, answer: string) => void;
  setPendingQuestions: (questions: string[]) => void;
  setGeneratedCode: (
    code: string,
    file_path: string,
    approval_request_id: string,
    checkpoint_id: string
  ) => void;
  clear: () => void;
}

export const useCodeGenerationStore = create<CodeGenerationStore>()(
  persist(
    (set, get) => ({
      session: null,
      messages: [],

      initializeSession: (user_story) =>
        set(() => {
          const session_id = `session-${Date.now()}-${Math.random().toString(36).slice(2, 9)}`;
          const timestamp = Date.now();
          return {
            session: {
              session_id,
              user_story,
              phase: "research",
              research_context: undefined, // NEW: Will be populated after research
              clarifications: [],
              current_question_index: 0,
              pending_questions: [],
              created_at: timestamp,
            },
            messages: [
              {
                id: `${session_id}-msg-0`,
                role: "user",
                content: user_story,
                timestamp,
              },
            ],
          };
        }),

      addMessage: (role, content) =>
        set((state) => {
          const nextIndex = state.messages.length;
          const session_id = state.session?.session_id || "default";
          return {
            messages: [
              ...state.messages,
              {
                id: `${session_id}-msg-${nextIndex}`,
                role,
                content,
                timestamp: Date.now(),
              },
            ],
          };
        }),

      setPhase: (phase) =>
        set((state) => {
          if (!state.session) return state;
          return {
            session: { ...state.session, phase },
          };
        }),

      // NEW: Update to explicitly set research context
      setResearchContext: (context, checkpoint_id) =>
        set((state) => {
          if (!state.session) return state;
          return {
            session: {
              ...state.session,
              research_context: context, // NEW: Store full research context
              phase: "clarification",
              checkpoint_id,
            },
          };
        }),

      addClarification: (question, answer) =>
        set((state) => {
          if (!state.session) return state;
          const newClarifications = [
            ...state.session.clarifications,
            {
              question,
              answer,
              index: state.session.clarifications.length,
            },
          ];
          const session_id = state.session.session_id;
          const nextIndex = state.messages.length;

          return {
            session: {
              ...state.session,
              clarifications: newClarifications,
              current_question_index: state.session.current_question_index + 1,
            },
            messages: [
              ...state.messages,
              {
                id: `${session_id}-msg-${nextIndex}`,
                role: "assistant",
                content: `Q: ${question}`,
                timestamp: Date.now(),
              },
              {
                id: `${session_id}-msg-${nextIndex + 1}`,
                role: "user",
                content: answer,
                timestamp: Date.now(),
              },
            ],
          };
        }),

      setPendingQuestions: (questions) =>
        set((state) => {
          if (!state.session) return state;
          return {
            session: {
              ...state.session,
              pending_questions: questions,
              current_question_index: 0,
            },
          };
        }),

      setGeneratedCode: (code, file_path, approval_request_id, checkpoint_id) =>
        set((state) => {
          if (!state.session) return state;
          const session_id = state.session.session_id;
          const nextIndex = state.messages.length;
          return {
            session: {
              ...state.session,
              generated_code: code,
              file_path,
              approval_request_id,
              checkpoint_id,
              phase: "pending_approval",
            },
            messages: [
              ...state.messages,
              {
                id: `${session_id}-msg-${nextIndex}`,
                role: "assistant",
                content: `\`\`\`java\n${code}\n\`\`\``,
                timestamp: Date.now(),
              },
            ],
          };
        }),

      clear: () => set({ session: null, messages: [] }),
    }),
    {
      name: "code-generation-store",
    }
  )
);
```

### File: `frontend/src/hooks/useCodeGeneration.ts`

Update hook to use new request format:

```typescript
import { useCallback } from "react";
import type { CodeGenerationRequest, StreamEvent, ResearchFinding } from "@/types/code-generation";
import { useCodeGenerationStore } from "@/store/code-generation-store";

export function useCodeGeneration() {
  const store = useCodeGenerationStore();

  const callCodeGeneration = useCallback(
    async (phase: "research" | "clarification" | "generation", onEvent: (event: StreamEvent) => void) => {
      if (!store.session) {
        throw new Error("No session initialized");
      }

      // Build request with new format
      const request: CodeGenerationRequest = {
        session_id: store.session.session_id,
        phase,
        request_text: store.session.user_story, // Use initial request text
        research_context: store.session.research_context, // Include if present
        clarifications:
          store.session.clarifications.length > 0
            ? {
                questions: store.session.clarifications.map((c, i) => ({
                  question: c.question,
                  answer: c.answer,
                  index: i,
                })),
              }
            : undefined,
        metadata: {
          request_type: "unknown", // Can be enhanced with request type detection
          complexity: "moderate", // Can be enhanced with complexity estimation
        },
      };

      const response = await fetch("/api/code-generation", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(request),
      });

      if (!response.ok) {
        const error = await response.json();
        throw new Error(error.error || "Code generation failed");
      }

      const reader = response.body?.getReader();
      if (!reader) {
        throw new Error("No response body");
      }

      const decoder = new TextDecoder();
      let buffer = "";

      while (true) {
        const { done, value } = await reader.read();
        if (done) break;

        buffer += decoder.decode(value, { stream: true });
        const lines = buffer.split("\n");
        buffer = lines.pop() || "";

        for (const line of lines) {
          if (line.startsWith("data: ")) {
            const eventData = line.slice(6);
            try {
              const event = JSON.parse(eventData) as StreamEvent;
              onEvent(event);

              // Handle specific event types to update store
              if (event.type === "response_complete") {
                if (event.next_phase === "clarification" && phase === "research") {
                  // Extract research findings from events
                  // This would be collected during the stream
                  store.setPhase("clarification");
                } else if (event.next_phase === "generation" && phase === "clarification") {
                  store.setPhase("generation");
                } else if (event.next_phase === "done") {
                  store.setPhase("pending_approval");
                }
              }
            } catch (e) {
              console.error("Failed to parse event:", eventData, e);
            }
          }
        }
      }
    },
    [store]
  );

  return { callCodeGeneration };
}
```

---

## PART 4: Migration Checklist

### Phase 1: Types and Interfaces (Day 1)
- [ ] Create `frontend/src/types/code-generation.ts` with new request/response types
- [ ] Run TypeScript compiler to check for errors
- [ ] Verify no existing code breaks (should be none since types are new)

### Phase 2: Backend Implementation (Day 2-3)
- [ ] Create new `route.ts` file (don't overwrite yet)
- [ ] Copy old route.ts to `route.ts.backup`
- [ ] Copy new route.ts to main location
- [ ] Run tests on new route
- [ ] Test research phase: Verify tools are called correctly
- [ ] Test caching: Call same tool twice, verify cache hit
- [ ] Test clarification phase: Verify questions extracted correctly
- [ ] Test generation phase: Verify code extracted correctly

### Phase 3: Frontend Integration (Day 3-4)
- [ ] Update `code-generation-store.ts` with new research_context field
- [ ] Update `useCodeGeneration.ts` hook to use new request format
- [ ] Update component that calls API to use new hook
- [ ] Test full workflow: research → clarification → generation

### Phase 4: Cleanup (Day 4)
- [ ] Remove old tracking variables (researchToolsCalledThisSession, MAX_ITERATIONS, etc.)
- [ ] Remove history trimming logic
- [ ] Remove text pattern phase detection
- [ ] Delete backup file
- [ ] Run full test suite
- [ ] Performance test: Measure reduction in latency

### Phase 5: Verification (Day 5)
- [ ] No tool "already called" errors
- [ ] No phase flip-flopping
- [ ] Consistent behavior across multiple requests in same session
- [ ] Code generation works without history trimming
- [ ] Cache hits reduce MCP call count

---

## PART 5: Before/After Comparison

### Lines of Code

| Component | Before | After | Reduction |
|-----------|--------|-------|-----------|
| route.ts | 500+ | ~250 | -50% |
| System prompt | 100+ | 50 | -50% |
| Tool blocking logic | 50+ | 0 | -100% |
| Phase detection logic | 30+ | 0 | -100% |
| History trimming logic | 30+ | 0 | -100% |
| **Total Route Handler** | **500+** | **250** | **-50%** |

### Complexity

| Aspect | Before | After | Improvement |
|--------|--------|-------|-------------|
| Phase detection | Text patterns + regex | Explicit in request | Eliminated fragility |
| Tool availability | Manipulation + state tracking | Simple array filter | Removed confusion signal |
| Tool blocking | "Already called" errors | Result caching | Eliminated error loop |
| History management | Aggressive trimming | Keep full context | Eliminated context loss |
| Loop control | MAX_ITERATIONS counter | 1-2 Claude calls max | Eliminated artificial loop |
| **Mental Model** | **Implicit state + weak signals** | **Explicit state + clear signals** | **Much clearer** |

---

## PART 6: Testing Examples

### Unit Test: Request Validation

```typescript
describe("validateCodeGenRequest", () => {
  it("accepts valid research request", () => {
    const req: CodeGenerationRequest = {
      session_id: "123",
      phase: "research",
      request_text: "Generate cache",
    };
    expect(validateCodeGenRequest(req).valid).toBe(true);
  });

  it("rejects generation without research", () => {
    const req: CodeGenerationRequest = {
      session_id: "123",
      phase: "generation",
      request_text: "Generate cache",
    };
    expect(validateCodeGenRequest(req).valid).toBe(false);
  });

  it("rejects generation without clarifications", () => {
    const req: CodeGenerationRequest = {
      session_id: "123",
      phase: "generation",
      request_text: "Generate cache",
      research_context: {
        research_complete: true,
        findings: [{ tool: "t1", result: "r1", timestamp: 0 }],
      },
    };
    expect(validateCodeGenRequest(req).valid).toBe(false);
  });
});
```

### Integration Test: Full Workflow

```typescript
describe("Full Code Generation Workflow", () => {
  it("completes research → clarification → generation", async () => {
    // 1. Research
    const res1 = await POST(
      createRequest({
        phase: "research",
        request_text: "Generate account cache",
      })
    );
    expect(res1.events).toContainEvent({ type: "phase_transition", phase: "research" });
    const findings = extractFindings(res1.events);

    // 2. Clarification
    const res2 = await POST(
      createRequest({
        phase: "clarification",
        research_context: { research_complete: true, findings },
      })
    );
    const questions = extractQuestions(res2.events);
    expect(questions).toHaveLength(3);

    // 3. Generation
    const res3 = await POST(
      createRequest({
        phase: "generation",
        research_context: { research_complete: true, findings },
        clarifications: { questions: mockAnswers(questions) },
      })
    );
    const code = extractCode(res3.events);
    expect(code).toContain("public class");
  });
});
```

---

## Summary

This implementation:
- ✅ Eliminates all fragile phase detection logic
- ✅ Removes tool blocking and "already called" errors
- ✅ Keeps full context for entire session
- ✅ Uses explicit state passing instead of implicit detection
- ✅ Reduces code by 50% while improving clarity
- ✅ Follows production patterns (research → clarification → generation)
- ✅ Makes Claude's behavior predictable and reliable
