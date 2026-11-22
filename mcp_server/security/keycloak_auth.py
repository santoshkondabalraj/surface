"""Bearer-token check on every HTTP request (MCP endpoints and /api routes)."""
import asyncio
import json

import jwt

from security.audit_log import audit, user_label, user_roles
from security.config import AuthConfig

# Paths reachable without a token (Kubernetes liveness probe)
PUBLIC_PATHS = {"/health"}

# MCP Streamable HTTP endpoint paths (see server.py)
MCP_PATHS = {"/mcp-http", "/mcp-http/", "/mcp", "/mcp/"}


class KeycloakAuthMiddleware:
    """Rejects requests without a valid Keycloak access token.

    Plain ASGI middleware (not BaseHTTPMiddleware) so MCP streaming responses are
    passed through untouched. Verified claims are stored on the request as
    request.state.token_claims for the tool access check.
    """

    def __init__(self, app, config: AuthConfig):
        self.app = app
        self.config = config
        # Keycloak's signing keys; cached, refetched only when an unknown key id shows up
        self.jwks = jwt.PyJWKClient(f"{config.issuer}/protocol/openid-connect/certs", cache_keys=True)

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope["path"] in PUBLIC_PATHS or scope["method"] == "OPTIONS":
            await self.app(scope, receive, send)
            return

        path = scope["path"]
        token = _bearer_token(scope)
        if token is None:
            audit.warning("REJECTED      path=%s reason=Missing bearer token", path)
            await _send_error(send, 401, "Missing bearer token")
            return

        try:
            claims = await asyncio.to_thread(self._verify, token)
        except jwt.PyJWKClientConnectionError:
            audit.error("REJECTED      path=%s reason=Cannot reach Keycloak at %s", path, self.config.issuer)
            await _send_error(send, 503, "Cannot reach Keycloak to verify token")
            return
        except jwt.PyJWTError as e:
            audit.warning("REJECTED      path=%s reason=Invalid token: %s", path, e)
            await _send_error(send, 401, f"Invalid token: {e}")
            return

        # One line per new MCP session (the first request carries no mcp-session-id), not per message
        if path in MCP_PATHS and scope["method"] == "POST" and not _header(scope, b"mcp-session-id"):
            audit.info("LOGIN-CONNECT user=%s roles=%s", user_label(claims), user_roles(claims))

        scope.setdefault("state", {})["token_claims"] = claims
        await self.app(scope, receive, send)

    def _verify(self, token: str) -> dict:
        signing_key = self.jwks.get_signing_key_from_jwt(token)
        return jwt.decode(
            token,
            signing_key.key,
            algorithms=["RS256"],
            audience=self.config.audience,
            issuer=self.config.issuer,
        )


def _header(scope, wanted: bytes) -> str | None:
    for name, value in scope["headers"]:
        if name == wanted:
            return value.decode("latin-1")
    return None


def _bearer_token(scope) -> str | None:
    scheme, _, token = (_header(scope, b"authorization") or "").partition(" ")
    if scheme.lower() == "bearer" and token:
        return token
    return None


async def _send_error(send, status: int, message: str):
    await send({
        "type": "http.response.start",
        "status": status,
        "headers": [
            (b"content-type", b"application/json"),
            (b"www-authenticate", b'Bearer realm="orbiter"'),
        ],
    })
    await send({"type": "http.response.body", "body": json.dumps({"error": message}).encode()})


def add_keycloak_auth(app, config: AuthConfig) -> None:
    """Protect every route except /health. Call after other add_middleware calls so it runs first."""
    if not config.enabled:
        print("[AUTH] DISABLED (AUTH_ENABLED=false) - all endpoints and tools are open")
        return
    app.add_middleware(KeycloakAuthMiddleware, config=config)
    print(f"[AUTH] Keycloak auth enabled (issuer={config.issuer}, audience={config.audience})")
