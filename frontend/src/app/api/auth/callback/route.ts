import { NextResponse, type NextRequest } from "next/server";
import { appUrl, decodeJwtClaims, requestTokens } from "@/lib/auth/keycloak";
import { cacheTokens } from "@/lib/auth/session";
import { LOGIN_COOKIE, SESSION_COOKIE, seal, unseal, type Session } from "@/lib/auth/session-cookie";

interface LoginAttempt {
  state: string;
  codeVerifier: string;
  returnTo: string;
}

// Keycloak's built-in roles, not shown to users
const HIDDEN_ROLES = new Set(["offline_access", "uma_authorization"]);

// Keycloak redirects here after login: exchange the code for tokens and start the session
export async function GET(request: NextRequest) {
  const params = request.nextUrl.searchParams;
  const login = unseal<LoginAttempt>(request.cookies.get(LOGIN_COOKIE)?.value);
  const code = params.get("code");

  if (params.get("error")) {
    return NextResponse.json({ error: `Login failed: ${params.get("error_description") ?? params.get("error")}` }, { status: 400 });
  }
  if (!login || !code || params.get("state") !== login.state) {
    return NextResponse.json({ error: "Login expired or invalid. Please open the app and log in again." }, { status: 400 });
  }

  const baseUrl = appUrl(request);
  const tokens = await requestTokens({
    grant_type: "authorization_code",
    code,
    redirect_uri: `${baseUrl}/api/auth/callback`,
    code_verifier: login.codeVerifier,
  });

  const claims = decodeJwtClaims(tokens.access_token) as {
    sub: string;
    preferred_username?: string;
    name?: string;
    realm_access?: { roles?: string[] };
  };
  const username = claims.preferred_username ?? claims.sub;
  const session: Session = {
    sub: claims.sub,
    username,
    name: claims.name ?? username,
    roles: (claims.realm_access?.roles ?? []).filter((r) => !HIDDEN_ROLES.has(r) && !r.startsWith("default-roles-")),
    refreshToken: tokens.refresh_token,
    expiresAt: Date.now() + tokens.refresh_expires_in * 1000,
  };
  cacheTokens(session.sub, tokens);

  const response = NextResponse.redirect(new URL(login.returnTo, baseUrl));
  response.cookies.set(SESSION_COOKIE, seal(session), {
    httpOnly: true,
    sameSite: "lax",
    secure: baseUrl.startsWith("https:"),
    path: "/",
    maxAge: tokens.refresh_expires_in,
  });
  response.cookies.set(LOGIN_COOKIE, "", { path: "/api/auth", maxAge: 0 });
  return response;
}
