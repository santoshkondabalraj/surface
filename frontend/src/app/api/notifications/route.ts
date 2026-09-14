import { NextRequest, NextResponse } from "next/server";

const MCP_SERVER_URL = process.env.MCP_SERVER_URL || "http://localhost:8001";

export async function GET(request: NextRequest) {
  try {
    const searchParams = request.nextUrl.searchParams;
    const user_id = searchParams.get("user_id");
    const unread_only = searchParams.get("unread_only") === "true";

    const response = await fetch(`${MCP_SERVER_URL}/api/notifications/list`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ user_id, unread_only }),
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
      const response = await fetch(`${MCP_SERVER_URL}/api/notifications/mark_read`, {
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
      const response = await fetch(`${MCP_SERVER_URL}/api/notifications/dismiss`, {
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
      const response = await fetch(`${MCP_SERVER_URL}/api/notifications/unread_count`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ user_id: request.headers.get("user-id") }),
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
