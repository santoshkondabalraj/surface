"""Auth settings, read from environment variables (frontend/.env locally, pod env in AKS)."""
import os
from dataclasses import dataclass, field

TOOL_ROLE_PREFIX = "tool:"
ALL_TOOLS_ROLE = "tool:*"
SCREEN_ROLE_PREFIX = "screen:"
ACTION_ROLE_PREFIX = "action:"

# Request header a caller (the agent service) sets to say which screen the request comes from
SCREEN_HEADER = "x-orbiter-screen"

# DRAFT - to be confirmed by the team. Read-only Sterling inventory APIs that call_oms_api may run.
# Anything that changes data (adjustInventory, reserveItemInventory, ...) stays blocked.
DEFAULT_OMS_API_ALLOWLIST = (
    "getATP",
    "getAvailableInventory",
    "getInventorySnapShot",
    "getInventorySupply",
    "getSupplyDetails",
    "getDemandDetails",
    "getInventoryAlertsList",
    "getInventoryItemList",
    "getInventoryReservationList",
    "getInventoryNodeControlList",
)


@dataclass(frozen=True)
class AuthConfig:
    enabled: bool
    keycloak_url: str = ""
    realm: str = ""
    audience: str = "orbiter-mcp"
    # Client whose client roles hold the tool:, screen: and action: permissions
    resource_client: str = "orbiter-mcp"
    # Credentials of the resource client's service account (create tool roles, read screen contents)
    resource_client_secret: str = ""
    # APIs call_oms_api may run (applies to every caller, admins included)
    oms_api_allowlist: frozenset[str] = field(default_factory=lambda: frozenset(DEFAULT_OMS_API_ALLOWLIST))

    @property
    def issuer(self) -> str:
        return f"{self.keycloak_url.rstrip('/')}/realms/{self.realm}"


def _oms_api_allowlist() -> frozenset[str]:
    configured = os.getenv("OMS_API_ALLOWLIST")
    if configured is None:
        return frozenset(DEFAULT_OMS_API_ALLOWLIST)
    return frozenset(api.strip() for api in configured.split(",") if api.strip())


def load_auth_config() -> AuthConfig:
    if os.getenv("AUTH_ENABLED", "true").lower() == "false":
        return AuthConfig(enabled=False, oms_api_allowlist=_oms_api_allowlist())

    keycloak_url = os.getenv("KEYCLOAK_URL", "")
    realm = os.getenv("KEYCLOAK_REALM", "")
    if not keycloak_url or not realm:
        raise RuntimeError(
            "Keycloak auth is enabled but KEYCLOAK_URL / KEYCLOAK_REALM are not set "
            "(set AUTH_ENABLED=false to run without auth)"
        )

    resource_client = os.getenv("KEYCLOAK_RESOURCE_CLIENT", "orbiter-mcp")
    return AuthConfig(
        enabled=True,
        keycloak_url=keycloak_url,
        realm=realm,
        audience=os.getenv("KEYCLOAK_AUDIENCE", resource_client),
        resource_client=resource_client,
        resource_client_secret=os.getenv("KEYCLOAK_RESOURCE_CLIENT_SECRET", ""),
        oms_api_allowlist=_oms_api_allowlist(),
    )
