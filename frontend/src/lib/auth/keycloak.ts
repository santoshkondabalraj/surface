// Keycloak (OpenID Connect) endpoints and token requests for the shared login client (orbiter-app).

export interface TokenResponse {
  access_token: string;
  expires_in: number;
  refresh_token: string;
  refresh_expires_in: number;
}

export function keycloakConfig() {
  const { KEYCLOAK_URL, KEYCLOAK_REALM, KEYCLOAK_CLIENT_ID, KEYCLOAK_CLIENT_SECRET } = process.env;
  if (!KEYCLOAK_URL || !KEYCLOAK_REALM || !KEYCLOAK_CLIENT_ID || !KEYCLOAK_CLIENT_SECRET) {
    throw new Error("Set KEYCLOAK_URL, KEYCLOAK_REALM, KEYCLOAK_CLIENT_ID and KEYCLOAK_CLIENT_SECRET in .env");
  }
  const issuer = `${KEYCLOAK_URL.replace(/\/$/, "")}/realms/${KEYCLOAK_REALM}`;
  return {
    clientId: KEYCLOAK_CLIENT_ID,
    clientSecret: KEYCLOAK_CLIENT_SECRET,
    authUrl: `${issuer}/protocol/openid-connect/auth`,
    tokenUrl: `${issuer}/protocol/openid-connect/token`,
    logoutUrl: `${issuer}/protocol/openid-connect/logout`,
    accountUrl: `${issuer}/account`,
  };
}

// Public URL of this app (Keycloak redirects back here)
export function appUrl(request: Request): string {
  return process.env.APP_URL?.replace(/\/$/, "") ?? new URL(request.url).origin;
}

async function postToKeycloak(url: string, params: Record<string, string>): Promise<Response> {
  const { clientId, clientSecret } = keycloakConfig();
  return fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/x-www-form-urlencoded" },
    body: new URLSearchParams({ ...params, client_id: clientId, client_secret: clientSecret }),
    cache: "no-store",
  });
}

export async function requestTokens(params: Record<string, string>): Promise<TokenResponse> {
  const response = await postToKeycloak(keycloakConfig().tokenUrl, params);
  if (!response.ok) {
    throw new Error(`Keycloak token request failed: ${response.status} ${await response.text()}`);
  }
  return (await response.json()) as TokenResponse;
}

// Ends the user's Keycloak session (best effort)
export async function endKeycloakSession(refreshToken: string): Promise<void> {
  try {
    await postToKeycloak(keycloakConfig().logoutUrl, { refresh_token: refreshToken });
  } catch {
    // Keycloak unreachable: the local session is cleared anyway
  }
}

// Reads a JWT's claims without verifying it. Only for tokens received directly
// from Keycloak's token endpoint; the MCP server verifies every token it accepts.
export function decodeJwtClaims(token: string): Record<string, unknown> {
  return JSON.parse(Buffer.from(token.split(".")[1], "base64url").toString("utf8"));
}
