# SPS Commerce Mock Endpoint Setup

## Overview

The mock SPS Commerce endpoint simulates the SPS Commerce API for testing the `INVGetSupplyCorrectionsUE` implementation. It's integrated directly into the MCP server.

## Endpoints

All endpoints are at: `http://localhost:8001/sps-commerce/`

### 1. Get Shipped Purchase Orders
**POST** `/purchase-orders/shipped`

**Query Parameters:**
- `organization_code` (required) - e.g., "Aurora" or "Global"
- `sku` (required) - Stock Keeping Unit / Item ID
- `status` (optional, default: "SHIPPED") - Filter by status
- `product_class` (optional) - Product classification filter
- `uom` (optional) - Unit of measure

**Example Request:**
```bash
curl -X POST "http://localhost:8001/sps-commerce/purchase-orders/shipped?organization_code=Aurora&sku=SKU-001&status=SHIPPED"
```

**Example Response:**
```json
{
  "success": true,
  "organization_code": "Aurora",
  "sku": "SKU-001",
  "status": "SHIPPED",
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
          "shipFromNode": "VENDOR-NY"
        }
      ]
    },
    {
      "poNumber": "PO-2026-002",
      "lines": [
        {
          "sku": "SKU-001",
          "quantity": "50",
          "eta": "2026-09-28",
          "poNumber": "PO-2026-002",
          "poLineNumber": "2",
          "shipFromNode": "VENDOR-CA"
        }
      ]
    }
  ],
  "totalQuantity": 150,
  "recordCount": 2,
  "timestamp": "2026-09-20T10:30:45.123456"
}
```

### 2. Health Check
**GET** `/health`

Verifies the mock service is running.

**Example Response:**
```json
{
  "status": "healthy",
  "service": "SPS Commerce Mock",
  "timestamp": "2026-09-20T10:30:45.123456"
}
```

### 3. Get Test Data
**GET** `/test-data`

Returns available test SKUs and their mock data.

**Example Response:**
```json
{
  "availableSkus": {
    "SKU-001": {
      "count": 2,
      "totalQuantity": 150,
      "pos": ["PO-2026-001", "PO-2026-002"]
    },
    "SKU-002": {
      "count": 1,
      "totalQuantity": 200,
      "pos": ["PO-2026-003"]
    },
    "INV-ITEM-001": {
      "count": 3,
      "totalQuantity": 475,
      "pos": ["PO-2026-004", "PO-2026-005", "PO-2026-006"]
    }
  },
  "supportedOrganizations": ["Aurora", "Global"],
  "baseUrl": "http://localhost:8001/sps-commerce"
}
```

## Test Data

The mock endpoint has pre-configured data for these SKUs:

| SKU | Qty | POs | ETAs |
|-----|-----|-----|------|
| SKU-001 | 150 | 2 | 2026-09-25, 2026-09-28 |
| SKU-002 | 200 | 1 | 2026-09-26 |
| INV-ITEM-001 | 475 | 3 | 2026-09-27, 2026-09-30, 2026-10-02 |

To test with these SKUs, use them in requests to `/purchase-orders/shipped`.

## Integration with UE Code

The `INVGetSupplyCorrectionsUEImpl.java` is configured to call this endpoint:

```java
String endpoint = SPS_COMMERCE_BASE_URL + "/purchase-orders/shipped";
// Where SPS_COMMERCE_BASE_URL = "https://api.spscommerce.com/v1"
```

### For Local Testing

1. Update the UE code to use localhost:
   ```java
   private static final String SPS_COMMERCE_BASE_URL = "http://localhost:8001/sps-commerce";
   ```

2. Ensure MCP server is running:
   ```bash
   cd D:\Tastemaker\mcp_server
   python server.py
   ```

3. The UE will then call:
   ```
   POST http://localhost:8001/sps-commerce/purchase-orders/shipped?organization_code=Aurora&sku=SKU-001
   ```

## Error Responses

### Unsupported Organization
```json
{
  "success": false,
  "error": "Organization code 'XYZ' not found",
  "supportedOrganizations": ["Aurora", "Global"]
}
```

### No POs Found
```json
{
  "success": true,
  "organization_code": "Aurora",
  "sku": "UNKNOWN-SKU",
  "message": "No shipped purchase orders found for SKU UNKNOWN-SKU",
  "purchaseOrders": [],
  "totalQuantity": 0,
  "recordCount": 0
}
```

### Invalid Status
```json
{
  "success": false,
  "error": "Invalid status: INVALID",
  "supportedStatuses": ["SHIPPED", "PENDING", "DELIVERED", "CANCELLED"]
}
```

## Future Enhancements

- [ ] Persist test data to database instead of hardcoding
- [ ] Support adding custom test SKUs via API
- [ ] Simulate API errors/timeouts for resilience testing
- [ ] Add rate limiting and request logging
- [ ] Support pagination for large result sets
- [ ] Add authentication header validation
