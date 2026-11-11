"""MCP connection on behalf of the user: their token (the MCP server picks the tools from their role)."""
import os
from contextlib import asynccontextmanager

from mcp import ClientSession
from mcp.client.streamable_http import create_mcp_http_client, streamable_http_client


@asynccontextmanager
async def mcp_session(token: str | None):
    server_url = os.getenv("MCP_SERVER_URL", "http://localhost:8001").rstrip("/")
    # Accept the URL with or without the endpoint path (".../mcp-http/" is common in .env files)
    server_url = server_url.removesuffix("/mcp-http")
    headers = {}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    async with create_mcp_http_client(headers=headers) as http_client:
        async with streamable_http_client(f"{server_url}/mcp-http/", http_client=http_client) as (read, write):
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
        elif is_history_boundary and isinstance(content, list) and content:
            # A remembered answer (see turn_memory) arrives as content blocks
            content = [*content[:-1], {**content[-1], "cache_control": {"type": "ephemeral"}}]
        result.append({"role": message["role"], "content": content})
    return result
