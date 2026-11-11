"""Orbiter MCP Server — exposes tools, resources, and prompts via Streamable HTTP."""
import os
import uvicorn
from pathlib import Path
from dotenv import load_dotenv

# Load .env BEFORE importing tools that use environment variables
env_path = Path(__file__).parent.parent / 'frontend' / '.env'
load_dotenv(dotenv_path=env_path)

# Also load from root .env if it exists
root_env = Path(__file__).parent.parent / '.env'
load_dotenv(dotenv_path=root_env)

import sys
import io
from mcp.server.mcpserver import MCPServer
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

# Flush stdout to ensure KG message prints immediately
sys.stdout.flush()

# ============================================================================
# KNOWLEDGE GRAPH INITIALIZATION (Optional)
# KG provides semantic data for 4 tools; graceful fallback if unavailable
# See KG_DEPENDENCY_MAP.md for which tools depend on KG
# ============================================================================

import datetime
KG_AVAILABLE = False
KG_STATUS = {}

try:
    from kg_layer import initialize_kg
    kg_success, kg_message = initialize_kg(force_reset=False)
    if kg_success:
        print(f"[KG] OK {kg_message}", flush=True)
        KG_AVAILABLE = True
        KG_STATUS = {"available": True, "message": kg_message, "timestamp": datetime.datetime.now().isoformat()}
    else:
        print(f"[KG] DEGRADED {kg_message}", flush=True)
        print(f"[KG]   Tools that depend on KG will fail gracefully", flush=True)
        print(f"[KG]   Core functionality (SQL, skills) unaffected", flush=True)
        KG_AVAILABLE = False
        KG_STATUS = {"available": False, "message": kg_message, "timestamp": datetime.datetime.now().isoformat()}
except ImportError as e:
    print(f"[KG] UNAVAILABLE Knowledge Graph module not available: {str(e)}", flush=True)
    print(f"[KG]   Tools that depend on KG will fail gracefully", flush=True)
    KG_AVAILABLE = False
    KG_STATUS = {"available": False, "message": f"Import error: {str(e)}", "timestamp": datetime.datetime.now().isoformat()}
except Exception as e:
    print(f"[KG] UNAVAILABLE Knowledge Graph initialization failed: {str(e)}", flush=True)
    print(f"[KG]   Tools that depend on KG will fail gracefully", flush=True)
    KG_AVAILABLE = False
    KG_STATUS = {"available": False, "message": f"Initialization error: {str(e)}", "timestamp": datetime.datetime.now().isoformat()}

sys.stdout.flush()

# ============================================================================
# CORE Q&A TOOLS (10 active tools registered below)
# See mcp_server/TOOL_REGISTRY.md for full registry
# Deprecated tools have been moved to tools/deprecated/ (see tools/deprecated/README.md)
# ============================================================================

from tools.skill_retrieval import register_skill_retrieval_tool
from tools.kg_query import register_kg_query_tool
from tools.kg_relationships import register_kg_relationships_tool
from tools.sterling_columns import register_sterling_columns_tool
from tools.sterling import register_sterling_tools
from tools.exceptions import register_exception_tools
from tools.status_code_lookup import register_status_code_lookup_tool
from tools.execute_sql_query import register_execute_sql_query_tool
from tools.api_schema_tools import register_api_schema_tools
from tools.ue_schemas import register_ue_schemas_tool
from tools.event_templates import register_event_templates_tool
from tools.sterling_framework_guide import register_sterling_framework_guide

# Feature modules (self-contained; see features/)
from features.return_routing import register_return_routing

# Prompts
from prompts.sterling_sf_prompts import register_sterling_sf_prompts
from prompts.oms_prompts import register_oms_prompts
from prompts.general_query_prompt import register_general_query_prompts

# Resources
from resources.schemas import register_schema_resources

from security import load_auth_config, add_keycloak_auth, ToolAccessMiddleware, sync_tool_roles

auth_config = load_auth_config()

# ToolAccessMiddleware hides/blocks tools the caller's Keycloak roles don't grant
mcp = MCPServer("Orbiter", middleware=[ToolAccessMiddleware(auth_config)])

# ============================================================================
# TOOL REGISTRATION (10 active tools - see TOOL_REGISTRY.md)
# ============================================================================

register_skill_retrieval_tool(mcp)
register_kg_query_tool(mcp)
register_kg_relationships_tool(mcp)
register_sterling_columns_tool(mcp)
register_sterling_tools(mcp)
register_exception_tools(mcp)
register_status_code_lookup_tool(mcp)
register_execute_sql_query_tool(mcp)
register_api_schema_tools(mcp)
register_ue_schemas_tool(mcp)
register_event_templates_tool(mcp)
register_sterling_framework_guide(mcp)

# Return routing feature; set FEATURE_RETURN_ROUTING=false to switch it off
if os.getenv("FEATURE_RETURN_ROUTING", "true").lower() == "true":
    register_return_routing(mcp)

# Register prompts
register_sterling_sf_prompts(mcp)
register_oms_prompts(mcp)
register_general_query_prompts(mcp)

# Register resources
register_schema_resources(mcp)

# Make sure every registered tool has a "tool:<name>" role in Keycloak
sync_tool_roles(auth_config, {tool.name: tool.description for tool in mcp._tool_manager.list_tools()})

# ============================================================================
# DATABASE INITIALIZATION
# ============================================================================

try:
    from db import Base, engine
    print("\n[DB] Initializing database schema...")
    Base.metadata.create_all(bind=engine)
    print("[DB] Schema created successfully")
except Exception as e:
    print(f"[DB] Warning: Could not initialize database: {e}")

# ============================================================================
# ASGI APP WITH HTTP ROUTES
# ============================================================================

# Build the MCP Streamable HTTP ASGI app.
# The MCP SDK rejects any Host header it doesn't list (HTTP 421), so the public
# hostname behind the NGINX ingress must be allowed here, alongside localhost
# for port-forward and local testing.
from contextlib import asynccontextmanager
from starlette.routing import Route
from mcp.server.transport_security import TransportSecuritySettings

PUBLIC_HOST = "orbiter-mcp.duckdns.org"
mcp_app = mcp.streamable_http_app(
    streamable_http_path="/mcp-http",
    transport_security=TransportSecuritySettings(
        enable_dns_rebinding_protection=True,
        # Include BOTH bare host and host:* forms — some clients (e.g. the relay)
        # send a Host header with no port (e.g. "localhost"), which "localhost:*"
        # alone does not match and would 421.
        allowed_hosts=[
            PUBLIC_HOST, f"{PUBLIC_HOST}:*",
            # Internal AKS name: the agent service calls the MCP server through it
            "orbiter-mcp-service", "orbiter-mcp-service:*",
            "localhost", "localhost:*",
            "127.0.0.1", "127.0.0.1:*",
            "[::1]", "[::1]:*",
        ],
        allowed_origins=[
            f"https://{PUBLIC_HOST}",
            "http://localhost", "http://localhost:*",
            "http://127.0.0.1", "http://127.0.0.1:*",
            "http://[::1]", "http://[::1]:*",
        ],
    ),
)
# Path-agnostic ASGI handler (keys on HTTP method + mcp-session-id header, not URL path).
_mcp_handler = mcp_app.router.routes[0].app

# The StreamableHTTP session manager must run for the whole app lifetime, or
# requests fail with "session manager not initialized". Wire it via lifespan so
# it works both under `uvicorn mcp_server.server:app` (Docker/AKS) and `python server.py`.
@asynccontextmanager
async def lifespan(app: FastAPI):
    async with mcp.session_manager.run():
        yield

# Create FastAPI wrapper to include HTTP API routes
from api.routes import router

app = FastAPI(title="Orbiter MCP Server", lifespan=lifespan)

# Add CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Keycloak bearer-token check on everything except /health (added last so it runs first)
add_keycloak_auth(app, auth_config)

# Add HTTP API routes first
app.include_router(router)

# Liveness probe for docker-compose / Kubernetes
@app.get("/health")
def health():
    return {"status": "healthy"}

# Register the MCP Streamable HTTP handler at every path variant so NO client
# hits a redirect, whether or not it uses a trailing slash:
#   /mcp-http  /mcp-http/   -> public endpoint (matches the Azure URL)
#   /mcp       /mcp/        -> back-compat for clients pointed at the old path
for _mcp_path in ("/mcp-http", "/mcp-http/", "/mcp", "/mcp/"):
    app.router.routes.append(Route(_mcp_path, endpoint=_mcp_handler))

# Debug: list all registered tools
print("\n[MCP] All registered tools:")
if hasattr(mcp._tool_manager, '_tools'):
    for tool_name in mcp._tool_manager._tools.keys():
        print(f"  - {tool_name}")
else:
    print("  (No _tools found)")

if __name__ == "__main__":
    host = os.getenv("MCP_HOST", "0.0.0.0")
    port = int(os.getenv("MCP_PORT", "8001"))
    print(f"\nStarting Orbiter MCP server on http://{host}:{port}")
    print("  MCP Streamable HTTP endpoint: POST /mcp-http/  (also /mcp, /mcp/, /mcp-http)")
    print("  HTTP API routes:")
    print("    Checkpoints: POST /api/checkpoints/list, /api/checkpoints/latest, /api/checkpoints/get")
    print("    Notifications: POST /api/notifications/list, /api/notifications/mark_read, /api/notifications/dismiss, /api/notifications/unread_count")
    uvicorn.run(app, host=host, port=port, log_level="info")
