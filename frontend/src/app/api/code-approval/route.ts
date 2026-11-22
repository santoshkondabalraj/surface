import { NextRequest, NextResponse } from "next/server";
import { NotAuthenticatedError } from "@/lib/auth/session";
import { mcpFetch } from "@/lib/mcp-auth";

const AGENT_SERVICE_URL = process.env.AGENT_SERVICE_URL ?? "http://localhost:8002";

// Approving code writes files on the backend (agent service), which only administrators (tool:*) may do
export async function POST(request: NextRequest) {
  try {
    const { approval_request_id, files, code, class_name } = await request.json();

    if (!approval_request_id) {
      return NextResponse.json({ error: "Missing approval_request_id" }, { status: 400 });
    }

    // Handle both single file (legacy) and multiple files
    const filesToWrite = files || (code && class_name ? [{ code, class_name }] : []);
    if (!filesToWrite || filesToWrite.length === 0) {
      return NextResponse.json({ error: "Missing files or code/class_name" }, { status: 400 });
    }

    const upstream = await mcpFetch(`${AGENT_SERVICE_URL}/agent/code/approve`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ approval_request_id, files: filesToWrite }),
    });
    const data = await upstream.json();
    if (!upstream.ok) {
      return NextResponse.json({ error: data.detail ?? "Approval failed" }, { status: upstream.status });
    }
    return NextResponse.json(data);
  } catch (error) {
    if (error instanceof NotAuthenticatedError) {
      return NextResponse.json({ error: error.message }, { status: 401 });
    }
    console.error("[Approval API] Error:", error);
    return NextResponse.json({ error: `Approval failed: ${(error as Error).message}` }, { status: 500 });
  }
}
