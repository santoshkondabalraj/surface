"""Which tools belong to each screen, read from Keycloak.

A screen is a composite client role "screen:<id>" containing "tool:<name>" roles,
so Keycloak stays the only place where screen contents are defined.
Results are cached for a few minutes; if Keycloak can't be read, the screen gets no tools.
"""
import asyncio
import time

import httpx

from security.audit_log import audit
from security.config import ALL_TOOLS_ROLE, SCREEN_ROLE_PREFIX, TOOL_ROLE_PREFIX, AuthConfig
from security.keycloak_admin import resource_client_admin

_CACHE_SECONDS = 300


class ScreenCatalog:
    def __init__(self, config: AuthConfig):
        self.config = config
        self._cache: dict[str, tuple[float, frozenset[str]]] = {}

    async def tools_for(self, screen_id: str) -> frozenset[str]:
        cached = self._cache.get(screen_id)
        if cached and time.monotonic() - cached[0] < _CACHE_SECONDS:
            return cached[1]
        try:
            tools = await asyncio.to_thread(self._load, screen_id)
        except (httpx.HTTPError, RuntimeError, IndexError) as e:
            audit.error("SCREEN-LOOKUP-FAILED screen=%s reason=%s (screen gets no tools)", screen_id, e)
            return frozenset()
        self._cache[screen_id] = (time.monotonic(), tools)
        return tools

    async def all_tools(self) -> frozenset[str]:
        """Every tool that has a "tool:<name>" role (the MCP server creates one per tool at startup)."""
        cached = self._cache.get("")
        if cached and time.monotonic() - cached[0] < _CACHE_SECONDS:
            return cached[1]
        try:
            tools = await asyncio.to_thread(self._load_all)
        except (httpx.HTTPError, RuntimeError, IndexError) as e:
            audit.error("TOOL-LOOKUP-FAILED reason=%s", e)
            return frozenset()
        self._cache[""] = (time.monotonic(), tools)
        return tools

    def _load_all(self) -> frozenset[str]:
        with resource_client_admin(self.config) as admin:
            roles = admin.role_names()
        return frozenset(
            role[len(TOOL_ROLE_PREFIX):] for role in roles
            if role.startswith(TOOL_ROLE_PREFIX) and role != ALL_TOOLS_ROLE
        )

    def _load(self, screen_id: str) -> frozenset[str]:
        with resource_client_admin(self.config) as admin:
            roles = admin.composite_role_names(f"{SCREEN_ROLE_PREFIX}{screen_id}")
        return frozenset(role[len(TOOL_ROLE_PREFIX):] for role in roles if role.startswith(TOOL_ROLE_PREFIX))
