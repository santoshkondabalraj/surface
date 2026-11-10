"""MCP tool: route_return_or_order."""

import logging
from typing import Any, Literal

from mcp.server.mcpserver import MCPServer

from .data_files import DataFileError
from .orchestrator import RoutingError, route

logger = logging.getLogger(__name__)


def register_return_routing_tool(mcp: MCPServer) -> None:
    """Register the return routing tool."""

    @mcp.tool()
    def route_return_or_order(
        type: Literal["return", "order", "exchange"],
        order_id: str | None = None,
        item: str | None = None,
        return_size: str | None = None,
        order_size: str | None = None,
        customer: str | None = None,
        customer_zip: str | None = None,
        condition: Literal["good", "damaged"] = "good",
    ) -> dict[str, Any]:
        """Recommend which store should receive a returned item and/or ship an order.

        Use for "where should this return go?", "which store should ship this?", or an
        exchange (return one size, ship another). Recommendation only; it does not create
        anything in Sterling.

        Args:
            type: "return", "order" (which store ships), or "exchange" (both).
            order_id: Order number; gives the item, returned size and customer.
            item: Item name as the user says it ("Red Jeans", "hoodie") or a SKU.
            return_size: Size returned (defaults to the order's size).
            order_size: Size to ship (needed for "order" and "exchange").
            customer: Customer name or ID, when there is no order_id.
            customer_zip: Shipping ZIP, only if no order or customer is known.
            condition: "damaged" if the user says damaged, broken, defective or faulty.

        Returns:
            item_name, customer, and return_to and/or ship_from (a store or "WAREHOUSE").
            "stores" lists every store with its numbers; skipped stores have "failed" reasons.
            stock_lasts / stock_left_after_ship are ready-to-use text: quote them as given.
            If "success" is false, "error" says what to ask the user.
        """
        try:
            return {"success": True, **route(type, order_id, item, return_size, order_size, customer, customer_zip, condition)}
        except (RoutingError, DataFileError) as e:
            return {"success": False, "error": str(e)}
        except Exception as e:
            logger.exception("[Return Routing] Failed")
            return {"success": False, "error": f"Routing failed: {e}"}
