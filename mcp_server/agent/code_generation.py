"""Code Builder flow (moved from the frontend's /api/code-generation route).

Three phases, one Claude call each:
  research       → tools available; results summarised as RESEARCH EVIDENCE
  clarification  → no tools; asks 2-3 questions grounded in the research context
  generation     → no tools; returns complete Java code
"""
import json
import time
from typing import AsyncIterator

from anthropic import AsyncAnthropic

from agent.chat import MAX_TOKENS, MODEL
from agent.mcp_session import anthropic_tools, cached_history, mcp_session
from agent.prompts import CODE_GEN_PHASE_PROMPTS, CODE_GEN_SYSTEM_PROMPT
from agent.tool_results import structure_tool_result
from agent.tracing import Trace, now, usage_outputs

CODE_BUILDER_SCREEN = "code_builder"
# Keep the history lean: research results can be large
HISTORY_MESSAGES = 6
# Tool results passed back to Claude are cut to this size
MAX_TOOL_RESULT_CHARS = 5000
# Research context kept per tool (first characters of the raw result)
MAX_CONTEXT_CHARS = 10000


async def run_code_generation(
    messages: list[dict],
    phase: str,
    research_context: dict | None,
    clarifications: list[dict] | None,
    token: str | None,
    trace: Trace,
) -> AsyncIterator[dict]:
    client = AsyncAnthropic()
    tool_metrics: dict[str, dict] = {}
    research_results: dict[str, str] = {}

    async with mcp_session(token, CODE_BUILDER_SCREEN) as mcp:
        all_tools = anthropic_tools((await mcp.list_tools()).tools)
        yield {"type": "tools_available", "tools": [t["name"] for t in all_tools]}
        # Clarification and generation must not research: no tools
        tools = all_tools if phase == "research" else []

        system = [
            {"type": "text", "text": CODE_GEN_SYSTEM_PROMPT, "cache_control": {"type": "ephemeral"}},
            {"type": "text", "text": CODE_GEN_PHASE_PROMPTS[phase]},
        ]
        if phase == "clarification" and research_context:
            system.append({"type": "text", "text": (
                "\n## RESEARCH CONTEXT (Evidence-Based Findings)\n\n"
                "The following findings are grounded in actual tool results (retrieve_skills_tool, query_kg, "
                "sterling_framework_guide).\nUse these findings to ask targeted clarification questions.\n\n"
                + json.dumps(research_context, indent=2, default=str)
            )})

        conversation = cached_history(messages[-HISTORY_MESSAGES:])
        request = {"model": MODEL, "max_tokens": MAX_TOKENS, "system": system, "messages": conversation}
        if tools:
            request["tools"] = tools

        call_started = now()
        async with client.messages.stream(**request) as stream:
            async for event in stream:
                if event.type == "content_block_start" and event.content_block.type == "tool_use":
                    yield {"type": "tool_start", "toolName": event.content_block.name,
                           "toolCallId": event.content_block.id, "input": {}}
                elif event.type == "content_block_delta" and event.delta.type == "text_delta":
                    yield {"type": "text_delta", "delta": event.delta.text}
            final = await stream.get_final_message()

        tool_uses = [b for b in final.content if b.type == "tool_use"]
        trace.span(
            f"Claude API: {phase} (call 1)", "llm",
            inputs={"model": MODEL, "phase": phase, "messages_count": len(conversation), "tools_available": len(tools)},
            started=call_started,
            outputs={"stop_reason": final.stop_reason, "content_blocks": len(final.content),
                     "tool_calls": len(tool_uses), **usage_outputs(final.usage)},
        )

        if not tool_uses:
            if phase == "generation":
                texts = [b.text for b in final.content if b.type == "text"]
                if texts:
                    yield {"type": "text_delta",
                           "delta": f"\n[DEBUG] Generation response (first 500 chars): {texts[0][:500]}\n"}
                    yield {"type": "text_delta", "delta": f"[DEBUG] Full response length: {len(texts[0])}\n"}
                else:
                    yield {"type": "text_delta",
                           "delta": "\n[DEBUG] ERROR: No text blocks in generation response.\n"}
            yield {"type": "message_stop"}
        else:
            # Research: run the requested tools once (one Claude call per phase)
            seen: dict[str, str] = {}
            for block in tool_uses:
                cache_key = f"{block.name}:{json.dumps(block.input, sort_keys=True, default=str)}"
                if cache_key in seen:
                    yield {"type": "tool_end", "toolCallId": block.id,
                           "output": f"[Cached result] {seen[cache_key][:200]}..."}
                    continue

                tool_started, tool_clock = now(), time.monotonic()
                try:
                    result = await mcp.call_tool(block.name, block.input)
                    duration_ms = round((time.monotonic() - tool_clock) * 1000)
                    tool_metrics[block.name] = {"duration": duration_ms}

                    raw = json.dumps(result.model_dump(mode="json", by_alias=True, exclude_none=True), default=str)
                    seen[cache_key] = raw
                    if phase == "research":
                        research_results[block.name] = raw[:MAX_CONTEXT_CHARS]

                    full_output = json.dumps(structure_tool_result(block.name, json.loads(raw)), default=str)
                    output = full_output
                    if len(output) > MAX_TOOL_RESULT_CHARS:
                        output = output[:MAX_TOOL_RESULT_CHARS] + "\n... [result truncated for token limit]"
                    yield {"type": "tool_end", "toolCallId": block.id, "output": output}
                    trace.span(f"Tool: {block.name}", "tool", inputs={"tool": block.name, "input": block.input},
                               started=tool_started,
                               outputs={"full_result": full_output, "result_length": len(full_output),
                                        "compressed_length": len(output),
                                        "was_compressed": len(full_output) > len(output)})
                except Exception as e:
                    yield {"type": "tool_error", "toolCallId": block.id, "error": str(e)}
                    trace.span(f"Tool: {block.name}", "tool", inputs={"tool": block.name, "input": block.input},
                               started=tool_started, error=str(e))

        if phase == "research" and research_results:
            summary = "\n\n---\n\n".join(f"[Source: {tool}]\n{result[:500]}..." for tool, result in research_results.items())
            yield {"type": "text_delta", "delta": f"\n\n## RESEARCH EVIDENCE\n\n{summary}"}

    phase_outputs: dict = {"tool_metrics": tool_metrics, "total_calls": 1}
    if phase == "research":
        phase_outputs["tools_called"] = list(tool_metrics)
    elif phase == "clarification":
        phase_outputs["research_context_provided"] = bool(research_context)
    else:
        phase_outputs["research_context_provided"] = bool(research_context)
        phase_outputs["clarifications_provided"] = len(clarifications or [])
        phase_outputs["evidence_chain"] = "research → clarification → generation"
    trace.end(outputs=phase_outputs)
