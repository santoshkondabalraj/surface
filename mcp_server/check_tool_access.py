"""Check tool access for a test user directly against the MCP server (bypassing the chat).

Logs in through the TEST ONLY Keycloak client "orbiter-test-cli", lists the tools the user
can see, then calls each tool given with --call. Results also appear in logs/auth.log
(TOOLS-LISTED, TOOL-ALLOWED / TOOL-DONE, TOOL-DENIED, SCREEN-DENIED, OMS-API-DENIED).

Examples (run from the mcp_server folder):
    python check_tool_access.py test.user
    python check_tool_access.py pm.user --screen inventory_explorer
    python check_tool_access.py support.user --screen stock_availability --call call_oms_api
"""
import argparse
import asyncio
import os
import sys
from pathlib import Path

import httpx
from dotenv import load_dotenv
from mcp import ClientSession
from mcp.client.sse import sse_client

load_dotenv(Path(__file__).resolve().parent.parent / "frontend" / ".env")

# Example arguments for the tools this script can call
SAMPLE_ARGUMENTS = {
    "lookup_status_code": {"status_name": "Shipped"},
    "get_sterling_columns": {"table_name": "YFS_INVENTORY_SUPPLY"},
    "query_kg": {"cypher_query": "RETURN 1 AS ok"},
    "execute_sql_query": {"sql_query": "SELECT 1 FROM DUAL"},
    "get_reprocess_errors": {},
    "call_oms_api": {"api_name": "adjustInventory", "input_xml": "<Items/>"},
}
DEFAULT_CALLS = ["lookup_status_code", "execute_sql_query"]


def get_token(username: str, password: str) -> str:
    issuer = f"{os.environ['KEYCLOAK_URL'].rstrip('/')}/realms/{os.environ['KEYCLOAK_REALM']}"
    response = httpx.post(
        f"{issuer}/protocol/openid-connect/token",
        data={"grant_type": "password", "client_id": "orbiter-test-cli", "username": username, "password": password},
        timeout=15,
    )
    if response.status_code != 200:
        sys.exit(f"Login failed for {username}: {response.status_code} {response.text}")
    return response.json()["access_token"]


async def check(username: str, password: str, screen: str | None, calls: list[str]) -> None:
    headers = {"Authorization": f"Bearer {get_token(username, password)}"}
    if screen:
        headers["X-Orbiter-Screen"] = screen
    server_url = os.getenv("MCP_SERVER_URL", "http://localhost:8001").rstrip("/")

    print(f"\nUser: {username}   Screen: {screen or '(none)'}")
    async with sse_client(f"{server_url}/mcp/sse", headers=headers) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            tools = sorted(tool.name for tool in (await session.list_tools()).tools)
            print(f"Visible tools ({len(tools)}): {', '.join(tools) or '-'}")

            for name in calls:
                result = await session.call_tool(name, SAMPLE_ARGUMENTS.get(name, {}))
                text = " ".join(getattr(part, "text", "") for part in result.content or [])
                status = "DENIED/ERROR" if result.is_error else "OK"
                print(f"  call {name:22} -> {status}: {text[:110]}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("username", help="Keycloak test user, e.g. test.user")
    parser.add_argument("--password", help="defaults to the username (test users only)")
    parser.add_argument("--screen", help="screen id, e.g. inventory_explorer")
    parser.add_argument("--call", action="append", choices=sorted(SAMPLE_ARGUMENTS),
                        help=f"tool to call (repeatable); default: {' '.join(DEFAULT_CALLS)}")
    args = parser.parse_args()
    asyncio.run(check(args.username, args.password or args.username, args.screen, args.call or DEFAULT_CALLS))


if __name__ == "__main__":
    main()
