# Production-Ready Code Generation Service Design

**Date**: 2026-09-15  
**Status**: Clean architecture design based on audit findings + production patterns  
**Objective**: Replace fragile phase detection + tool blocking with explicit state passing + tool result caching

---

## EXECUTIVE SUMMARY

Replace the current approach (text pattern detection + tool availability manipulation) with a **stateless, signal-agnostic architecture** inspired by production agents (Cursor, Claude Code, GitHub Copilot).

**Key Changes**:
1. **Explicit phase passing** — Frontend sends phase explicitly; backend validates consistency
2. **Tool result caching** — Instead of "already called" errors, return cached results
3. **System prompt for behavior** — Not tool availability manipulation
4. **Targeted research** — Based on request type, not exhaustive all-tools approach
5. **Streamlined flow** — 3 phases max: Research → Optional Clarification → Generation

**Benefits**:
- ✅ No text pattern parsing or phase flip-flopping
- ✅ No "already called" errors confusing Claude
- ✅ No history trimming destroying context
- ✅ No tool availability tricks causing confusion
- ✅ 60% simpler implementation
- ✅ Claude responds to clear signals, not weak ones

---

## CURRENT PROBLEMS (From Audit)

| Issue | Impact | Root Cause |
|-------|--------|-----------|
| Phase detection by regex | Phase flip-flops between requests | Text patterns disappear after history trimming |
| Tool blocking creates errors | Claude loops defensively | System treats "already called" as bug, not feature |
| History trimming destroys context | Phase detection cascades failures | Aggressive optimization removes crucial data |
| Stateless backend for stateful workflows | Each request re-derives phase | No session context passed from frontend |
| Mandatory phase messages weak signals | Claude ignores them | User messages are weak vs. system constraints |

---

## NEW ARCHITECTURE

### 3-Phase Flow (Linear, No Branching)

```
┌────────────────────────────────────────────────────────────┐
│ CLIENT (Frontend, Zustand Store)                           │
│                                                             │
│ Session: { session_id, phase, research, clarifications }   │
│ Phase: "research" | "clarification" | "generation"         │
└────────────────┬──────────────────────────────────────────┘
                 │
     ┌───────────┴────────────┐
     │ POST /api/code-gen     │
     │ { session_id,          │
     │   phase,               │
     │   request,             │
     │   research,            │
     │   clarifications }     │
     ↓
┌────────────────────────────────────────────────────────────┐
│ BACKEND (Route Handler) — Stateless but Signal-Clear       │
│                                                             │
│ Request Validation:                                        │
│ ├─ Verify phase is consistent with request content        │
│ ├─ Validate research context if phase > "research"        │
│ └─ Build message history from explicit inputs             │
│                                                             │
│ Tool Management:                                           │
│ ├─ Cache: { toolName:inputs → result }                    │
│ ├─ On tool call: Check cache first, return if hit        │
│ ├─ On cache miss: Execute tool, cache result             │
│ └─ NO "already called" errors — just cached results      │
│                                                             │
│ Phase-Specific Behavior (via system prompt + availableTools):
│ ├─ Research: "Research tools available. Call as needed."  │
│ ├─ Clarification: "No tools. Output only questions."      │
│ └─ Generation: "Generate code. Verification tools optional."
│                                                             │
│ Response:                                                  │
│ ├─ next_phase: "clarification" | "generation" | "done"   │
│ ├─ clarification_questions?: [string, string, ...]       │
│ ├─ code?: string                                          │
│ ├─ explanation?: string                                   │
│ └─ verification?: { tool, passed, details }[]            │
└──────────────────┬───────────────────────────────────────┘
                   │ SSE stream + response
                   ↓
┌────────────────────────────────────────────────────────────┐
│ CLIENT (Display + State Update)                            │
│                                                             │
│ If next_phase == "clarification":                          │
│   → Show questions UI                                      │
│   → Update store phase to "clarification"                 │
│                                                             │
│ If next_phase == "generation":                            │
│   → Show code + explanation                               │
│   → Update store phase to "generation"                    │
│                                                             │
│ If next_phase == "done":                                  │
│   → Session complete                                      │
└────────────────────────────────────────────────────────────┘
```

---

## REQUEST/RESPONSE FORMAT

### Request Body

```typescript
interface CodeGenerationRequest {
  session_id: string;           // Unique session ID (from frontend)
  phase: "research" | "clarification" | "generation";
  request_text: string;          // Initial user request or clarification trigger
  
  // For phase > "research": Include research context
  research_context?: {
    research_complete: boolean;
    findings: {
      tool: string;              // "retrieve_skills_tool", "query_kg", etc.
      result: string;            // Raw tool output (not extracted/formatted)
      timestamp: number;
    }[];
  };
  
  // For phase > "clarification": Include answered questions
  clarifications?: {
    questions: Array<{ question: string; answer: string; index: number }>;
  };
  
  // Request metadata (optional, for analytics)
  metadata?: {
    request_type?: "api" | "schema" | "pattern" | "utility" | "unknown";
    complexity?: "simple" | "moderate" | "complex";
  };
}
```

### Response (SSE Stream)

Emit events in order:

```typescript
// Event 1: Phase Transition (immediate)
{
  type: "phase_transition",
  phase: "research" | "clarification" | "generation" | "done",
  reason: string  // e.g., "Research phase initiated" or "Clarification questions ready"
}

// Event 2+: Tool Activity (during research/verification)
{
  type: "tool_call_start",
  toolName: string,
  toolCallId: string,
  input: object
}

{
  type: "tool_result",
  toolCallId: string,
  result: string,
  cached: boolean  // true if result was cached, false if freshly executed
}

// Event 3+: Text Output (clarification questions or code)
{
  type: "text_delta",
  delta: string,  // Streaming text (questions or code)
  content_type: "question" | "code" | "explanation" | "verification"
}

// Event N: Verification Results (after code generation)
{
  type: "verification_result",
  toolName: string,
  passed: boolean,
  evidence: string  // e.g., "Field 'account_id' verified in get_ue_schemas output"
}

// Event N+1: Completion
{
  type: "response_complete",
  next_phase: "clarification" | "generation" | "done",
  summary: {
    clarification_questions?: string[],  // Extracted from text_delta
    code?: string,                        // Extracted from code blocks
    verification_summary?: {
      total: number;
      passed: number;
      failed: number;
    }
  }
}
```

### Client State Management

```typescript
// Zustand store update
const store = useCodeGenerationStore();

// On research response complete:
store.setPhase("research");
store.setResearchContext({
  research_complete: true,
  findings: extractFindings(sseEvents)
});

// On clarification response complete:
store.setPendingQuestions(extractQuestions(sseEvents));
store.setPhase("clarification");

// On generation response complete:
store.setGeneratedCode(
  extractCode(sseEvents),
  inferFilePath(...),
  createApprovalRequest(...),
  checkpointId
);
store.setPhase("generation");
```

---

## SYSTEM PROMPT (Simplified)

Replace the current 100+ line prompt with this clearer version:

```
You are a Java code generation expert for Sterling framework projects.

## THREE PHASES: Research → Clarify → Generate

### PHASE 1: RESEARCH
You will gather information to understand Sterling APIs and schemas.
Call research tools as needed:
- retrieve_skills_tool: API signatures, methods, patterns
- query_kg: Schemas, business logic, data models
- sterling_framework_guide: Best practices, conventions

No limit on tool calls. Use each tool multiple times if needed.
PHASE COMPLETE: When you have enough context (2-3 tool results), say "Research phase complete." and STOP.

### PHASE 2: CLARIFICATION (only if phase == "clarification")
Output ONLY 2-3 focused questions about design decisions.
Format:
**Q1: Design question?**
**Q2: Design question?**
**Q3: Design question?**

NO explanations, NO other text, NO tools. Output ONLY the questions above.

### PHASE 3: CODE GENERATION (only if phase == "generation")
Generate complete, compilable Java code:
- Full package, imports, implementation
- Verified API names from research phase
- Each code block is ONE complete class

OPTIONAL VERIFICATION:
After code, you MAY call verification tools ONCE EACH to confirm your code uses real APIs:
- get_ue_schemas: Verify UE schema usage
- get_api_schema: Verify API method signatures
- get_event_templates: Verify event structure

For each API/schema element in your code, cite which tool verified it.
Example: "Field 'account_id' verified in get_ue_schemas" or "Method 'findAccount' confirmed in get_api_schema"

STOP after code + verification summary.

---

## KEY PRINCIPLE
You are a text generator with optional verification tools, NOT a tool-gathering loop.
Generate code first, verify second (optional).
```

---

## BACKEND IMPLEMENTATION STRATEGY

### 1. Request Validation

```typescript
function validateCodeGenRequest(req: CodeGenerationRequest, prevPhase?: string): {
  valid: boolean;
  error?: string;
} {
  // Phase 1 (research): No special validation
  if (req.phase === "research") {
    return { valid: !!req.request_text };
  }
  
  // Phase 2 (clarification): Must have research context
  if (req.phase === "clarification") {
    if (!req.research_context?.research_complete) {
      return { valid: false, error: "Research must be complete before clarification" };
    }
    if (!req.research_context.findings?.length) {
      return { valid: false, error: "No research findings available" };
    }
    return { valid: true };
  }
  
  // Phase 3 (generation): Must have clarifications answered
  if (req.phase === "generation") {
    if (!req.research_context?.research_complete) {
      return { valid: false, error: "Research must be complete before generation" };
    }
    if (!req.clarifications?.questions?.length) {
      return { valid: false, error: "All clarification questions must be answered" };
    }
    return { valid: true };
  }
  
  return { valid: false, error: "Invalid phase" };
}
```

### 2. Tool Result Caching

```typescript
class ToolResultCache {
  private cache: Map<string, CachedResult> = new Map();
  private sessionCache: Map<string, CachedResult> = new Map(); // Per-session cache
  
  private makeKey(toolName: string, input: any): string {
    return `${toolName}:${JSON.stringify(input)}`;
  }
  
  get(toolName: string, input: any): CachedResult | null {
    const key = this.makeKey(toolName, input);
    return this.cache.get(key) ?? this.sessionCache.get(key) ?? null;
  }
  
  set(toolName: string, input: any, result: string, sessionId?: string): void {
    const key = this.makeKey(toolName, input);
    const cached: CachedResult = { result, timestamp: Date.now(), sessionId };
    this.cache.set(key, cached);
    if (sessionId) {
      this.sessionCache.set(`${sessionId}:${key}`, cached);
    }
  }
  
  // Call this at session start to load previous results
  loadSessionCache(sessionId: string, findings: Finding[]): void {
    findings.forEach(f => {
      const key = `${f.tool}:${JSON.stringify(f.input || {})}`;
      this.sessionCache.set(`${sessionId}:${key}`, {
        result: f.result,
        timestamp: f.timestamp,
        sessionId,
      });
    });
  }
}

// Usage in route handler
const toolCache = new ToolResultCache();

// Before calling Claude, load prior session results
if (req.research_context?.findings) {
  toolCache.loadSessionCache(req.session_id, req.research_context.findings);
}

// When Claude calls a tool
for (const toolUse of toolUseBlocks) {
  const cacheHit = toolCache.get(toolUse.name, toolUse.input);
  
  if (cacheHit) {
    // Return cached result
    toolResults.push({
      type: "tool_result",
      tool_use_id: toolUse.id,
      content: `[Cached result]\n${cacheHit.result}`
    });
    emit({ type: "tool_result", toolCallId: toolUse.id, cached: true });
  } else {
    // Execute tool, cache result
    const result = await mcp.callTool(toolUse.name, toolUse.input);
    toolCache.set(toolUse.name, toolUse.input, result, req.session_id);
    toolResults.push({
      type: "tool_result",
      tool_use_id: toolUse.id,
      content: result
    });
    emit({ type: "tool_result", toolCallId: toolUse.id, cached: false });
  }
}
```

### 3. Message History Building

```typescript
function buildMessageHistory(
  req: CodeGenerationRequest,
  initialMessages?: Array<{ role: "user" | "assistant"; content: string }>
): MessageParam[] {
  const messages: MessageParam[] = [];
  
  // Add initial request
  messages.push({
    role: "user",
    content: req.request_text
  });
  
  // If research is complete, add research summary
  if (req.research_context?.research_complete && req.phase > "research") {
    const findingsSummary = req.research_context.findings
      .map(f => `From ${f.tool}:\n${f.result}`)
      .join("\n\n");
    
    messages.push({
      role: "assistant",
      content: `Research complete. Found relevant Sterling APIs and schemas:\n\n${findingsSummary}`
    });
  }
  
  // If clarifications are answered, add Q&A pairs
  if (req.clarifications?.questions && req.phase > "clarification") {
    req.clarifications.questions.forEach(qa => {
      messages.push({
        role: "assistant",
        content: `**Q${qa.index + 1}: ${qa.question}**`
      });
      messages.push({
        role: "user",
        content: qa.answer
      });
    });
  }
  
  // Add final trigger (for generation phase)
  if (req.phase === "generation") {
    messages.push({
      role: "user",
      content: "Based on the research and your clarification answers, generate the Java code."
    });
  }
  
  return messages;
}
```

### 4. Phase-Specific System Prompt

```typescript
function getPhaseSystemPrompt(phase: "research" | "clarification" | "generation"): string {
  const base = `You are a Java code generation expert for Sterling framework projects.`;
  
  if (phase === "research") {
    return base + `

Call research tools to understand Sterling APIs and schemas:
- retrieve_skills_tool: API signatures, methods, patterns
- query_kg: Schemas, business logic, data models
- sterling_framework_guide: Best practices, conventions

Use each tool 1-3 times as needed. When you have enough context (2-3 findings), say "Research phase complete." and STOP.`;
  }
  
  if (phase === "clarification") {
    return base + `

Output ONLY 2-3 focused design clarification questions:
**Q1: question?**
**Q2: question?**
**Q3: question?**

NO tools. NO explanations. Output ONLY the questions.`;
  }
  
  if (phase === "generation") {
    return base + `

Generate complete, compilable Java code:
- Full package, imports, implementation
- Each code block is ONE complete class
- Use verified API names from research

OPTIONAL: After code, call verification tools ONCE EACH to confirm:
- get_ue_schemas: Verify UE schema usage
- get_api_schema: Verify API method signatures
- get_event_templates: Verify event structure

For each API/schema in code, cite which tool verified it.`;
  }
  
  return base;
}

// In POST handler:
const systemBlocks = [
  {
    type: "text" as const,
    text: getPhaseSystemPrompt(req.phase),
    cache_control: { type: "ephemeral" as const }
  }
];
```

### 5. Tool Availability Strategy

```typescript
// For research phase: Make all tools available
const toolsForResearch = anthropicTools; // All tools

// For clarification phase: No tools
const toolsForClarification: Tool[] = [];

// For generation phase: Verification tools only (optional)
const toolsForGeneration = anthropicTools.filter(t =>
  ["get_ue_schemas", "get_api_schema", "get_event_templates"].includes(t.name)
);

// Selection based on phase
const availableTools =
  req.phase === "research"
    ? toolsForResearch
    : req.phase === "clarification"
    ? toolsForClarification
    : toolsForGeneration;
```

### 6. No-Loop Design

```typescript
// Simplified loop logic (no MAX_ITERATIONS counter)

const streamResponse = anthropic.messages.stream({
  model: MODEL,
  max_tokens: 16000,
  tools: availableTools,
  system: systemBlocks,
  messages: messageHistory
});

let hasToolCall = false;
let toolResults: ToolResultContentBlock[] = [];

for await (const event of streamResponse) {
  // Stream text and tool calls
  if (event.type === "content_block_delta") {
    if (event.delta.type === "text_delta") {
      emit({ type: "text_delta", delta: event.delta.text });
    }
  }
  
  // Collect tool calls
  if (event.type === "content_block_stop" && event.content_block.type === "tool_use") {
    hasToolCall = true;
    const toolUse = event.content_block as ToolUseBlock;
    // Execute tool using cache
    const result = await executeToolWithCache(toolUse, toolCache);
    toolResults.push(result);
  }
  
  // Stop when response ends
  if (event.type === "message_stop") {
    break;
  }
}

// If tools were called, make ONE MORE Claude call to process results
if (hasToolCall && toolResults.length > 0) {
  messageHistory.push({
    role: "assistant",
    content: [...(final message content)]  // Include tool use blocks
  });
  
  messageHistory.push({
    role: "user",
    content: toolResults  // Tool results as user message
  });
  
  // Final Claude call (no more tools after this)
  const finalResponse = await anthropic.messages.create({
    model: MODEL,
    max_tokens: 16000,
    tools: [], // NO TOOLS for final pass
    system: systemBlocks,
    messages: messageHistory
  });
  
  // Stream final response
  for (const block of finalResponse.content) {
    if (block.type === "text") {
      emit({ type: "text_delta", delta: block.text });
    }
  }
}

emit({ type: "response_complete", next_phase: determineNextPhase(...) });
```

---

## VERIFICATION STRATEGY

**How to ensure code is framework-compliant (answers the "grounding" question)**

### Current Approach (Broken)
- Tries to verify during generation (tool calls while generating code)
- Claude loops trying to verify different parts
- Verification tools get blocked, creating "already called" errors

### New Approach (Clean)

**1. Research Phase** — Gather signatures + schemas
```
Claude calls: retrieve_skills_tool → Get API method list + signatures
Claude calls: query_kg → Get schema definitions + patterns
Claude calls: sterling_framework_guide → Get best practices

Result: Claude has definitive API surface + correct patterns in context
```

**2. Clarification Phase** — Ask about design choices (no verification)
```
No tools. Claude asks: "Should we use caching?" "What data sources?"
Based on answers, Claude will make informed code choices
```

**3. Generation Phase** — Generate code, then verify

**Step 3a: Generate code as text** (primary output)
```
Claude writes:
  package com.sterling.account;
  import com.sterling.api.AccountAPI;
  
  public class AccountCache {
    private AccountAPI api;
    
    public Account findAccount(String id) {
      return api.getAccount(id);  // Using method from research
    }
  }
```

**Step 3b: Verify code (optional, only if requested or time permits)**
```
Claude: "Let me verify the API signatures I used"
Claude calls: get_api_schema with input { search: "getAccount" }
Result: "Method 'getAccount(String id): Account' confirmed"

Claude outputs:
  Verification:
  - Field usage: 'Account' is a valid Sterling type (from get_ue_schemas)
  - API call: 'api.getAccount(String)' matches signature (from get_api_schema)
```

**Why this works:**
- ✅ Claude has real data during generation (from research phase)
- ✅ No need to loop through the code verifying each line
- ✅ Verification is optional and fast (1-2 tool calls max)
- ✅ No "already called" errors because caching prevents duplicate calls

### Verification Tool Design

```typescript
// In route.ts
const verificationTools = {
  get_ue_schemas: {
    description: "Retrieve UE schema definitions to verify field usage in generated code",
    input_schema: {
      properties: {
        entity_name: { type: "string", description: "E.g., 'Account', 'Transaction'" },
        include_fields: { type: "boolean", description: "Include list of valid fields" }
      }
    }
  },
  
  get_api_schema: {
    description: "Retrieve API method signatures to verify API calls in generated code",
    input_schema: {
      properties: {
        search: { type: "string", description: "Method name or pattern to search" }
      }
    }
  },
  
  get_event_templates: {
    description: "Retrieve event structure templates to verify event handling in generated code",
    input_schema: {
      properties: {
        event_type: { type: "string", description: "E.g., 'AccountCreated', 'TransactionPosted'" }
      }
    }
  }
};

// Results from verification tools are CONCISE and MAPPED TO CODE
// Example result format:
{
  "match": true,
  "signature": "public Account getAccount(String accountId)",
  "location": "com.sterling.api.AccountAPI",
  "usage_in_code": "api.getAccount(id)",
  "verified": true
}
```

---

## KEY CHANGES FROM CURRENT APPROACH

| Current | New | Benefit |
|---------|-----|---------|
| Text pattern phase detection | Explicit phase in request | No flip-flopping, clearer signal |
| Tool availability manipulation | System prompt for behavior | Claude responds to clear instructions, not tricks |
| "Already called" errors block tools | Caching returns results | No defensive loops |
| History trimming to manage tokens | Keep full context, cache tool results | Phase detection always works |
| Mandatory phase transition messages | Phase-specific system prompt | Clear, unambiguous instructions |
| MAX_ITERATIONS loop with breaks | One tool call round + optional final pass | Simpler, no artificial iteration limit |
| Exhaustive all-tools research | Targeted research (can do 1-3 tools) | Faster, more intentional |
| Complex tool blocking logic | Simple cache lookup | Less code, fewer bugs |

---

## IMPLEMENTATION CHECKLIST

### Backend (route.ts)

- [ ] **Remove text pattern phase detection** (lines 172-177)
- [ ] **Remove tool blocking logic** (lines 189-196)
- [ ] **Remove "already called" tracking** (lines 217-226)
- [ ] **Remove history trimming** (lines 240-261)
- [ ] **Remove MAX_ITERATIONS loop** (lines 214-237)
- [ ] **Add request validation** (validateCodeGenRequest)
- [ ] **Add tool result caching** (ToolResultCache class)
- [ ] **Add message history builder** (buildMessageHistory)
- [ ] **Add phase-specific system prompt** (getPhaseSystemPrompt)
- [ ] **Simplify Claude call** (remove tool tracking, use cache)
- [ ] **Add one-tool-call-round logic** (no looping)

### Frontend (code-generation-store.ts)

- [ ] **Add research context structure** to session state
- [ ] **Add phase validation** in addMessage
- [ ] **Update setResearchContext** to include findings array
- [ ] **Update setPendingQuestions** to validate phase > "research"
- [ ] **Add metadata field** for request type detection

### API Route Request/Response

- [ ] **Change request format** from `{ messages: Array }` to `{ session_id, phase, research_context, clarifications }`
- [ ] **Add response format** with phase_transition, tool_result, text_delta, response_complete events
- [ ] **Add verification event** type for verification results

### System Prompt

- [ ] **Replace 100-line prompt** with simplified 3-phase version
- [ ] **Remove GPS metaphors** (you are a generator, not an agent)
- [ ] **Remove "mandatory transition" language** (use phase-specific instructions instead)

---

## TESTING STRATEGY

### Unit Tests

```typescript
// Test 1: Phase validation
test("rejects generation request without research complete", () => {
  const req = { phase: "generation", research_context: { research_complete: false } };
  expect(validateCodeGenRequest(req).valid).toBe(false);
});

// Test 2: Tool caching
test("returns cached result on second identical tool call", async () => {
  const cache = new ToolResultCache();
  cache.set("get_api_schema", { search: "getAccount" }, "result1");
  
  expect(cache.get("get_api_schema", { search: "getAccount" })).toBe("result1");
});

// Test 3: Message history
test("builds correct message history with research context", () => {
  const req = {
    phase: "clarification",
    request_text: "Generate account cache",
    research_context: {
      research_complete: true,
      findings: [{ tool: "retrieve_skills_tool", result: "API: AccountAPI" }]
    }
  };
  
  const history = buildMessageHistory(req);
  expect(history[0].content).toContain("Generate account cache");
  expect(history[1].content).toContain("Research complete");
});
```

### Integration Tests

```typescript
// Test 1: Full research phase
test("completes research phase when Claude outputs 'Research phase complete'", async () => {
  // Mock Claude response
  mockClaudeResponse({
    content: [
      { type: "tool_use", name: "retrieve_skills_tool", ... },
      { type: "text", text: "Research phase complete." }
    ]
  });
  
  const response = await POST(createRequest({ phase: "research", ... }));
  expect(response.next_phase).toBe("clarification");
});

// Test 2: No-loop on tool call
test("makes only one Claude call when tools are called", async () => {
  const claudeCalls = [];
  mockClaudeStream((...args) => claudeCalls.push(args));
  
  const response = await POST(createRequest({ ... }));
  expect(claudeCalls).toHaveLength(1);  // One call, not looping
});

// Test 3: Cache hit prevents duplicate calls
test("uses cached research result on second generation request", async () => {
  const mcpCalls = [];
  mockMCP((...args) => mcpCalls.push(args));
  
  // First request (cache miss)
  await POST(createRequest({ phase: "research", ... }));
  
  // Second request (cache hit)
  await POST(createRequest({ phase: "generation", research_context: { findings: [...] } }));
  
  // Second request should not call MCP again for the same tool
  expect(mcpCalls).toHaveLength(3);  // 3 tools from first request, none from second
});
```

### User Journey Tests

```typescript
// Test: Full workflow
test("completes full workflow: research → clarification → generation", async () => {
  // 1. Research request
  const res1 = await POST({
    phase: "research",
    request_text: "Generate account cache using Sterling APIs"
  });
  expect(res1.next_phase).toBe("clarification");
  const findings = extractFindings(res1.events);
  
  // 2. Clarification request
  const res2 = await POST({
    phase: "clarification",
    research_context: { research_complete: true, findings },
    request_text: "Generate code"
  });
  expect(res2.next_phase).toBe("generation");
  const questions = extractQuestions(res2.events);
  
  // 3. Generation request
  const res3 = await POST({
    phase: "generation",
    research_context: { research_complete: true, findings },
    clarifications: { questions: [{question: questions[0], answer: "Use caching"}] }
  });
  expect(res3.next_phase).toBe("done");
  const code = extractCode(res3.events);
  expect(code).toContain("class");
});
```

---

## WHY THIS DESIGN WORKS

### 1. **No Text Pattern Matching**
- Phase is explicit in request
- Backend validates consistency (research must have findings before generation)
- No regex failures, no phase flip-flopping

### 2. **No Tool Blocking**
- Tools are cached, not blocked
- Claude sees: "Tool already called, returning cached result" (expected behavior)
- Not: "Tool already called, ERROR" (confusing behavior)

### 3. **No History Trimming**
- Context window is 200k tokens; 6-8 messages is not a problem
- Keep full context; Claude doesn't lose track
- Phase detection never fails because phase is explicit

### 4. **No Weak Signals**
- System prompt is clear and phase-specific
- Tool availability matches phase (research tools in research, none in clarification, verification optional in generation)
- Claude responds to unambiguous instructions

### 5. **Stateless Backend, Clear Frontend State**
- Frontend owns session state and explicitly passes phase
- Backend validates consistency, doesn't re-derive phase
- Each request is independent but intentional

### 6. **Claude Responds Predictably**
- Clear system prompt → Clear behavior
- Tools match expected behavior → No confusion
- Caching prevents errors → No defensive loops

---

## MIGRATION PATH

### Step 1: Add New Request Format (Backward Compatible)
```typescript
// Support both old and new format
if (body.messages) {
  // Old format: extract phase from text patterns (fallback)
  // Warn in logs: "Using legacy message format; migrate to new format"
} else if (body.phase) {
  // New format: use explicit phase
}
```

### Step 2: Update Frontend (Zustand Store)
```typescript
// Add to store:
- research_context structure
- Phase validation in actions
// Keep existing message tracking for UI display
```

### Step 3: Implement Backend Changes
```typescript
// 1. Add request validation
// 2. Add tool caching
// 3. Add message history builder
// 4. Update system prompt
// 5. Simplify route handler logic
// 6. Add response format with events
```

### Step 4: Update Frontend UI
```typescript
// Update API calls to use new request format
// Handle new response events (phase_transition, tool_result, etc.)
// Display verification results
```

### Step 5: Remove Legacy Code
```typescript
// Remove:
- Text pattern phase detection
- Tool blocking logic
- History trimming
- MAX_ITERATIONS counter
// Reduce route.ts from ~500 lines to ~250 lines
```

---

## SUMMARY

**This design**:
- ✅ Removes all phase detection complexity
- ✅ Eliminates tool blocking and "already called" errors
- ✅ Keeps context intact for the entire session
- ✅ Uses clear, unambiguous signals (explicit phase + system prompt)
- ✅ Follows production patterns (research → clarification → generation, one-pass, optional verification)
- ✅ Reduces code by 60% (from ~500 lines to ~250 lines in route.ts)
- ✅ Improves reliability (no hidden state, no regex failures, no tool errors)
- ✅ Maintains user experience (same 3-phase flow, clearer separation)

**Result**: A clean, maintainable, production-ready code generation service that Claude can interact with confidently.