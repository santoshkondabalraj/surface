import { Client } from "@modelcontextprotocol/sdk/client/index.js";
import { SSEClientTransport } from "@modelcontextprotocol/sdk/client/sse.js";
import { requireSession } from "./auth/session";
import type { Session } from "./auth/session-cookie";
import { fetchWithUserToken } from "./mcp-auth";

declare global {
  // eslint-disable-next-line no-var
  var __mcpClients: Map<string, Promise<Client>> | undefined;
}

// One MCP connection per logged-in user (and screen): the MCP server decides which tools
// each connection can see from that user's Keycloak roles and the screen.
const clients = (global.__mcpClients ??= new Map<string, Promise<Client>>());

function clientKey(session: Session | null, screen?: string): string {
  return `${session?.sub ?? "anonymous"}|${screen ?? ""}`;
}

async function connect(session: Session | null, screen?: string): Promise<Client> {
  const serverUrl = process.env.MCP_SERVER_URL ?? "http://localhost:8001";
  // Every request on this connection (SSE stream and message POSTs) carries a fresh user token
  const transport = new SSEClientTransport(new URL(`${serverUrl}/mcp/sse`), {
    fetch: (url, init) => {
      const headers = new Headers(init?.headers);
      if (screen) headers.set("X-Orbiter-Screen", screen);
      return fetchWithUserToken(url, { ...init, headers }, session);
    },
  });
  const client = new Client({ name: "orbiter-frontend", version: "1.0.0" });
  await client.connect(transport);
  return client;
}

// MCP client for the user of the current request; with a screen, only that screen's tools
export async function getMCPClient(screen?: string): Promise<Client> {
  const session = await requireSession();
  const key = clientKey(session, screen);

  let client = clients.get(key);
  if (!client) {
    client = connect(session, screen);
    clients.set(key, client);
    client.catch(() => clients.delete(key));
  }
  return client;
}

export async function resetMCPClient(screen?: string): Promise<void> {
  const session = await requireSession().catch(() => null);
  const key = clientKey(session, screen);
  const client = clients.get(key);
  clients.delete(key);
  try {
    await (await client)?.close();
  } catch {
    // ignore connect/close errors
  }
}
