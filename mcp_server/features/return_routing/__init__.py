"""Return routing feature: picks the store for returns (inbound) and orders (outbound).

Self-contained: it imports nothing from the other Orbiter tools, and server.py
plugs it in with one call to register_return_routing(mcp).
"""

from mcp.server.mcpserver import MCPServer

from .tool import register_return_routing_tool


def register_return_routing(mcp: MCPServer) -> None:
    register_return_routing_tool(mcp)
