import { createHash, randomBytes } from "node:crypto";
import { NextResponse, type NextRequest } from "next/server";
import { appUrl, keycloakConfig } from "@/lib/auth/keycloak";
import { LOGIN_COOKIE, seal } from "@/lib/auth/session-cookie";

// Only same-site paths, so the login can't be used to redirect elsewhere
function safeReturnTo(value: string | null): string {
  return value && value.startsWith("/") && !value.startsWith("//") ? value : "/";
}

// Starts login: sends the browser to Keycloak (authorization code flow with PKCE)
export async function GET(request: NextRequest) {
  const kc = keycloakConfig();
  const baseUrl = appUrl(request);
  const state = randomBytes(16).toString("base64url");
  const codeVerifier = randomBytes(32).toString("base64url");
  const codeChallenge = createHash("sha256").update(codeVerifier).digest("base64url");

  const authUrl = new URL(kc.authUrl);
  authUrl.search = new URLSearchParams({
    client_id: kc.clientId,
    response_type: "code",
    scope: "openid profile email",
    redirect_uri: `${baseUrl}/api/auth/callback`,
    state,
    code_challenge: codeChallenge,
    code_challenge_method: "S256",
  }).toString();

  const response = NextResponse.redirect(authUrl);
  response.cookies.set(
    LOGIN_COOKIE,
    seal({ state, codeVerifier, returnTo: safeReturnTo(request.nextUrl.searchParams.get("returnTo")) }),
    { httpOnly: true, sameSite: "lax", secure: baseUrl.startsWith("https:"), path: "/api/auth", maxAge: 600 }
  );
  return response;
}
