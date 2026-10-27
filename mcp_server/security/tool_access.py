"""Role-based tool access: each caller sees and can call only the tools their roles grant.

If the request names a screen (x-orbiter-screen header), the caller must have that
screen's permission and only gets the screen's tools that their roles also grant.
"""
import time
from typing import Any

from mcp.types import CallToolResult, TextContent

from security.audit_log import audit, user_label
from security.config import ALL_TOOLS_ROLE, SCREEN_HEADER, SCREEN_ROLE_PREFIX, TOOL_ROLE_PREFIX, AuthConfig
from security.screen_catalog import ScreenCatalog

OMS_API_TOOL = "call_oms_api"


def client_roles(claims: dict | None, resource_client: str) -> list[str]:
    """The token's client roles for the resource client (Keycloak expands composite roles into these)."""
    if not claims:
        return []
    return claims.get("resource_access", {}).get(resource_client, {}).get("roles", [])


def allowed_tools(claims: dict | None, resource_client: str) -> set[str]:
    """Tool names granted by the token's "tool:<name>" client roles ("*" = every tool)."""
    roles = client_roles(claims, resource_client)
    if ALL_TOOLS_ROLE in roles:
        return {"*"}
    return {role[len(TOOL_ROLE_PREFIX):] for role in roles if role.startswith(TOOL_ROLE_PREFIX)}


def _is_allowed(tool_name: str | None, allowed: set[str]) -> bool:
    return "*" in allowed or tool_name in allowed


def _denied(message: str) -> CallToolResult:
    return CallToolResult(content=[TextContent(type="text", text=message)], is_error=True)


class ToolAccessMiddleware:
    """MCP server middleware: filters tools/list and blocks tools/call by role and screen.

    Reads the claims that KeycloakAuthMiddleware put on the HTTP request
    carrying this MCP message. New tools are denied until a role grants them.
    """

    def __init__(self, config: AuthConfig):
        self.config = config
        self.screens = ScreenCatalog(config)

    async def __call__(self, ctx, call_next):
        if ctx.method not in ("tools/list", "tools/call"):
            return await call_next(ctx)

        claims = getattr(getattr(ctx.request, "state", None), "token_claims", None)
        user = user_label(claims)
        screen = _screen_of(ctx.request)

        if ctx.method == "tools/call":
            tool_name = (ctx.params or {}).get("name")
            arguments = (ctx.params or {}).get("arguments") or {}

            if self.config.enabled:
                allowed = await self._allowed_tools(claims, screen, user)
                if not _is_allowed(tool_name, allowed):
                    audit.warning("TOOL-DENIED   user=%s screen=%s tool=%s", user, screen or "-", tool_name)
                    reason = f"the '{screen}' screen" if screen else "your role"
                    return _denied(f"Access denied: {reason} does not allow the '{tool_name}' tool.")

            # Applies even with auth disabled: only allow-listed read-only OMS APIs may run
            if tool_name == OMS_API_TOOL:
                blocked = self._oms_api_block_reason(arguments)
                if blocked:
                    audit.warning("OMS-API-DENIED user=%s screen=%s %s", user, screen or "-", blocked)
                    return _denied(f"Access denied: {blocked}. Only read-only inventory APIs are allowed.")

            audit.info("TOOL-ALLOWED  user=%s screen=%s tool=%s", user, screen or "-", tool_name)
            started = time.perf_counter()
            result = await call_next(ctx)
            audit.info(
                "TOOL-DONE     user=%s screen=%s tool=%s status=%s %dms",
                user, screen or "-", tool_name, _call_status(result), (time.perf_counter() - started) * 1000,
            )
            return result

        result = await call_next(ctx)
        if not self.config.enabled:
            return result
        allowed = await self._allowed_tools(claims, screen, user)
        filtered = _filter_tool_list(result, allowed)
        visible = {_tool_name(t) for t in _tools_of(filtered)}
        no_access = sorted(_tool_name(t) for t in _tools_of(result) if _tool_name(t) not in visible)
        audit.info(
            "TOOLS-LISTED  user=%s screen=%s visible=%d/%d no_access=%s",
            user, screen or "-", len(visible), len(_tools_of(result)), ",".join(no_access) or "-",
        )
        return filtered

    async def _allowed_tools(self, claims: dict | None, screen: str | None, user: str) -> set[str]:
        user_tools = allowed_tools(claims, self.config.resource_client)
        if screen is None:
            return user_tools

        is_admin = "*" in user_tools
        if not is_admin and f"{SCREEN_ROLE_PREFIX}{screen}" not in client_roles(claims, self.config.resource_client):
            audit.warning("SCREEN-DENIED user=%s screen=%s", user, screen)
            return set()

        screen_tools = await self.screens.tools_for(screen)
        return set(screen_tools) if is_admin else user_tools & screen_tools

    def _oms_api_block_reason(self, arguments: dict) -> str | None:
        if arguments.get("is_flow") or arguments.get("service_name"):
            return "running services/flows is not allowed"
        api_name = arguments.get("api_name")
        if api_name not in self.config.oms_api_allowlist:
            return f"OMS API '{api_name}' is not on the read-only list"
        return None


def _screen_of(request) -> str | None:
    headers = getattr(request, "headers", None)
    value = headers.get(SCREEN_HEADER) if headers is not None else None
    return value.strip() or None if value else None


def _tool_name(tool: Any) -> str:
    return tool.get("name") if isinstance(tool, dict) else tool.name


def _tools_of(result: Any) -> list:
    return result.get("tools", []) if isinstance(result, dict) else result.tools


def _call_status(result: Any) -> str:
    is_error = result.get("isError") if isinstance(result, dict) else getattr(result, "is_error", False)
    return "error" if is_error else "ok"


def _filter_tool_list(result: Any, allowed: set[str]) -> Any:
    if "*" in allowed:
        return result
    if isinstance(result, dict):
        return {**result, "tools": [t for t in result.get("tools", []) if t.get("name") in allowed]}
    return result.model_copy(update={"tools": [t for t in result.tools if t.name in allowed]})
