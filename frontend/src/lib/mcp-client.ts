import { Client } from "@modelcontextprotocol/sdk/client/index.js";
import { SSEClientTransport } from "@modelcontextprotocol/sdk/client/sse.js";

declare global {
  // eslint-disable-next-line no-var
  var __mcpClient: Client | undefined;
  // eslint-disable-next-line no-var
  var __mcpConnectPromise: Promise<Client> | undefined;
}

export async function getMCPClient(): Promise<Client> {
  if (global.__mcpClient) {
    return global.__mcpClient;
  }
  if (global.__mcpConnectPromise) {
    return global.__mcpConnectPromise;
  }

  global.__mcpConnectPromise = (async () => {
    const serverUrl = process.env.MCP_SERVER_URL ?? "http://localhost:8001";
    const transport = new SSEClientTransport(new URL(`${serverUrl}/mcp/sse`));
    const client = new Client({ name: "orbiter-frontend", version: "1.0.0" });
    await client.connect(transport);
    global.__mcpClient = client;
    global.__mcpConnectPromise = undefined;
    return client;
  })();

  return global.__mcpConnectPromise;
}

export async function resetMCPClient(): Promise<void> {
  try {
    await global.__mcpClient?.close();
  } catch {
    // ignore close errors
  }
  global.__mcpClient = undefined;
  global.__mcpConnectPromise = undefined;
}
