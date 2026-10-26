// fetch() for the MCP server that sends the logged-in user's Keycloak access token.
import { getAccessToken, requireSession } from "./auth/session";
import type { Session } from "./auth/session-cookie";

export async function fetchWithUserToken(
  url: string | URL,
  init: RequestInit | undefined,
  session: Session | null
): Promise<Response> {
  const headers = new Headers(init?.headers);
  if (session) {
    headers.set("Authorization", `Bearer ${await getAccessToken(session)}`);
  }
  return fetch(url, { ...init, headers });
}

// For route handlers: uses the current request's user
export async function mcpFetch(url: string | URL, init?: RequestInit): Promise<Response> {
  return fetchWithUserToken(url, init, await requireSession());
}
