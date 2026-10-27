"""Keycloak admin API access as the resource client's service account (orbiter-mcp).

The service account only has view-clients / manage-clients, enough to read and
create the client roles (tool:, screen:, action:) that hold the permissions.
"""
from contextlib import contextmanager
from dataclasses import dataclass
from urllib.parse import quote

import httpx

from security.config import AuthConfig


@dataclass
class ResourceClientAdmin:
    http: httpx.Client
    headers: dict
    roles_url: str  # .../clients/<uuid>/roles

    def role_names(self) -> set[str]:
        return set(self.role_descriptions())

    def role_descriptions(self) -> dict[str, str]:
        response = self.http.get(self.roles_url, params={"briefRepresentation": "true", "max": "-1"}, headers=self.headers)
        response.raise_for_status()
        return {role["name"]: role.get("description") or "" for role in response.json()}

    def composite_role_names(self, role_name: str) -> list[str]:
        """Client roles directly contained in a composite client role (e.g. screen:x → its tool: roles)."""
        response = self.http.get(f"{self.roles_url}/{quote(role_name, safe='')}/composites", headers=self.headers)
        if response.status_code == 404:
            return []
        response.raise_for_status()
        return [role["name"] for role in response.json() if role.get("clientRole")]


@contextmanager
def resource_client_admin(config: AuthConfig):
    """Logs in with the resource client's credentials and finds its admin URL."""
    if not config.resource_client_secret:
        raise RuntimeError("KEYCLOAK_RESOURCE_CLIENT_SECRET is not set")

    with httpx.Client(timeout=10) as http:
        token_response = http.post(
            f"{config.issuer}/protocol/openid-connect/token",
            data={
                "grant_type": "client_credentials",
                "client_id": config.resource_client,
                "client_secret": config.resource_client_secret,
            },
        )
        token_response.raise_for_status()
        headers = {"Authorization": f"Bearer {token_response.json()['access_token']}"}
        admin = f"{config.keycloak_url.rstrip('/')}/admin/realms/{config.realm}"

        clients = http.get(f"{admin}/clients", params={"clientId": config.resource_client}, headers=headers)
        clients.raise_for_status()
        client_uuid = clients.json()[0]["id"]

        yield ResourceClientAdmin(http=http, headers=headers, roles_url=f"{admin}/clients/{client_uuid}/roles")
