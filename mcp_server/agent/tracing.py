"""LangSmith tracing for the agent service.

One trace per request; each Claude call and tool call is a child run inside it.
On when LANGSMITH_API_KEY is set and LANGSMITH_TRACING is not "false" (project: LANGSMITH_PROJECT).
Tracing problems are logged and never break a chat.
"""
import logging
import os
from datetime import datetime, timezone

from langsmith.run_trees import RunTree

logger = logging.getLogger(__name__)

# Claude Haiku 4.5 list prices (USD per million tokens), for the cost shown in LangSmith
_INPUT_PRICE_PER_MTOK = 0.80
_OUTPUT_PRICE_PER_MTOK = 4.00


def _enabled() -> bool:
    return bool(os.getenv("LANGSMITH_API_KEY")) and os.getenv("LANGSMITH_TRACING", "true").lower() != "false"


def now() -> datetime:
    return datetime.now(timezone.utc)


def usage_outputs(usage) -> dict:
    """Token counts and cost of one Claude call."""
    cost = (usage.input_tokens * _INPUT_PRICE_PER_MTOK + usage.output_tokens * _OUTPUT_PRICE_PER_MTOK) / 1_000_000
    return {
        "token_counts": {
            "input_tokens": usage.input_tokens,
            "output_tokens": usage.output_tokens,
            "cache_creation_input_tokens": usage.cache_creation_input_tokens or 0,
            "cache_read_input_tokens": usage.cache_read_input_tokens or 0,
        },
        "cost_usd": cost,
    }


class Trace:
    def __init__(self, name: str, inputs: dict, metadata: dict):
        self._root: RunTree | None = None
        if not _enabled():
            return
        try:
            self._root = RunTree(
                name=name,
                run_type="chain",
                inputs=inputs,
                project_name=os.getenv("LANGSMITH_PROJECT", "tastemaker-bot"),
                extra={"metadata": metadata},
            )
            self._root.post()
        except Exception as e:
            logger.warning("LangSmith trace not started: %s", e)
            self._root = None

    def span(self, name: str, run_type: str, inputs: dict, started: datetime,
             outputs: dict | None = None, error: str | None = None) -> None:
        if self._root is None:
            return
        try:
            child = self._root.create_child(name, run_type, inputs=inputs, start_time=started)
            child.end(outputs=outputs, error=error)
            child.post()
        except Exception as e:
            logger.warning("LangSmith span %s not sent: %s", name, e)

    def end(self, outputs: dict | None = None, error: str | None = None) -> None:
        if self._root is None:
            return
        try:
            self._root.end(outputs=outputs, error=error)
            self._root.patch()
        except Exception as e:
            logger.warning("LangSmith trace not finished: %s", e)
