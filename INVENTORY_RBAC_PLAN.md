# Inventory Roles, Screens & Backend Plan

Tracks the plan for role-based access (Keycloak) and the backend restructuring.
Scope for now: **inventory only**. Order and fulfilment screens are not touched.

Status legend: ✅ done · 🧪 built, waiting for your test · 🔜 next · ⬜ not started · ⏸ parked

> **Update (2026-10-27): screens removed.** Access is now role-only everywhere: a realm role contains
> `tool:` permissions, and the MCP server gives every client (website, apps, Foundry) exactly those tools.
> The website shows a page when the role has one of the page's tools; approving code needs `tool:*`.
> `screen:` / `action:` roles and the `X-Orbiter-Screen` header no longer exist. The screen sections
> below are kept as history. Current setup: `keycloak/README.md`.

---

## 1. What is already done

| Item | Status | Where |
|---|---|---|
| Keycloak login in the frontend (login, logout, session cookie, token refresh) | ✅ | `frontend/src/proxy.ts`, `frontend/src/app/api/auth/*`, `frontend/src/lib/auth/*` |
| MCP server checks the token on every request (401 if missing/invalid) | ✅ | `mcp_server/security/keycloak_auth.py` |
| MCP server shows/allows only the tools in the user's token | ✅ | `mcp_server/security/tool_access.py` |
| New tools get a `tool:<name>` permission in Keycloak at server startup | ✅ | `mcp_server/security/tool_role_sync.py` |
| Audit log: connect, tools listed, allowed, denied, rejected | ✅ | `mcp_server/security/audit_log.py` → `mcp_server/logs/auth.log` |
| Realm with 4 roles + 4 test users | ✅ | `keycloak/realm-orbiter.json`, guide in `keycloak/README.md` |
| Keycloak used locally on port 9494 (container `keycloak-poc`, dev mode) | ✅ | `KEYCLOAK_URL` in `frontend/.env` |
| Screens, agent service, protected code approval, notifications fix (Phases 1–6) | 🧪 | see section 4 |

Current roles (tool-based):

| Role | Tools |
|---|---|
| `product_manager` | 10 knowledge tools (docs, schemas, knowledge graph) |
| `support_analyst` | product_manager + `execute_sql_query`, `get_reprocess_errors` |
| `developer` | support_analyst + `call_oms_api` |
| `orbiter_admin` | all tools (`tool:*`) |

---

## 2. Inventory screens

| ID | Screen name (UI) | Purpose | Status today |
|---|---|---|---|
| S1 | **Inventory Explorer** | Ask about inventory APIs, tables, user exits, events, how-to (documentation only) | New |
| S2 | **Stock Availability** (was *Availability Check*) | Real stock, supply and ATP for an item / node | Exists (chat) |
| S3 | **Inventory Errors** | Why an inventory update / reservation failed (reprocess errors) | New |
| S4 | **Code Builder** (was *Code Generation*) | Generate user exit / extension code and approve it | Exists |
| S5 | **Inventory Alerts** | Low stock / alerts dashboard | ⏸ Mock data, discuss later |

Sidebar section *Inventory Diagnosis* → renamed **Inventory**.
*Query Generator* stays unchanged (general chat that also covers orders).

### Tools per screen

| Tool | S1 Explorer | S2 Stock Availability | S3 Inventory Errors | S4 Code Builder |
|---|---|---|---|---|
| `retrieve_skills_tool` | ✅ | ✅ | ✅ | ✅ |
| `query_kg` | ✅ | ✅ | ✅ | ✅ |
| `sterling_framework_guide` | ✅ | | ✅ | ✅ |
| `get_ue_schemas` | ✅ | | | ✅ |
| `get_event_templates` | ✅ | | | ✅ |
| `get_api_schema` | ✅ | ✅ | | ✅ |
| `get_table_relationships` | ✅ | ✅ | ✅ | |
| `get_sterling_columns` | ✅ | ✅ | ✅ | |
| `lookup_status_code` | ✅ | ✅ | ✅ | |
| `refine_api_query_with_schema` | | ✅ | | |
| `call_oms_api` (live) | | ✅ read-only inventory APIs only | | |
| `execute_sql_query` (live) | | ✅ | ✅ | |
| `get_reprocess_errors` (live) | | | ✅ | |
| Approve code (writes files) | | | | ✅ `action:approve_code` |

### Roles → screens (target)

| Role | S1 Explorer | S2 Stock Availability | S3 Inventory Errors | S4 Code Builder | Approve code |
|---|---|---|---|---|---|
| `product_manager` | ✅ | | | | |
| `support_analyst` | ✅ | ✅ | ✅ | | |
| `developer` | ✅ | ✅ | ✅ | ✅ | ✅ |
| `orbiter_admin` | all | all | all | all | all |

### Keycloak model (target)

```
Role (job)       →  Screen permission              →  Tool permissions
support_analyst  →  screen:stock_availability      →  tool:call_oms_api, tool:execute_sql_query, ...
                 →  screen:inventory_errors        →  tool:get_reprocess_errors, ...
developer        →  screen:code_builder, action:approve_code
```

Permission names: `screen:inventory_explorer`, `screen:stock_availability`,
`screen:inventory_errors`, `screen:code_builder`, `action:approve_code`.

---

## 3. Target architecture

```
UI (Next.js)            → screens only (no LLM calls)
   │  user's token
   ▼
Agent service (Python)  → LLM calls, one prompt per screen, tool loop   (NEW, own port)
   │  user's token + screen
   ▼
MCP server              → tools only + auth / roles
```

- The LLM is **not** placed inside the MCP server: other MCP clients bring their own LLM and
  should only get tools.
- The agent service can live in the same repo and Python environment, but runs as a separate app.

---

## 4. Build order

| Phase | Work | Where | Status |
|---|---|---|---|
| 1 | **Keycloak screen permissions**: `screen:*` roles (each contains its tools), `action:approve_code`; job roles hold screens; test role `test_limited` + `test.user`; test-only client `orbiter-test-cli` for the check script | `keycloak/realm-orbiter.json` | 🧪 re-import on 9494 needed |
| 2 | **MCP server: tools per screen + safety**: `x-orbiter-screen` header → tools = screen tools (read from Keycloak, cached 5 min) ∩ user tools; user without the screen gets none; `call_oms_api` only runs allow-listed read-only APIs (draft list, flows/services blocked); screen in `auth.log` | `mcp_server/security/` (`tool_access.py`, `screen_catalog.py`, `keycloak_admin.py`, `config.py`) | 🧪 |
| 3 | **Agent service** (port 8002): **all** LLM calls moved out of the frontend — general chat (`/agent/chat`, original chat prompt, used by Order Enquiry / Root Cause / Query Generator / `/chat`), inventory screens (`/agent/<screen>/chat`, original chat prompt + screen/role section), Code Builder (`/agent/code/generate`, original 3 phase prompts). Same loop limits and structured tool results as before; LangSmith tracing (one trace per request, Claude and tool calls as steps). Frontend routes `/api/chat`, `/api/code-generation`, `/api/agent/[screen]` only forward with the user's token | `mcp_server/agent/` (`app.py`, `chat.py`, `code_generation.py`, `prompts.py`, `tool_results.py`, `tracing.py`), `frontend/src/lib/agent-proxy.ts` | 🧪 |
| 4 | **UI: screens only**: sidebar hides screens the user lacks; renames; new Inventory Explorer and Inventory Errors; the 3 inventory screens use one shared panel and the agent service via `/api/agent/[screen]`; Code Builder requires `screen:code_builder` and only gets its screen's tools. Order/fulfilment screens unchanged | `frontend/src/components/dashboard/` (`Sidebar.tsx`, `MainContent.tsx`, `InventoryChatPanel.tsx`), `frontend/src/app/api/agent/`, `frontend/src/app/api/auth/me` | 🧪 |
| 5 | **Protect code approval**: files are written by the agent service, only with `action:approve_code`; class/package names validated, path must stay in the sandbox | `mcp_server/agent/approval.py`, `frontend/src/app/api/code-approval/route.ts` | 🧪 |
| 6 | **Notifications**: MCP server uses the user from the token; users only see/mark/dismiss their own (or shared) notifications | `mcp_server/api/routes.py`, `mcp_server/services/notification_service.py` | 🧪 |
| – | **Access check script** for denials without the UI | `mcp_server/check_tool_access.py` | 🧪 |

Backend checks done during the build (test Keycloak, test ports): screen tool lists per user, `TOOL-DENIED`,
`SCREEN-DENIED`, `OMS-API-DENIED`, agent 403 for a screen the user lacks, code approval 403 / success /
path-trick rejected, and the product-manager live-data question now answered with "use Stock Availability,
ask an admin for access".

### Remaining follow-ups (not done)

| Item | Why |
|---|---|
| Remove the unused `@anthropic-ai/sdk` package from `frontend/package.json` | No frontend code uses it any more (needs `npm uninstall`) |
| Confirm the read-only OMS API list | Draft in `mcp_server/security/config.py` |
| Agent service in Docker / AKS | Needs its own container/port and the same settings as the MCP server |

Rule: each phase is explained and agreed before any code is changed.

---

## 5. Open inputs

| Needed for | Question | Owner |
|---|---|---|
| Phase 2 | List of **read-only inventory APIs** allowed in `call_oms_api` (e.g. getATP, getInventorySupply, getAvailableInventory, getInventoryAlertsList). Draft can be prepared from the API docs. `call_oms_api` is already in Stock Availability; there is no real OMS API yet, so this must be done **before a real OMS is connected**. | Team |
| Live testing | Real OMS API and Oracle DB access, to test `call_oms_api`, `execute_sql_query`, `get_reprocess_errors` | Team |
| Phase 4 | Confirm screen names (section 2) | Team |
| S5 | Real data source for Inventory Alerts (currently mock) | Discuss later |

---

## 6. Known gaps (from code review)

| # | Gap | Fixed in |
|---|---|---|
| 1 | Every role sees every screen | Phase 4 (inventory screens + Code Builder) |
| 2 | Permissions are per tool, users think in screens | Phases 1–2 |
| 3 | Code approval (writes files to disk) has no role check | Phase 5 |
| 4 | Several screens show hard-coded sample data (Delayed Orders, At-Risk Orders, Fill Rate, Inventory Alerts, Fulfillment Health) | Later |
| 5 | *Access Control* screen is a mock-up, not connected to Keycloak | Later |
| 6 | Claude is not told the user's role → confusing "tool limitation" answers | Phase 3 |
| 7 | Notifications trust a `user-id` header sent by the browser | Phase 6 |
| 8 | MCP prompts (Templates) and resources are not filtered by role | Later |

---

## 7. Later / parked

| Item | Notes |
|---|---|
| ⏸ Order & fulfilment screens and roles | Same `screen:` pattern, after inventory is done |
| ⏸ Inventory Alerts real data | Discuss mock data first |
| ⏸ Other team's Azure AI Foundry agent using the hosted MCP server | They need a Keycloak client (service account) with a role; Keycloak must be hosted with HTTPS; may need the Streamable HTTP MCP endpoint; tokens expire every 5 min |
| ⏸ Company Microsoft login (Entra ID) and roles from AD groups | Keycloak setting, no code change |
| ⏸ Production Keycloak | `start` mode with PostgreSQL, HTTPS, new secrets (dev mode keeps data inside the container) |
| ⏸ AKS deployment settings | Add Keycloak settings to `aks-deployment.yaml`; secrets in Kubernetes Secrets |
| ⏸ Remove old `/api/chat` | After all screens use the agent service |
