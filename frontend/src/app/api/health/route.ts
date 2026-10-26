export const maxDuration = 60; // Health check should be fast

export async function GET() {
  const timestamp = new Date().toISOString();

  try {
    // MCP server's public liveness endpoint (tool connections need a logged-in user)
    const serverUrl = process.env.MCP_SERVER_URL ?? "http://localhost:8001";
    const mcpHealth = await fetch(`${serverUrl}/health`, { cache: "no-store", signal: AbortSignal.timeout(5000) });
    if (!mcpHealth.ok) {
      throw new Error(`MCP server health check returned ${mcpHealth.status}`);
    }

    // If we get here, MCP client is available
    return Response.json({
      status: "healthy",
      timestamp,
      services: {
        frontend: "ok",
        mcp: "ok"
      },
      version: "1.0.0"
    });
  } catch (error) {
    const errorMsg = error instanceof Error ? error.message : "Unknown error";
    return Response.json({
      status: "degraded",
      timestamp,
      services: {
        frontend: "ok",
        mcp: "unavailable"
      },
      error: errorMsg,
      version: "1.0.0"
    }, { status: 503 });
  }
}
