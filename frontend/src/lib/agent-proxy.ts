// Forwards a request to the agent service (which runs the LLM) with the user's token,
// and passes its response (usually a server-sent event stream) straight back to the browser.
import { NextResponse } from "next/server";
import { NotAuthenticatedError } from "./auth/session";
import { mcpFetch } from "./mcp-auth";

const AGENT_SERVICE_URL = process.env.AGENT_SERVICE_URL ?? "http://localhost:8002";

export async function forwardToAgent(request: Request, path: string): Promise<Response> {
  try {
    const upstream = await mcpFetch(`${AGENT_SERVICE_URL}${path}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: await request.text(),
      signal: request.signal,
    });
    return new Response(upstream.body, {
      status: upstream.status,
      headers: {
        "Content-Type": upstream.headers.get("Content-Type") ?? "application/json",
        "Cache-Control": "no-cache",
      },
    });
  } catch (error) {
    if (error instanceof NotAuthenticatedError) {
      return NextResponse.json({ error: error.message }, { status: 401 });
    }
    console.error(`[Agent proxy] ${path}:`, error);
    return NextResponse.json({ error: "Agent service unavailable" }, { status: 502 });
  }
}
