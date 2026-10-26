"""MCP connection on behalf of the user: their token, and optionally the screen (the MCP server picks the tools)."""
import os
from contextlib import asynccontextmanager

from mcp import ClientSession
from mcp.client.sse import sse_client

from security.config import SCREEN_HEADER


@asynccontextmanager
async def mcp_session(token: str | None, screen_id: str | None = None):
    server_url = os.getenv("MCP_SERVER_URL", "http://localhost:8001").rstrip("/")
    headers = {}
    if screen_id:
        headers[SCREEN_HEADER] = screen_id
    if token:
        headers["Authorization"] = f"Bearer {token}"
    async with sse_client(f"{server_url}/mcp/sse", headers=headers) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            yield session


def anthropic_tools(mcp_tools, cache: bool = True) -> list[dict]:
    """MCP tool definitions → Claude tool definitions; the last one marks the list for prompt caching."""
    tools = [
        {"name": tool.name, "description": tool.description or "", "input_schema": tool.input_schema}
        for tool in mcp_tools
    ]
    if cache and tools:
        tools[-1] = {**tools[-1], "cache_control": {"type": "ephemeral"}}
    return tools


def cached_history(messages: list[dict]) -> list[dict]:
    """Marks the second-to-last message so earlier turns are cached across requests."""
    result = []
    for i, message in enumerate(messages):
        is_history_boundary = i == len(messages) - 2 and len(messages) > 1
        content = message["content"]
        if is_history_boundary and isinstance(content, str) and content.strip():
            content = [{"type": "text", "text": content, "cache_control": {"type": "ephemeral"}}]
        result.append({"role": message["role"], "content": content})
    return result
