import { NextRequest, NextResponse } from "next/server";
import { mcpFetch } from "@/lib/mcp-auth";

const MCP_SERVER_URL = process.env.MCP_SERVER_URL || "http://localhost:8001";

export async function GET(request: NextRequest) {
  try {
    // The MCP server takes the user from the token, so no user id is sent from here
    const unread_only = request.nextUrl.searchParams.get("unread_only") === "true";

    const response = await mcpFetch(`${MCP_SERVER_URL}/api/notifications/list`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ unread_only }),
    });

    if (!response.ok) {
      return NextResponse.json(
        { error: "Failed to fetch notifications" },
        { status: response.status }
      );
    }

    const data = await response.json();
    return NextResponse.json(data);
  } catch (error) {
    console.error("Notifications API error:", error);
    return NextResponse.json(
      { error: "Internal server error" },
      { status: 500 }
    );
  }
}

export async function POST(request: NextRequest) {
  try {
    const { action, notification_id } = await request.json();

    if (action === "mark_read") {
      const response = await mcpFetch(`${MCP_SERVER_URL}/api/notifications/mark_read`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ notification_id }),
      });

      if (!response.ok) {
        return NextResponse.json(
          { error: "Failed to mark notification as read" },
          { status: response.status }
        );
      }

      const data = await response.json();
      return NextResponse.json(data);
    }

    if (action === "dismiss") {
      const response = await mcpFetch(`${MCP_SERVER_URL}/api/notifications/dismiss`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ notification_id }),
      });

      if (!response.ok) {
        return NextResponse.json(
          { error: "Failed to dismiss notification" },
          { status: response.status }
        );
      }

      const data = await response.json();
      return NextResponse.json(data);
    }

    if (action === "get_unread_count") {
      const response = await mcpFetch(`${MCP_SERVER_URL}/api/notifications/unread_count`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({}),
      });

      if (!response.ok) {
        return NextResponse.json(
          { error: "Failed to get unread count" },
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
    console.error("Notifications API error:", error);
    return NextResponse.json(
      { error: "Internal server error" },
      { status: 500 }
    );
  }
}
