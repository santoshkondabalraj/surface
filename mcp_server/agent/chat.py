"""The chat tool loop (moved from the frontend's /api/chat route).

Claude answers, calling MCP tools as needed, until it has a final answer. Yields UI stream
events in the format the frontend reads: text_delta, tool_start, tool_input, tool_end,
tool_error, message_stop, error.
"""
import os
import time
from typing import AsyncIterator

from anthropic import AsyncAnthropic

from agent import turn_memory
from agent.mcp_session import anthropic_tools, cached_history, mcp_session
from agent.tool_results import format_for_agent, mcp_result_payload, structure_tool_result
from agent.tracing import Trace, now, usage_outputs

MODEL = os.getenv("AGENT_MODEL", "claude-haiku-5-5")
MAX_TOKENS = 16000
# Loop control: prevent runaway loops and wasted tokens
MAX_ITERATIONS = 15
MAX_TOTAL_OUTPUT_TOKENS = 96000
REQUEST_TIMEOUT_SECONDS = 300

_EMPTY_MARKERS = ("no results", "not found", "empty", "[]", "{}")


def _looks_empty(output: str) -> bool:
    text = output.strip().lower()
    return not text or any(marker in text for marker in _EMPTY_MARKERS)


async def run_chat(
    messages: list[dict],
    token: str | None,
    system_prompts: list[str],
    trace: Trace,
    user: str = "-",
) -> AsyncIterator[dict]:
    """system_prompts: the first is cached (the large shared prompt), the rest are per-request additions.

    user: whose conversation this is; earlier answers' tool calls are remembered per user.
    """
    client = AsyncAnthropic()
    started = time.monotonic()
    streamed_text = []  # every text piece sent to the UI: the answer as the website stores it

    async with mcp_session(token) as mcp:
        tools = anthropic_tools((await mcp.list_tools()).tools)
        # For the log only; not sent to the UI
        yield {"type": "tools_available", "tools": [t["name"] for t in tools]}
        system =[{"type": "text", "text": system_prompts[0], "cache_control": {"type": "ephemeral"}}]
        system += [{"type": "text", "text": text} for text in system_prompts[1:]]
        conversation = cached_history(turn_memory.restore(user, messages))
        turn_start = len(conversation)
        total_output_tokens = 0

        for iteration in range(1, MAX_ITERATIONS + 1):
            elapsed = time.monotonic() - started
            if elapsed > REQUEST_TIMEOUT_SECONDS:
                yield {"type": "error", "message": "Request timeout exceeded (5 minutes). Agentic loop terminated."}
                yield {"type": "message_stop"}
                return
            if elapsed > REQUEST_TIMEOUT_SECONDS * 0.8 and iteration % 5 == 0:
                notice = "\n⏱️ Approaching timeout (4+ minutes elapsed). Wrapping up...\n"
                streamed_text.append(notice)
                yield {"type": "text_delta", "delta": notice}
            if total_output_tokens > MAX_TOTAL_OUTPUT_TOKENS:
                yield {"type": "text_delta",
                       "delta": "\n\n> ⚠️ **Response too long** — exceeded token limits. The query may be generating excessive output."}
                yield {"type": "message_stop"}
                return

            request = {"model": MODEL, "max_tokens": MAX_TOKENS, "system": system, "messages": conversation}
            if tools:
                request["tools"] = tools

            call_started = now()
            async with client.messages.stream(**request) as stream:
                async for event in stream:
                    if event.type == "content_block_start" and event.content_block.type == "tool_use":
                        # Emit immediately so the UI shows the tool name while input streams in
                        yield {"type": "tool_start", "toolCallId": event.content_block.id,
                               "toolName": event.content_block.name, "input": {}}
                    elif event.type == "content_block_delta" and event.delta.type == "text_delta":
                        streamed_text.append(event.delta.text)
                        yield {"type": "text_delta", "delta": event.delta.text}
                final = await stream.get_final_message()

            total_output_tokens += final.usage.output_tokens
            response_text = "\n".join(b.text for b in final.content if b.type == "text")
            tool_uses = [b for b in final.content if b.type == "tool_use"]
            trace.span(
                f"Claude API Call (Loop {iteration})", "llm",
                inputs={"model": MODEL, "messageCount": len(conversation), "toolsProvided": [t["name"] for t in tools],
                        "systemPrompt": "\n".join(system_prompts), "messages": conversation},
                started=call_started,
                outputs={"stopReason": final.stop_reason, "response": response_text,
                         "toolCalls": [{"name": b.name, "input": b.input} for b in tool_uses],
                         **usage_outputs(final.usage)},
            )

            if final.stop_reason == "max_tokens" and not tool_uses:
                yield {"type": "text_delta",
                       "delta": "\n\n> ⚠️ **Response truncated** — the model ran out of output tokens before completing. "
                                "Try breaking your request into smaller steps."}
                yield {"type": "message_stop"}
                return
            if not tool_uses:
                if final.stop_reason == "tool_use" and iteration >= 3:
                    yield {"type": "text_delta",
                           "delta": f"\n\n> ⚠️ **Stuck in loop** — agent isn't making progress after {iteration} iterations. "
                                    "Try rephrasing your question."}
                # Natural end: the agent gave its final answer. Remember the tool calls behind it
                # so the next question in this conversation still has them.
                final_message = {"role": "assistant", "content": [b.model_dump(exclude_none=True) for b in final.content]}
                turn_memory.remember(user, "".join(streamed_text), [*conversation[turn_start:], final_message])
                yield {"type": "message_stop"}
                return

            tool_results = []
            empty_tools = []
            for block in tool_uses:
                yield {"type": "tool_input", "toolCallId": block.id, "input": block.input}
                tool_started, tool_clock = now(), time.monotonic()
                try:
                    result = await mcp.call_tool(block.name, block.input)
                    duration_ms = round((time.monotonic() - tool_clock) * 1000)
                    structured = structure_tool_result(block.name, mcp_result_payload(result), duration_ms)
                    output = format_for_agent(structured)
                    yield {"type": "tool_end", "toolCallId": block.id, "output": output, "structured": structured}
                    trace.span(f"Tool: {block.name}", "tool", inputs=block.input, started=tool_started,
                               outputs={"result": output, "isError": bool(result.is_error)})
                    tool_results.append({"type": "tool_result", "tool_use_id": block.id, "content": output,
                                         "is_error": bool(result.is_error)})
                    if _looks_empty(output):
                        empty_tools.append(block.name)
                except Exception as e:
                    yield {"type": "tool_error", "toolCallId": block.id, "error": str(e)}
                    trace.span(f"Tool: {block.name}", "tool", inputs=block.input, started=tool_started, error=str(e))
                    tool_results.append({"type": "tool_result", "tool_use_id": block.id,
                                         "content": f"Error: {e}", "is_error": True})

            # Empty results: point Claude to the escalation strategy instead of retrying
            if empty_tools:
                tool_results.append({"type": "text", "text": "\n".join(
                    f"⚠️ {name} returned empty results. See mcp_server/TOOL_ORCHESTRATION.md for escalation strategy."
                    for name in empty_tools)})

            conversation.append({"role": "assistant", "content": [b.model_dump(exclude_none=True) for b in final.content]})
            conversation.append({"role": "user", "content": tool_results})

        yield {"type": "text_delta",
               "delta": f"\n\n> ⚠️ **Loop limit reached** — completed {MAX_ITERATIONS} iterations. This query may be too "
                        "complex or the agent may be in a loop. Try rephrasing your question."}
        yield {"type": "message_stop"}
