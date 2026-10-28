"""Every tool that exists, read from Keycloak's "tool:<name>" roles (with their descriptions).

Used by the agent service to tell Claude which tools the user's role does and does not allow.
Results are cached for a few minutes; if Keycloak can't be read, the list is empty.
"""
import asyncio
import time

import httpx

from security.audit_log import audit
from security.config import ALL_TOOLS_ROLE, TOOL_ROLE_PREFIX, AuthConfig
from security.keycloak_admin import resource_client_admin

_CACHE_SECONDS = 300


class ToolCatalog:
    def __init__(self, config: AuthConfig):
        self.config = config
        self._all_tools: tuple[float, dict[str, str]] | None = None

    async def all_tools(self) -> dict[str, str]:
        """Every tool that has a "tool:<name>" role (the MCP server creates one per tool at startup) → its description."""
        if self._all_tools and time.monotonic() - self._all_tools[0] < _CACHE_SECONDS:
            return self._all_tools[1]
        try:
            tools = await asyncio.to_thread(self._load_all)
        except (httpx.HTTPError, RuntimeError, IndexError) as e:
            audit.error("TOOL-LOOKUP-FAILED reason=%s", e)
            return {}
        self._all_tools = (time.monotonic(), tools)
        return tools

    def _load_all(self) -> dict[str, str]:
        with resource_client_admin(self.config) as admin:
            roles = admin.role_descriptions()
        return {
            role[len(TOOL_ROLE_PREFIX):]: description for role, description in sorted(roles.items())
            if role.startswith(TOOL_ROLE_PREFIX) and role != ALL_TOOLS_ROLE
        }
