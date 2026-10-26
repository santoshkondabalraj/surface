"""Keycloak authentication and role-based tool access for the Orbiter MCP server.

How access works:
- Every tool is a Keycloak client role named "tool:<tool name>" on the KEYCLOAK_RESOURCE_CLIENT
  client (default "orbiter-mcp"). "tool:*" grants every tool.
- Every screen is a composite client role "screen:<id>" that contains the tool roles it needs.
  Actions such as approving code are "action:<name>" roles.
- Business roles (e.g. product_manager) are Keycloak realm roles that contain screen roles.
- A request may name its screen (x-orbiter-screen header): it then only gets that screen's tools.
- At startup, missing "tool:<name>" roles are created in Keycloak for newly added tools.
  A new tool is granted to nobody until an admin adds it to a screen or role.
"""
from security.config import AuthConfig, load_auth_config
from security.keycloak_auth import add_keycloak_auth, KeycloakAuthMiddleware
from security.tool_access import ToolAccessMiddleware, client_roles
from security.tool_role_sync import sync_tool_roles

__all__ = [
    "AuthConfig",
    "load_auth_config",
    "add_keycloak_auth",
    "KeycloakAuthMiddleware",
    "ToolAccessMiddleware",
    "client_roles",
    "sync_tool_roles",
]
