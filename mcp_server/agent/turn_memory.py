"""Remembers the tool calls behind each chat answer, so follow-up questions keep them.

The website sends the conversation back as plain text: earlier answers arrive without
the tool calls and results they were built from. The model then sees numbers it can't
trace to any tool result, and may doubt or retract its own correct answers.

After each answer that used tools, the full exchange (tool calls, results, final text)
is stored here, keyed by the user and the answer's text. When that answer comes back in
a later request, it is swapped for the stored exchange. Kept in memory: after a restart,
older answers simply arrive as plain text, as before.
"""
import hashlib
import threading
import time
from collections import OrderedDict

_MAX_ANSWERS = 1000
_TTL_SECONDS = 6 * 60 * 60
# Large tool outputs (e.g. SQL tables) are cut down so long chats stay within limits
_MAX_TOOL_RESULT_CHARS = 8000

_answers: OrderedDict[str, tuple[float, list[dict]]] = OrderedDict()
_lock = threading.Lock()


def _key(user: str, answer_text: str) -> str:
    # Whitespace-insensitive: the website may join streamed pieces slightly differently
    normalized = " ".join(answer_text.split())
    return hashlib.sha256(f"{user}\n{normalized}".encode()).hexdigest()


def _trimmed(message: dict) -> dict:
    if message["role"] != "user" or not isinstance(message["content"], list):
        return message
    content = []
    for block in message["content"]:
        text = block.get("content")
        if block.get("type") == "tool_result" and isinstance(text, str) and len(text) > _MAX_TOOL_RESULT_CHARS:
            block = {**block, "content": text[:_MAX_TOOL_RESULT_CHARS] + "\n...[truncated]"}
        content.append(block)
    return {**message, "content": content}


def remember(user: str, answer_text: str, exchange: list[dict]) -> None:
    """exchange: the assistant/user messages of one answer, ending with the final assistant message."""
    if not answer_text.strip() or len(exchange) < 2:
        return  # no tools were used: the plain text already says everything
    with _lock:
        _answers[_key(user, answer_text)] = (time.monotonic(), [_trimmed(m) for m in exchange])
        _answers.move_to_end(_key(user, answer_text))
        while len(_answers) > _MAX_ANSWERS:
            _answers.popitem(last=False)


def restore(user: str, messages: list[dict]) -> list[dict]:
    """The conversation with each remembered answer expanded back into its tool calls and results."""
    now = time.monotonic()
    restored = []
    with _lock:
        for message in messages:
            stored = None
            if message["role"] == "assistant" and isinstance(message["content"], str):
                entry = _answers.get(_key(user, message["content"]))
                if entry and now - entry[0] < _TTL_SECONDS:
                    stored = entry[1]
            restored.extend(stored if stored else [message])
    return restored
