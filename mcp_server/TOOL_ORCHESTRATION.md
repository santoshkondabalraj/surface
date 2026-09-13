# Tool Orchestration Guide

Quick reference for intelligent multi-tool strategy when searching for information.

---

## Decision Tree: Which Tool Should I Try First?

```
What kind of data are you looking for?

├─ "Configuration/relationships/business rules" (structured)
│  └─ TRY FIRST: query_kg (fast, <100ms)
│     └─ Empty? TRY NEXT: retrieve_skills_tool (Pinecone semantic search)
│
├─ "Raw metadata/table data/historical records" (operational)
│  └─ TRY FIRST: execute_sql_query (direct database access)
│     └─ Not found? TRY NEXT: retrieve_skills_tool
│
├─ "Documentation/examples/patterns/implementation details"
│  └─ TRY FIRST: retrieve_skills_tool (Pinecone semantic)
│     └─ If unclear: TRY NEXT: get_api_schema (verify schema)
│
└─ "API parameters/types/element definitions" (ONLY after API is known)
   └─ TRY FIRST: get_api_schema (direct schema inspection)
      └─ Schema insufficient? TRY NEXT: retrieve_skills_tool
      └─ Don't know which API? Use query_kg or retrieve_skills_tool first
```

---

## Tool Tiers & Fallback Strategy

### TIER 1 (Fast Structured) — Try First
- **query_kg**: Business rules, entity relationships, configurations
- **get_api_schema**: API definitions (only if API is known)

### TIER 2 (Raw Data) — If Tier 1 Empty
- **execute_sql_query**: Database tables, operational data, metadata

### TIER 3 (Semantic Search) — If Data Not Found
- **retrieve_skills_tool**: Unstructured docs, examples, patterns

### Escalation Rule
```
Empty result from tool?
→ DON'T retry the same tool with syntax variations
→ SWITCH to next tier (see decision tree above)
→ Report to user: "Tried X and Y, neither found this data"
```

---

## Per-Tool Affordance Metadata

### query_kg
**Purpose**: Entity relationships, business rules, configurations in Neo4j graph  
**Cost**: <100ms (FAST)  
**Dependency**: KG (Neo4j)  
**Status**: ACTIVE

**USE WHEN**:
- Entity relationships ("which APIs call reserveItemInventory?")
- Business rule lookups ("what policies affect this?")
- Configuration checks ("is this tool KG-dependent?")

**DON'T USE WHEN**:
- Searching unstructured documentation → use retrieve_skills_tool
- Querying database tables → use execute_sql_query
- Data not explicitly loaded into graph → escalate

**FAILS**: Empty results = data not in KG (try retrieve_skills_tool)

**EXAMPLES**:
- ✓ "Find APIs related to X"
- ✓ "What policies affect inventory?"
- ✗ "What is a user exit?" (too sparse, try retrieve_skills_tool)

---

### retrieve_skills_tool
**Purpose**: Semantic search over Pinecone-indexed documentation  
**Cost**: 500-900ms (slower, but comprehensive)  
**Dependency**: None  
**Status**: ACTIVE

**USE WHEN**:
- Searching unstructured documentation
- Looking for code examples or patterns
- Semantic queries ("how do I do X?")
- Other tools returned empty results
- Finding implementation details

**DON'T USE WHEN**:
- Precise entity lookups → use query_kg
- Database queries → use execute_sql_query
- As first choice for structured data → try query_kg first

**FAILS**: Empty results = documentation doesn't exist

**EXAMPLES**:
- ✓ "What are user exits for reserveItemInventory?"
- ✓ "How do I configure distribution rules?"
- ✓ "Show me examples of KG queries"
- ✗ "Is query_kg KG-dependent?" (use query_kg instead)

---

### execute_sql_query
**Purpose**: Direct database access to tables, metadata, operational data  
**Cost**: 300-700ms (depends on query complexity)  
**Dependency**: None  
**Status**: ACTIVE

**USE WHEN**:
- Querying database tables directly
- Accessing operational/historical data
- When query_kg returns empty (data not in graph)
- Database schema introspection

**DON'T USE WHEN**:
- Entity relationships → use query_kg
- Searching documentation → use retrieve_skills_tool
- API definitions → use get_api_schema

**FAILS**: Empty results = data not in database (try retrieve_skills_tool)

**EXAMPLES**:
- ✓ "What columns exist in yfs_inventory_reservation?"
- ✓ "Show recent reservation records"
- ✗ "What is a user exit?" (not database data, use retrieve_skills_tool)

---

### get_api_schema
**Purpose**: Direct schema inspection of known APIs  
**Cost**: <100ms (fast)  
**Dependency**: None  
**Status**: ACTIVE

**USE WHEN**:
- Inspecting API parameters/types/definitions
- Verifying API input/output structure
- After identifying which API to inspect

**DON'T USE WHEN**:
- API is unknown → use query_kg or retrieve_skills_tool first
- Searching documentation → use retrieve_skills_tool
- Looking for business logic → use query_kg

**FAILS**: Schema not available (try retrieve_skills_tool for docs)

**EXAMPLES**:
- ✓ "What are the input parameters for reserveItemInventory?"
- ✓ "What elements are in the API response?"
- ✗ "What API handles inventory?" (find API first, then inspect)

---

### get_table_relationships
**Purpose**: Foreign key relationships between Sterling tables  
**Cost**: 300-700ms  
**Dependency**: KG (Neo4j) — REQUIRED  
**Status**: ACTIVE

**USE WHEN**:
- Finding table relationships
- Understanding data model connections

**DON'T USE WHEN**:
- KG is unavailable (check /health endpoint)

**FAILS**: Returns error if KG unavailable

**ESCALATE TO**: execute_sql_query if KG down

---

### lookup_exception_rules
**Purpose**: Business exception rules and conditions  
**Cost**: 300-700ms  
**Dependency**: KG (Neo4j) — REQUIRED  
**Status**: ACTIVE

**USE WHEN**:
- Finding exception handling rules
- Business rule lookups

**DON'T USE WHEN**:
- KG is unavailable

**FAILS**: Returns error if KG unavailable

---

### lookup_status_code
**Purpose**: Status code definitions and meanings  
**Cost**: <100ms  
**Dependency**: KG (Neo4j) — REQUIRED  
**Status**: ACTIVE

**USE WHEN**:
- Interpreting status codes
- Understanding order/inventory statuses

**DON'T USE WHEN**:
- KG is unavailable

**FAILS**: Returns error if KG unavailable

---

### refine_api_query_with_schema
**Purpose**: Validate and refine API queries against schema  
**Cost**: 100-300ms  
**Dependency**: None  
**Status**: ACTIVE

**USE WHEN**:
- Building API queries
- Validating query parameters

**DON'T USE WHEN**:
- Schema doesn't exist → use get_api_schema first

---

### skill_enrichment_lookup
**Purpose**: Enriched skill/domain context and patterns  
**Cost**: 500-900ms  
**Dependency**: None  
**Status**: ACTIVE

**USE WHEN**:
- Understanding domain context
- Finding related skills/patterns

**DON'T USE WHEN**:
- Querying structured data → use query_kg

---

## Multi-Tool Examples

### Example 1: "What user exits call reserveItemInventory?"

```
Step 1: query_kg("user exits for reserveItemInventory")
   Result: Empty (KG lacks UE class details)
   
Step 2: retrieve_skills_tool("user exit YCMGetItemDetails")
   Result: Found docs mentioning YCMGetItemDetailsUE
   
Step 3: get_api_schema("reserveItemInventory")
   Result: Schema shows UE injection points
   
REPORT: "Found user exits in documentation: YCMGetItemDetailsUE 
         (called via class override pattern as shown in schema)"
```

### Example 2: "What columns exist in the reservation table?"

```
Step 1: execute_sql_query("SELECT * FROM yfs_inventory_reservation LIMIT 0")
   Result: Returns column list with types
   
REPORT: "Reservation table has these columns: ..."
```

### Example 3: "How do I check ATP for an item?"

```
Step 1: retrieve_skills_tool("ATP availability check examples")
   Result: Found ATP checking patterns
   
Step 2: query_kg("ATP-related APIs")
   Result: Links to getATP and checkAvailability APIs
   
Step 3: get_api_schema("getATP")
   Result: Parameters and response structure
   
REPORT: "Use getATP API with parameters: ... Here's an example..."
```

---

## When to Give Up

If all three tiers return empty:
1. Data genuinely not in system
2. Report to user: "Searched [tools tried] — this data doesn't appear to exist"
3. Suggest alternative questions or recommend docs/training
