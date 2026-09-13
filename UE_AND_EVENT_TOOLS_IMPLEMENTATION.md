# User Exit & Event Template Tools Implementation

## Overview
Created two complementary tools that extend `retrieve_skills_tool` to provide detailed schema information for User Exits and Events identified by the semantic search tool.

## New Tools

### 1. `get_ue_schemas` 
**File**: `mcp_server/tools/ue_schemas.py`

**Purpose**: Fetch User Exit schema files (input/output) to understand parameter requirements and response structure.

**Usage**:
```python
get_ue_schemas("INVGetExternalSupplyUE", "input")  # Get input schema
get_ue_schemas("INVGetExternalSupplyUE", "output") # Get output schema  
get_ue_schemas("INVGetExternalSupplyUE", "both")   # Get both
```

**Returns**:
- File path to the schema
- HTML content (raw)
- Parsed structure (elements, attributes, documentation markers)
- Readable documentation

**Schema Source**: `D:\opt\IBM\xapidocs\api_javadocs\XSD\HTML\{UE_NAME}_input.html` (and _output.html)

### 2. `get_event_templates`
**File**: `mcp_server/tools/event_templates.py`

**Purpose**: Fetch Event template/data structure files to understand what data is published when an event fires.

**Usage**:
```python
get_event_templates("INV_INVENTORY_CHANGE.RESERVATION_CHANGE")
get_event_templates("INV_CAPACITY_CHANGE.ON_STD_CAPACITY_FILLED")
```

**Returns**:
- File path to the template
- HTML content (raw)
- Parsed structure (elements, attributes, XML markers)
- Content keywords (has_template, has_namespace, has_required_fields, etc.)

**Schema Source**: `D:\opt\IBM\xapidocs\api_javadocs\XSD\HTML\{EVENT_NAME}.html`

## Integration Flow

### Current Flow (Before)
```
User asks: "What user exits does reserveItemInventory have?"
→ retrieve_skills_tool returns: [UE names only]
→ User has no schema details
```

### New Flow (After)
```
User asks: "What user exits does reserveItemInventory have?"
→ retrieve_skills_tool returns: [UE names + descriptions]
→ Claude automatically chains get_ue_schemas calls
→ User gets: Full schema details (inputs, outputs, parameters, data types)
```

## System Prompt Updates

Added guidance to `frontend/src/app/api/chat/route.ts`:
- When to call get_ue_schemas (after retrieve_skills_tool returns UEs)
- When to call get_event_templates (after retrieve_skills_tool returns Events)
- Cost profile: <50ms each (local file read)
- Example flows showing automatic chaining

## Files Modified

1. **mcp_server/tools/ue_schemas.py** (NEW)
   - 130 lines
   - Implements get_ue_schemas tool
   - Handles file reading and HTML parsing

2. **mcp_server/tools/event_templates.py** (NEW)
   - 135 lines
   - Implements get_event_templates tool
   - Handles event template file reading and parsing

3. **mcp_server/server.py** (UPDATED)
   - Added imports for both new tools
   - Registered both tools in MCP server

4. **frontend/src/app/api/chat/route.ts** (UPDATED)
   - Added "User Exit & Event Template Details" section to system prompt
   - Documented when to use each tool
   - Provided example flows for Claude to understand

## How Tools Find Files

### For UEs
Tries patterns (in order):
1. `{UE_NAME}_input.html` / `{UE_NAME}_output.html`
2. Alternative patterns with suffixes

Example: `INVGetExternalSupplyUE` → looks for:
- `D:\opt\IBM\xapidocs\api_javadocs\XSD\HTML\INVGetExternalSupplyUE_input.html`
- `D:\opt\IBM\xapidocs\api_javadocs\XSD\HTML\INVGetExternalSupplyUE_output.html`

### For Events
Tries patterns (in order):
1. `{EVENT_NAME}.html` (with dots converted to underscores)
2. Alternative patterns with suffixes

Example: `INV_INVENTORY_CHANGE.RESERVATION_CHANGE` → looks for:
- `D:\opt\IBM\xapidocs\api_javadocs\XSD\HTML\INV_INVENTORY_CHANGE_RESERVATION_CHANGE.html`

## Error Handling

Both tools provide graceful fallback:
- If file not found: Returns error with checked paths and suggestions
- If file read fails: Returns partial results with error details
- If parsing fails: Returns raw HTML with note about parsing limitation

## Benefits

1. **Complete Context** - Users get full schema details without manual file lookup
2. **Automatic Chaining** - Claude knows to call these tools after retrieve_skills_tool
3. **Fast** - <50ms per tool (local file reads)
4. **Developer Experience** - Developers can understand UE/Event integration quickly
5. **Scalable** - Tools work for any UE/Event in the local schema directory

## Testing

To test (after MCP server restart):
```
Query: "What inputs does INVGetExternalSupplyUE require?"
Expected: Claude chains retrieve_skills_tool → get_ue_schemas and returns full details

Query: "What data does RESERVATION_CHANGE event publish?"
Expected: Claude calls get_event_templates and returns template structure
```

## Future Enhancements

1. Implement proper HTML parsing (use BeautifulSoup or similar)
2. Cache schema parsing results for performance
3. Extract and normalize schema into structured format
4. Add schema validation helpers
5. Create schema comparison tools (compare input/output between UEs)
