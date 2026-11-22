import { NextRequest, NextResponse } from "next/server";
import { mcpFetch } from "@/lib/mcp-auth";

const MCP_SERVER_URL = process.env.MCP_SERVER_URL || "http://localhost:8001";

export async function POST(request: NextRequest) {
  try {
    const { action, session_id, checkpoint_id } = await request.json();

    if (action === "list") {
      const response = await mcpFetch(`${MCP_SERVER_URL}/api/checkpoints/list`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ session_id }),
      });

      if (!response.ok) {
        return NextResponse.json(
          { error: "Failed to list checkpoints" },
          { status: response.status }
        );
      }

      const data = await response.json();
      return NextResponse.json(data);
    }

    if (action === "get_latest") {
      const response = await mcpFetch(`${MCP_SERVER_URL}/api/checkpoints/latest`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ session_id }),
      });

      if (!response.ok) {
        return NextResponse.json(
          { error: "Failed to get checkpoint" },
          { status: response.status }
        );
      }

      const data = await response.json();
      return NextResponse.json(data);
    }

    if (action === "get_by_id") {
      const response = await mcpFetch(`${MCP_SERVER_URL}/api/checkpoints/get`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ session_id, checkpoint_id }),
      });

      if (!response.ok) {
        return NextResponse.json(
          { error: "Failed to get checkpoint" },
          { status: response.status }
        );
      }

      const data = await response.json();
      return NextResponse.json(data);
    }

    return NextResponse.json(
      { error: "Unknown action" },
      { status: 400 }
    );
  } catch (error) {
    console.error("Checkpoint API error:", error);
    return NextResponse.json(
      { error: "Internal server error" },
      { status: 500 }
    );
  }
}
