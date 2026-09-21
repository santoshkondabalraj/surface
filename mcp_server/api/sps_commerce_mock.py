"""Mock SPS Commerce API endpoint for testing INVGetSupplyCorrectionsUE integration."""
from fastapi import APIRouter, Query
from typing import List, Optional
from datetime import datetime, timedelta
import json

router = APIRouter(prefix="/sps-commerce")

# ============================================================================
# Data Models
# ============================================================================

class PoLine:
    def __init__(self, sku: str, quantity: str, eta: str, po_number: str,
                 po_line_number: str, ship_from_node: str):
        self.sku = sku
        self.quantity = quantity
        self.eta = eta
        self.po_number = po_number
        self.po_line_number = po_line_number
        self.ship_from_node = ship_from_node

    def to_dict(self):
        return {
            "sku": self.sku,
            "quantity": self.quantity,
            "eta": self.eta,
            "poNumber": self.po_number,
            "poLineNumber": self.po_line_number,
            "shipFromNode": self.ship_from_node
        }


# ============================================================================
# Mock Data - Shipped POs for various SKUs
# ============================================================================

MOCK_SHIPPED_POS = {
    "SKU-001": [
        PoLine("SKU-001", "100", "2026-09-25", "PO-2026-001", "1", "VENDOR-NY"),
        PoLine("SKU-001", "50", "2026-09-28", "PO-2026-002", "2", "VENDOR-CA"),
    ],
    "SKU-002": [
        PoLine("SKU-002", "200", "2026-09-26", "PO-2026-003", "1", "VENDOR-TX"),
    ],
    "INV-ITEM-001": [
        PoLine("INV-ITEM-001", "150", "2026-09-27", "PO-2026-004", "1", "VENDOR-FL"),
        PoLine("INV-ITEM-001", "75", "2026-09-30", "PO-2026-005", "1", "VENDOR-WA"),
        PoLine("INV-ITEM-001", "250", "2026-10-02", "PO-2026-006", "2", "VENDOR-IL"),
    ],
    "GCL017_171602": [
        PoLine("GCL017_171602", "500", "2026-09-22", "PO-2026-7001", "1", "Aurora_WH1"),
        PoLine("GCL017_171602", "300", "2026-09-25", "PO-2026-7002", "1", "Aurora_WH2"),
        PoLine("GCL017_171602", "200", "2026-09-28", "PO-2026-7003", "2", "Aurora_WH3"),
    ],
    "Aurora_WH1": [
        PoLine("Aurora_WH1", "1000", "2026-09-21", "PO-2026-8001", "1", "Aurora_WH1"),
        PoLine("Aurora_WH1", "750", "2026-09-23", "PO-2026-8002", "1", "Aurora_WH1"),
        PoLine("Aurora_WH1", "500", "2026-09-26", "PO-2026-8003", "2", "Aurora_WH1"),
        PoLine("Aurora_WH1", "600", "2026-09-29", "PO-2026-8004", "1", "Aurora_WH1"),
    ],
    "Aurora_WH2": [
        PoLine("Aurora_WH2", "800", "2026-09-20", "PO-2026-8005", "1", "Aurora_WH2"),
        PoLine("Aurora_WH2", "950", "2026-09-24", "PO-2026-8006", "1", "Aurora_WH2"),
        PoLine("Aurora_WH2", "650", "2026-09-27", "PO-2026-8007", "2", "Aurora_WH2"),
        PoLine("Aurora_WH2", "720", "2026-09-30", "PO-2026-8008", "1", "Aurora_WH2"),
    ],
    "Aurora_WH3": [
        PoLine("Aurora_WH3", "1200", "2026-09-22", "PO-2026-8009", "1", "Aurora_WH3"),
        PoLine("Aurora_WH3", "880", "2026-09-25", "PO-2026-8010", "1", "Aurora_WH3"),
        PoLine("Aurora_WH3", "550", "2026-09-28", "PO-2026-8011", "2", "Aurora_WH3"),
        PoLine("Aurora_WH3", "700", "2026-10-01", "PO-2026-8012", "1", "Aurora_WH3"),
    ],
    "Aurora_WH4": [
        PoLine("Aurora_WH4", "900", "2026-09-21", "PO-2026-8013", "1", "Aurora_WH4"),
        PoLine("Aurora_WH4", "820", "2026-09-24", "PO-2026-8014", "1", "Aurora_WH4"),
        PoLine("Aurora_WH4", "670", "2026-09-27", "PO-2026-8015", "2", "Aurora_WH4"),
        PoLine("Aurora_WH4", "580", "2026-09-30", "PO-2026-8016", "1", "Aurora_WH4"),
    ],
}


# ============================================================================
# Routes
# ============================================================================

@router.post("/purchase-orders/shipped")
async def get_shipped_purchase_orders(
    organization_code: str = Query(..., description="Organization code (e.g., Aurora)"),
    sku: str = Query(..., description="Stock Keeping Unit (item ID)"),
    status: str = Query("SHIPPED", description="PO status filter (default: SHIPPED)"),
    product_class: Optional[str] = Query(None, description="Product class filter"),
    uom: Optional[str] = Query(None, description="Unit of measure filter"),
) -> dict:
    """
    Mock SPS Commerce endpoint - returns shipped Purchase Orders for given SKU.

    **Usage from UE:**
    ```java
    String endpoint = "http://localhost:8000/sps-commerce/purchase-orders/shipped";
    // Add params: organization_code, sku, status, etc.
    ```

    **Response format:**
    ```json
    {
      "success": true,
      "organization_code": "Aurora",
      "sku": "SKU-001",
      "purchaseOrders": [
        {
          "poNumber": "PO-2026-001",
          "lines": [
            {
              "sku": "SKU-001",
              "quantity": "100",
              "eta": "2026-09-25",
              "poNumber": "PO-2026-001",
              "poLineNumber": "1",
              "shipFromNode": "AURORA-NY"
            }
          ]
        }
      ],
      "totalQuantity": 150,
      "recordCount": 2
    }
    ```
    """
    try:
        # Validate organization code
        if organization_code.upper() not in ["AURORA", "GLOBAL"]:
            return {
                "success": False,
                "error": f"Organization code '{organization_code}' not found",
                "supportedOrganizations": ["Aurora", "Global"]
            }

        # Validate status
        if status.upper() not in ["SHIPPED", "PENDING", "DELIVERED", "CANCELLED"]:
            return {
                "success": False,
                "error": f"Invalid status: {status}",
                "supportedStatuses": ["SHIPPED", "PENDING", "DELIVERED", "CANCELLED"]
            }

        # Look up POs for this SKU
        po_lines = MOCK_SHIPPED_POS.get(sku, [])

        if not po_lines:
            return {
                "success": True,
                "organization_code": organization_code,
                "sku": sku,
                "message": f"No {status.lower()} purchase orders found for SKU {sku}",
                "purchaseOrders": [],
                "totalQuantity": 0,
                "recordCount": 0
            }

        # Group by PO number to create purchase orders
        pos_dict = {}
        total_quantity = 0

        for line in po_lines:
            if line.po_number not in pos_dict:
                pos_dict[line.po_number] = {
                    "poNumber": line.po_number,
                    "lines": []
                }
            pos_dict[line.po_number]["lines"].append(line.to_dict())
            total_quantity += int(line.quantity)

        purchase_orders = list(pos_dict.values())

        return {
            "success": True,
            "organization_code": organization_code,
            "sku": sku,
            "status": status,
            "purchaseOrders": purchase_orders,
            "totalQuantity": total_quantity,
            "recordCount": len(po_lines),
            "timestamp": datetime.now().isoformat()
        }

    except Exception as e:
        return {
            "success": False,
            "error": str(e),
            "errorType": type(e).__name__
        }


@router.get("/health")
async def health_check() -> dict:
    """Health check endpoint for mock SPS Commerce service."""
    return {
        "status": "healthy",
        "service": "SPS Commerce Mock",
        "timestamp": datetime.now().isoformat()
    }


@router.get("/test-data")
async def get_test_data() -> dict:
    """Get available test SKUs and their mock data."""
    test_skus = {}
    for sku, po_lines in MOCK_SHIPPED_POS.items():
        total_qty = sum(int(line.quantity) for line in po_lines)
        test_skus[sku] = {
            "count": len(po_lines),
            "totalQuantity": total_qty,
            "pos": [line.po_number for line in po_lines]
        }

    return {
        "availableSkus": test_skus,
        "supportedOrganizations": ["Aurora", "Global"],
        "baseUrl": "http://localhost:8000/sps-commerce"
    }
