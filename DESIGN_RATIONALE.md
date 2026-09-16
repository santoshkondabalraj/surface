# Design Rationale: Why This Approach is Better

**Purpose**: Explain the "why" behind each design decision, so maintainers understand the trade-offs and can evaluate alternatives.

---

## THE CORE INSIGHT

**Current Problem**: The system treats Claude like a state machine that responds to tool availability tricks:
- "If I remove research tools, Claude will ask questions"
- "If I block this tool, Claude will move to the next phase"
- "If I set max_iterations=10, Claude won't loop"

**Reality**: Claude is a language model that responds to **signals in the message history and instructions**, not to tricks. When you remove a tool Claude just called, it looks like a bug. When you block a tool it was about to use, it looks like an error. When you inject a "MANDATORY PHASE TRANSITION" message, Claude treats it as a suggestion.

**Solution**: Send clear, explicit signals instead of tricks:
- Pass phase explicitly (no regex detection)
- Cache tool results instead of blocking (no "already called" errors)
- Use system prompt for behavior (not tool availability manipulation)
- Keep full context (no aggressive history trimming)

---

## DECISION 1: Explicit Phase Passing vs. Text Pattern Detection

### Current Approach (Text Pattern Detection)

```typescript
const hasResearch = conversationHistory.includes("Research complete");
const hasClarifications =
  (conversationHistory.includes("**Q") || conversationHistory.includes("Q1:")) &&
  conversationHistory.toLowerCase().includes("answer") &&
  !conversationHistory.includes("⏳ Generating");
```

### Problems

1. **Fragile regex patterns**
   - If Claude says "I have completed the research phase" (instead of "Research complete"), detection fails
   - If "answer" appears in user input ("What's the answer?"), false positive
   - Patterns disappear after history trimming → phase detection flip-flops

2. **Information loss at request boundary**
   - Frontend knows phase (from Zustand store)
   - Backend re-derives phase from text (ignoring frontend state)
   - If they disagree, no error; just silently wrong

3. **No validation**
   - Backend can't verify "We're really in generation phase"
   - No way to catch mistakes like "Generation phase without answers to questions"

4. **Cascading failures**
   - Pattern match fails → Phase detection wrong
   - Wrong phase → Wrong tools available
   - Wrong tools → Claude confused
   - Claude confused → Loops

### New Approach (Explicit Phase)

```typescript
interface CodeGenerationRequest {
  session_id: string;
  phase: "research" | "clarification" | "generation";
  request_text: string;
  research_context?: ResearchContext;
  clarifications?: { questions: Clarification[] };
}
```

### Benefits

1. **No pattern matching**
   - Phase is source of truth
   - No regex failures, no pattern edge cases

2. **Clear validation**
   - Backend validates: "generation phase must have research_context AND clarifications"
   - Catches mistakes early with clear error messages

3. **Alignment between frontend and backend**
   - Frontend sends phase explicitly
   - Backend validates it matches request content
   - If mismatch, clear error (not silent wrong behavior)

4. **Resilience**
   - Even if history is trimmed, phase is explicit
   - Even if message content changes, phase is canonical

### Trade-off

**Cost**: Frontend must pass more data per request (research_context, clarifications)  
**Benefit**: Backend is stateless yet correct (no re-derivation, no fragility)

---

## DECISION 2: Tool Result Caching vs. Tool Blocking

### Current Approach (Tool Blocking)

```typescript
const researchToolsCalledThisSession = new Set<string>();

if (researchToolsCalledThisSession.has(toolUse.name)) {
  toolResults.push({
    type: "tool_result",
    tool_use_id: toolUse.id,
    content: "ERROR: Research tool '${toolUse.name}' has already been called..."
  });
  continue;
}
```

### Problems

1. **Claude sees it as an error**
   - Claude called a tool (successful)
   - Claude calls it again (or a similar tool)
   - Error: "Already called"
   - Claude thinks: "Did I make a mistake? Let me retry differently"
   - Result: Defensive looping

2. **Set is per-request, not per-session**
   - Session spans multiple requests (research → clarification → generation)
   - Set is recreated each request
   - "Already called" logic doesn't work across requests

3. **Prevents legitimate re-calls**
   - User in clarification phase: "Actually, I want to know about transactions too"
   - Backend says: "retrieve_skills_tool already called, can't call again"
   - But user is asking a different question!

4. **No caching benefit**
   - Tool is blocked, not cached
   - If user asks for same info, have to re-execute anyway
   - Or: Have to trim history to "reset" the Set

### New Approach (Tool Result Caching)

```typescript
class ToolResultCache {
  get(toolName: string, input: Record<string, unknown>): CachedResult | null {
    const key = `${toolName}:${JSON.stringify(input)}`;
    return this.cache.get(key) ?? null;
  }

  set(toolName: string, input: Record<string, unknown>, result: string): void {
    const key = `${toolName}:${JSON.stringify(input)}`;
    this.cache.set(key, { result, timestamp: Date.now() });
  }
}

// Usage
const cacheHit = toolCache.get(toolUse.name, toolUse.input);
if (cacheHit) {
  toolResults.push({
    type: "tool_result",
    tool_use_id: toolUse.id,
    content: `[Cached]\n${cacheHit.result}` // Expected behavior: return result
  });
} else {
  const result = await mcp.callTool(toolUse.name, toolUse.input);
  toolCache.set(toolUse.name, toolUse.input, result);
  toolResults.push({
    type: "tool_result",
    tool_use_id: toolUse.id,
    content: result
  });
}
```

### Benefits

1. **Claude sees expected behavior**
   - Call tool → Get result (either fresh or cached)
   - No "already called" errors
   - No defensive retry behavior

2. **Cache is keyed by (tool, input)**
   - Same call → Same cached result
   - Different input → Fresh call (correctly handles "I want to know about X" → "Now tell me about Y")
   - Prevents redundant MCP calls while allowing legitimate different questions

3. **Spans multiple requests**
   - Cache is global (or scoped per session)
   - Research phase caches results
   - Generation phase retrieves from same cache
   - Verification phase doesn't re-call same tool

4. **Reduces MCP load**
   - Research phase: 3 tools, ~1-2 calls each = 3-6 MCP calls
   - Generation phase: 0 MCP calls (all cached)
   - Verification phase: 0-3 MCP calls (mostly cached, maybe 1-2 uncached if different input)

### Trade-off

**Cost**: Cache key logic (but trivial: `toolName:JSON(input)`)  
**Benefit**: No errors, better UX, lower latency, lower MCP load

---

## DECISION 3: System Prompt for Phase Control vs. Tool Availability Tricks

### Current Approach (Tool Availability Manipulation)

```typescript
if (hasResearch && hasClarifications) {
  // FORCE CODE GENERATION: disable ALL tools
  availableTools = [];
} else if (hasResearch) {
  // Keep only verification tools
  availableTools = availableTools.filter(t =>
    (VERIFICATION_TOOLS as unknown as string[]).includes(t.name)
  );
}
```

### Problems

1. **Blunt instrument, confusing signal**
   - Claude sees: tools available, tools removed, tools unavailable
   - But: Why? What changed?
   - Claude guesses: Maybe I need to retry without tools? Or with different tools?

2. **Contradicts instructions**
   - System prompt says: "MAY call verification tools"
   - But: availableTools is empty
   - Claude: These contradict. Which do I follow?

3. **Middle-of-conversation changes**
   - Iteration 1: Tools available, Claude uses them
   - Iteration 2: Tools removed from availableTools
   - Claude sees history of using tools, but suddenly can't
   - Looks like a system error, not a phase transition

4. **No flexibility**
   - What if user in clarification phase asks: "Actually, can you look up X?"
   - System says: "Research tools removed" (based on hasResearch=true)
   - Can't respond to legitimate new research request

### New Approach (System Prompt for Phase)

```typescript
// PHASE 1: RESEARCH
// Call research tools to understand Sterling APIs and schemas...
// Use each tool 1-3 times as needed...

// PHASE 2: CLARIFICATION (only if phase == "clarification")
// Output ONLY 2-3 questions. NO tools.

// PHASE 3: CODE GENERATION (only if phase == "generation")
// Generate code. MAY call verification tools...

// Get phase-specific system prompt
const phaseSystemPrompt = getPhaseSystemPrompt(req.phase);

// Tool availability matches phase
const availableTools =
  req.phase === "research"
    ? allTools
    : req.phase === "clarification"
      ? []
      : verificationTools;
```

### Benefits

1. **Clear, explicit instruction**
   - Claude reads system prompt: "You are in PHASE 2: CLARIFICATION"
   - Behavior is unambiguous
   - No guessing what tools mean

2. **Matches tool availability**
   - Phase 1 (research): System says "call tools" → tools available → consistent
   - Phase 2 (clarification): System says "no tools" → tools empty → consistent
   - Phase 3 (generation): System says "optional tools" → verification tools available → consistent

3. **Flexible within phase**
   - Phase 1: Claude can call any tool multiple times
   - Phase 2: Claude outputs questions (no tools to confuse)
   - Phase 3: Claude generates code, optionally verifies
   - No mid-conversation surprises

4. **Signals phase clearly**
   - System prompt is first thing Claude reads
   - Phase intention is explicit
   - Claude doesn't have to infer phase from tool availability

### Trade-off

**Cost**: Two places encode phase (system prompt + availableTools)  
**Benefit**: Clear, unambiguous, flexible signal; no tool tricks; no confusion

---

## DECISION 4: Keep Full Context vs. Aggressive History Trimming

### Current Approach (Aggressive Trimming)

```typescript
// Keep only last 8 messages
anthropicMessages.splice(0, anthropicMessages.length, ...trimmedMessages.slice(-8));
```

### Problems

1. **Phase detection cascades failures**
   - Iteration 1: "Research complete" message added
   - hasResearch = true → Remove research tools
   - Iteration 2: Message history trimmed, "Research complete" disappears
   - hasResearch = false → Re-add research tools (phase flips!)

2. **Tool-use blocks deleted**
   - Iteration 1: Claude calls retrieve_skills_tool (tool_use + tool_result blocks)
   - History trimmed: tool_use block deleted
   - Iteration 2: Claude thinks it hasn't called retrieve_skills_tool yet
   - Retries → "Already called" error

3. **Over-optimization**
   - Context window is 200k tokens
   - 6-8 messages is ~1-2k tokens
   - Nowhere near token limit
   - Trimming for "performance" gains ~1% at cost of correctness

4. **Cascading complexity**
   - To handle trimming, add history re-derivation (to detect phase)
   - To handle re-derivation failures, add tool blocking
   - To handle tool blocking, add MAX_ITERATIONS counter
   - Total: 100+ lines of fragile interdependencies

### New Approach (Keep Full Context)

```typescript
// Build message history from explicit inputs
function buildMessageHistory(req: CodeGenerationRequest): MessageParam[] {
  const messages: MessageParam[] = [];
  
  messages.push({
    role: "user",
    content: req.request_text
  });
  
  if (req.research_context?.research_complete && req.research_context.findings?.length > 0) {
    messages.push({
      role: "assistant",
      content: `Research phase complete. Findings:\n...`
    });
  }
  
  if (req.clarifications?.questions && req.clarifications.questions.length > 0) {
    req.clarifications.questions.forEach(qa => {
      messages.push({ role: "assistant", content: `**Q${qa.index + 1}: ${qa.question}**` });
      messages.push({ role: "user", content: qa.answer });
    });
  }
  
  return messages;
}

// No trimming, no re-derivation, no cascading failures
```

### Benefits

1. **No phase detection needed**
   - Phase is explicit in request
   - Message history is built from explicit inputs
   - No regex, no pattern matching, no failure points

2. **Full context for Claude**
   - Claude sees entire conversation
   - No confusion from missing messages
   - Can refer back to earlier decisions

3. **Eliminates trimming-related bugs**
   - No trimming → No messages disappear
   - No disappearing messages → No phase flips
   - No phase flips → No cascading failures

4. **Simpler code**
   - Remove: 30 lines of history trimming logic
   - Remove: 30 lines of phase re-derivation
   - Remove: 50 lines of tool blocking logic
   - Result: ~110 fewer lines, all fragile dependencies gone

### Trade-off

**Cost**: Request must include research_context + clarifications  
**Benefit**: Full context, no cascading failures, simpler code, correct behavior

---

## DECISION 5: One-Tool-Call Round vs. MAX_ITERATIONS Loop

### Current Approach (Loop with MAX_ITERATIONS)

```typescript
const MAX_ITERATIONS = 10;
let loopIteration = 0;

while (true) {
  loopIteration++;
  if (loopIteration > MAX_ITERATIONS) {
    emit({ type: "text_delta", delta: `\n\n> ⚠️ Loop limit reached.` });
    break;
  }
  
  // Trim history
  const trimmedMessages = trimHistory(anthropicMessages);
  anthropicMessages.splice(0, anthropicMessages.length, ...trimmedMessages.slice(-8));
  
  // Call Claude
  const streamResponse = anthropic.messages.stream({ ... });
  
  // Collect tool calls, execute tools, add results
  for (const toolUse of toolUseBlocks) {
    // Execute or block
  }
  
  // Check if done
  if (noMoreToolCalls) {
    break;
  }
}
```

### Problems

1. **Loop is symptom, not cure**
   - Exist because of failures: "already called" errors, phase detection mistakes
   - Looping is trying to recover from these failures
   - Like treating fever instead of the infection

2. **MAX_ITERATIONS is arbitrary**
   - Why 10? Why not 5? Why not 20?
   - Doesn't solve underlying problem
   - If underlying problem fixed, MAX_ITERATIONS not needed

3. **Each iteration re-trims history**
   - Trimming destroys phase detection context
   - Iteration 2 sees different phase than Iteration 1
   - Tool behavior changes mid-loop

4. **Adds ~100 lines of code for a non-issue**
   - Loop counter, iteration logic, break conditions, error messages
   - All to prevent something that shouldn't happen if design is right

### New Approach (One-Tool-Call Round + Optional Final Pass)

```typescript
// FIRST CALL: With tools
const streamResponse = anthropic.messages.stream({
  model: MODEL,
  max_tokens: 16000,
  tools: availableTools,
  system: systemBlocks,
  messages: messageHistory,
});

// Collect tool calls
for await (const event of streamResponse) {
  if (event.type === "content_block_start" && event.content_block.type === "tool_use") {
    toolUseBlocks.push(event.content_block);
  }
}

// EXECUTE TOOLS (with caching)
for (const toolUse of toolUseBlocks) {
  const cached = toolCache.get(toolUse.name, toolUse.input);
  if (cached) {
    toolResults.push(cached);
  } else {
    toolResults.push(await mcp.callTool(...));
  }
}

// SECOND CALL (if tools were called): Final output, NO TOOLS
if (toolUseBlocks.length > 0) {
  messageHistory.push({ role: "assistant", content: [...] });
  messageHistory.push({ role: "user", content: toolResults });
  
  const finalResponse = await anthropic.messages.create({
    model: MODEL,
    max_tokens: 16000,
    tools: [], // NO TOOLS
    system: systemBlocks,
    messages: messageHistory,
  });
  
  // Stream final response
}
```

### Benefits

1. **No looping**
   - Tool-calling phase: 1 Claude call
   - Processing phase: 1 Claude call (if tools were called)
   - Total: 1-2 calls, deterministic

2. **No arbitrary limits**
   - No MAX_ITERATIONS counter
   - No "loop limit reached" errors
   - No guessing about loop safety

3. **Clear semantics**
   - First call: Gather information (tools available)
   - Process: Execute tools with caching
   - Second call: Generate output (no tools)
   - Each step has clear purpose

4. **Eliminates failure mode**
   - Current design: "To prevent looping, add MAX_ITERATIONS counter"
   - New design: "Don't loop in the first place"

### Trade-off

**Cost**: Slightly different flow (1 or 2 Claude calls instead of loop)  
**Benefit**: Deterministic behavior, no arbitrary limits, simpler code, clearer semantics

---

## DECISION 6: Request-Scoped vs. Session-Scoped State

### Current Approach (Request-Scoped)

```typescript
// Set is local to this request
const researchToolsCalledThisSession = new Set<string>();
const verificationToolsCalledThisSession = new Set<string>();

// Next request gets fresh sets
// "Session" is fictional; only lives in frontend store
// Backend has NO SESSION CONCEPT
```

### Problems

1. **"Session" means different things on frontend and backend**
   - Frontend: Session is persistent across requests (Zustand store)
   - Backend: Session is per-request (sets are local)
   - Mismatch creates confusion

2. **Tool enforcement doesn't work cross-request**
   - Request 1 (research): Call retrieve_skills_tool → Add to Set
   - Request 2 (clarification): Call retrieve_skills_tool again (Set is fresh)
   - Backend allows call (shouldn't, already called in Request 1)
   - Or: Request 2 doesn't see Request 1's call history

3. **No way to prevent duplicate calls across requests**
   - Caching can help (but only if same input)
   - Without global context, can't distinguish:
     - "Claude calling same tool twice in same response" (should cache)
     - "Claude calling same tool in different requests with different intent" (should call)

### New Approach (Implicit Session Tracking via Cache)

```typescript
class ToolResultCache {
  private globalCache: Map<string, CachedResult> = new Map(); // Across sessions
  private sessionCache: Map<string, CachedResult> = new Map(); // Within session
  
  loadSessionFindings(sessionId: string, findings: ResearchFinding[]): void {
    // Load prior session research into cache
    findings.forEach(f => {
      this.sessionCache.set(`${sessionId}:${toolName}:${input}`, cached);
    });
  }
}

// Cache is query-based (tool + input), not call-based
// If same query (tool + input) appears in Request 1 and Request 2, cache hit (correct)
// If different input in Request 2, cache miss (correct)
```

### Benefits

1. **Frontend and backend speak same language**
   - Frontend: Session is request + research_context + clarifications
   - Backend: Session is implicit in request contents
   - No mismatch, no confusion

2. **Tool calling is natural**
   - Not "must be called once per session"
   - But: "Same query returns cached result"
   - Claude calls same tool twice? Cache hit. Expected behavior.
   - Claude calls tool with different input? Cache miss. Expected behavior.

3. **Graceful degradation**
   - Cache hit: Fast, no MCP call
   - Cache miss: Fresh call, add to cache
   - Equally valid behaviors

4. **Eliminates false positives**
   - No "already called" errors blocking legitimate requests
   - Tool blocking logic gone

### Trade-off

**Cost**: Cache is more sophisticated (keyed by tool + input, not just tool)  
**Benefit**: Correct semantics, natural Claude behavior, no false positive errors

---

## SUMMARY: Design Principles

This design follows these principles:

1. **Explicit > Implicit**
   - Phase is explicit (not inferred)
   - State is explicit (passed in request)
   - Behavior is explicit (system prompt)

2. **Clear Signals > Tricks**
   - System prompt tells Claude what to do
   - Tools match the phase
   - No tool removal tricks

3. **Stateless Backend, Clear Frontend State**
   - Backend validates requests, doesn't maintain state
   - Frontend owns session state, passes it explicitly
   - No hidden assumptions

4. **Caching > Blocking**
   - Cache tool results instead of blocking calls
   - Expected behavior: Get cached result
   - No "already called" errors

5. **No Loops, No Limits**
   - Deterministic flow: 1-2 Claude calls
   - No MAX_ITERATIONS counter
   - No "loop limit reached" errors

6. **Full Context > Aggressive Trimming**
   - Context window is large; trimming unnecessary
   - Full context helps Claude reasoning
   - Eliminating trimming eliminates cascading bugs

---

## Conclusion

The current design treats Claude like a state machine that responds to tool tricks. The new design treats Claude like a language model that responds to clear instructions. By sending explicit signals instead of tricks, caching instead of blocking, and keeping full context, the system becomes:

- **Simpler** (~50% fewer lines of code)
- **Clearer** (no hidden state, no tricks)
- **More Reliable** (no phase flip-flopping, no tool blocking errors, no loops)
- **More Maintainable** (clear flow, clear intent)

This is how production agents actually work.