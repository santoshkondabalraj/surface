// Current user's session and access token, for route handlers.
import { cookies } from "next/headers";
import { decodeJwtClaims, requestTokens, type TokenResponse } from "./keycloak";
import { SESSION_COOKIE, isAuthEnabled, readSession, type Session } from "./session-cookie";

interface CachedTokens {
  accessToken: string;
  accessExpiresAt: number;
  refreshToken: string;
}

declare global {
  // eslint-disable-next-line no-var
  var __orbiterTokens: Map<string, CachedTokens> | undefined;
}

// Latest tokens per user (by Keycloak user id), so requests don't each hit Keycloak
const tokenCache = (global.__orbiterTokens ??= new Map<string, CachedTokens>());

export class NotAuthenticatedError extends Error {}

export async function getSession(): Promise<Session | null> {
  return readSession((await cookies()).get(SESSION_COOKIE)?.value);
}

// Logged-in user, or null when AUTH_ENABLED=false
export async function requireSession(): Promise<Session | null> {
  if (!isAuthEnabled()) return null;
  const session = await getSession();
  if (!session) throw new NotAuthenticatedError("Not logged in");
  return session;
}

export function cacheTokens(sub: string, tokens: TokenResponse): void {
  tokenCache.set(sub, {
    accessToken: tokens.access_token,
    // Refresh 30s early so a token never expires mid-request
    accessExpiresAt: Date.now() + (tokens.expires_in - 30) * 1000,
    refreshToken: tokens.refresh_token,
  });
}

export function forgetTokens(sub: string): void {
  tokenCache.delete(sub);
}

export interface Permissions {
  // Screen ids from "screen:<id>" roles, e.g. "stock_availability"
  screens: string[];
  // Action ids from "action:<id>" roles, e.g. "approve_code"
  actions: string[];
  // "tool:*": every tool and screen
  isAdmin: boolean;
}

// Screens and actions from the user's current access token (always up to date with Keycloak)
export async function getPermissions(session: Session): Promise<Permissions> {
  const claims = decodeJwtClaims(await getAccessToken(session)) as {
    resource_access?: Record<string, { roles?: string[] }>;
  };
  const roles = claims.resource_access?.[process.env.KEYCLOAK_RESOURCE_CLIENT ?? "orbiter-mcp"]?.roles ?? [];
  const withPrefix = (prefix: string) => roles.filter((r) => r.startsWith(prefix)).map((r) => r.slice(prefix.length));
  return { screens: withPrefix("screen:"), actions: withPrefix("action:"), isAdmin: roles.includes("tool:*") };
}

export function canOpenScreen(permissions: Permissions, screen: string): boolean {
  return permissions.isAdmin || permissions.screens.includes(screen);
}

// User's access token for the MCP server, refreshed when it expires
export async function getAccessToken(session: Session): Promise<string> {
  const cached = tokenCache.get(session.sub);
  if (cached && Date.now() < cached.accessExpiresAt) {
    return cached.accessToken;
  }
  try {
    const tokens = await requestTokens({
      grant_type: "refresh_token",
      refresh_token: cached?.refreshToken ?? session.refreshToken,
    });
    cacheTokens(session.sub, tokens);
    return tokens.access_token;
  } catch {
    forgetTokens(session.sub);
    throw new NotAuthenticatedError("Your session has expired. Please log in again.");
  }
}
