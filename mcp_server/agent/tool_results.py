"""Structured tool results: keeps the meaning of tool output (table, list, code, error...) for Claude and the UI.

Moved from the frontend's lib/tool-results.ts; output format unchanged.
"""
import json
from typing import Any

_TABLE_DISPLAY_LIMIT = 50


def structure_tool_result(tool_name: str, output: Any, execution_time_ms: int | None = None) -> dict:
    try:
        if isinstance(output, str):
            raw_output = output
            try:
                data = json.loads(output)
            except ValueError:
                data = output
        else:
            data = output
            raw_output = json.dumps(output, indent=2, default=str)

        return {
            "toolName": tool_name,
            "success": True,
            "content": _detect_and_structure(data, tool_name),
            "rawOutput": raw_output,
            "metadata": {"executionTimeMs": execution_time_ms},
        }
    except Exception as e:
        return {"toolName": tool_name, "success": False, "content": [], "error": str(e)}


def _detect_and_structure(data: Any, tool_name: str) -> list[dict]:
    if isinstance(data, dict) and "error" in data:
        return [{"type": "error", "data": data["error"], "metadata": {"retryable": False}}]

    if isinstance(data, list) and data:
        if all(isinstance(item, dict) for item in data):
            displayed = data[:_TABLE_DISPLAY_LIMIT]
            return [{
                "type": "table",
                "data": displayed,
                "metadata": {
                    "rowCount": len(data),
                    "columnCount": len(data[0]),
                    "displayedCount": len(displayed),
                    "truncated": len(data) > _TABLE_DISPLAY_LIMIT,
                },
            }]
        return [{"type": "list", "data": data, "metadata": {"displayedCount": len(data), "totalCount": len(data)}}]

    if isinstance(data, str):
        return [{"type": "code", "data": data, "metadata": {"language": _detect_language(data, tool_name)}}]

    if isinstance(data, (dict, list)):
        return [{"type": "object", "data": data}]

    return [{"type": "text", "data": str(data)}]


def _detect_language(content: str, tool_name: str) -> str:
    if "sql" in tool_name:
        return "sql"
    if "xml" in tool_name:
        return "xml"
    if "json" in tool_name:
        return "json"
    if "schema" in tool_name:
        return "yaml"
    if "SELECT" in content or "FROM" in content:
        return "sql"
    if "<" in content and "/>" in content:
        return "xml"
    if content.startswith("{") or content.startswith("["):
        return "json"
    if "```" in content:
        return "markdown"
    return "text"


def format_for_agent(result: dict) -> str:
    parts = []
    for block in result.get("content", []):
        kind, data, meta = block["type"], block["data"], block.get("metadata") or {}
        if kind == "table":
            message = f"Table with {len(data)} rows, {meta.get('columnCount', 0)} columns"
            if meta.get("truncated"):
                message += f" (showing {meta.get('displayedCount')}/{meta.get('totalCount')})"
            parts.append(f"{message}:\n{json.dumps(data, indent=2, default=str)}")
        elif kind == "list":
            parts.append(f"List of {meta.get('totalCount', 'unknown')} items:\n{json.dumps(data, indent=2, default=str)}")
        elif kind == "code":
            language = meta.get("language") or ""
            parts.append(f"Code ({language or 'text'}):\n```{language}\n{data}\n```")
        elif kind == "error":
            parts.append(f"Error: {data}")
        elif kind == "object":
            parts.append(f"Object:\n{json.dumps(data, indent=2, default=str)}")
        else:
            parts.append(str(data))

    blocks = "\n\n".join(parts)
    if not result.get("success"):
        return f"Tool error: {result.get('error')}\n{blocks}"
    return blocks


def mcp_result_payload(result) -> Any:
    """What the frontend used to receive from the MCP JS client: the content (or the whole result)."""
    dumped = result.model_dump(mode="json", by_alias=True, exclude_none=True)
    return dumped.get("content") or dumped
