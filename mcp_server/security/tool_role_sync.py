"""Creates a Keycloak client role "tool:<name>" for every registered tool that doesn't have one yet.

Runs once at startup, so a newly added tool shows up in the Keycloak admin console
ready to be added to roles. Existing roles and role assignments are never changed.
"""
import httpx

from security.config import ALL_TOOLS_ROLE, TOOL_ROLE_PREFIX, AuthConfig
from security.keycloak_admin import resource_client_admin


def sync_tool_roles(config: AuthConfig, tools: dict[str, str]) -> None:
    """tools: tool name -> description. Failures are logged; the server still starts."""
    if not config.enabled:
        return
    if not config.resource_client_secret:
        print("[AUTH] Tool role sync skipped: KEYCLOAK_RESOURCE_CLIENT_SECRET not set")
        return

    try:
        created = _create_missing_roles(config, tools)
    except httpx.HTTPError as e:
        print(f"[AUTH] Tool role sync failed (tools still protected, new tools stay denied): {e}")
        return

    if created:
        print(f"[AUTH] Created Keycloak tool roles (not granted to any role yet): {', '.join(created)}")
    else:
        print(f"[AUTH] Keycloak tool roles up to date ({len(tools)} tools)")


def _create_missing_roles(config: AuthConfig, tools: dict[str, str]) -> list[str]:
    wanted = {ALL_TOOLS_ROLE: "All MCP tools, including tools added in the future"}
    wanted.update({f"{TOOL_ROLE_PREFIX}{name}": description for name, description in tools.items()})

    created = []
    with resource_client_admin(config) as admin:
        existing_names = admin.role_names()
        for role_name, description in sorted(wanted.items()):
            if role_name in existing_names:
                continue
            response = admin.http.post(
                admin.roles_url,
                json={"name": role_name, "description": _first_line(description)},
                headers=admin.headers,
            )
            # 409 = created meanwhile by another replica
            if response.status_code != 409:
                response.raise_for_status()
                created.append(role_name)
    return created


def _first_line(text: str | None) -> str:
    line = (text or "").strip().splitlines()[0] if (text or "").strip() else ""
    return line[:250]
