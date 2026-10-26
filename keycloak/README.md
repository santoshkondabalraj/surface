# Login, screens and tool permissions (Keycloak)

Users log in to the frontend through Keycloak. Their roles decide which **screens** they see
and which MCP **tools** those screens may use. The MCP server and the agent service enforce this
on every request; the UI only hides what the user can't open.

## How it works

```
Role (job)        →  Screen permission            →  Tool permissions
product_manager   →  screen:inventory_explorer    →  tool:retrieve_skills_tool, tool:query_kg, ...
support_analyst   →  + screen:stock_availability  →  + tool:call_oms_api, tool:execute_sql_query, ...
                  →  + screen:inventory_errors    →  + tool:get_reprocess_errors, ...
developer         →  + screen:code_builder, action:approve_code
```

All permissions are client roles of the **orbiter-mcp** client (*Clients → orbiter-mcp → Roles*):

| Permission | Meaning |
|---|---|
| `tool:<name>` | May use one MCP tool. `tool:*` = every tool, including future ones |
| `screen:<id>` | May open a screen; contains the tools that screen uses (*Associated roles*) |
| `action:approve_code` | May approve generated code (writes files) |

Inside a screen, a user only gets **that screen's tools that their roles also allow**.

| Role | Screens | Tools |
|---|---|---|
| `product_manager` | Inventory Explorer | 9 (documentation, no live data) |
| `support_analyst` | Inventory Explorer, Stock Availability, Inventory Errors | 13 |
| `developer` | all 4 + approve code | 13 |
| `orbiter_admin` | all + approve code | all (`tool:*`) |
| `test_limited` | none | 2 (`lookup_status_code`, `get_sterling_columns`), **test only** |

`call_oms_api` additionally only runs read-only inventory APIs (list in `mcp_server/security/config.py`,
or `OMS_API_ALLOWLIST` in `.env`), for every role including admins.

## Run locally

1. Keycloak: load `keycloak/realm-orbiter.json`
   - **Existing Keycloak** (e.g. port 9494): admin console → realm dropdown → *Create realm* →
     *Resource file* → choose the file → *Create*. If `orbiter` exists, delete it first
     (*Realm settings → Action → Delete*). Set `KEYCLOAK_URL` in `frontend/.env`.
   - **New local Keycloak** on port 8080: `podman compose -f keycloak/compose.yml up -d`
2. MCP server: `cd mcp_server` → `python server.py` (port 8001)
3. Agent service: `cd mcp_server` → `python agent_server.py` (port 8002; runs every LLM call: chat, inventory screens, Code Builder; traces to LangSmith)
4. Frontend: `cd frontend` → `npm run dev` (port 3000) → you are sent to the Keycloak login page

Dev mode keeps everything inside the container: changes made in the admin console are lost when the
container is removed. Put permanent changes in `realm-orbiter.json`.

### Test users (password = username)

| User | Role | Sees |
|---|---|---|
| `pm.user` | product_manager | Inventory Explorer |
| `support.user` | support_analyst | Explorer, Stock Availability, Inventory Errors |
| `dev.user` | developer | all inventory screens + Code Builder, can approve code |
| `admin.user` | orbiter_admin | everything |
| `test.user` | test_limited | no screens; 2 tools (for denial tests) |

Keycloak admin console: http://localhost:9494 (your admin user).

### Check access without the UI

`mcp_server/check_tool_access.py` logs in as a test user (through the **test-only** client
`orbiter-test-cli`) and calls tools directly, so denials show up in `mcp_server/logs/auth.log`:

```
cd mcp_server
python check_tool_access.py test.user
python check_tool_access.py pm.user --screen inventory_explorer --call lookup_status_code --call execute_sql_query
python check_tool_access.py support.user --screen stock_availability --call call_oms_api
```

## Logs

| File | Written by | Lines |
|---|---|---|
| `mcp_server/logs/auth.log` | MCP server | `LOGIN-CONNECT`, `TOOLS-LISTED`, `TOOL-ALLOWED`, `TOOL-DONE`, `TOOL-DENIED`, `SCREEN-DENIED`, `OMS-API-DENIED`, `REJECTED` |
| `mcp_server/logs/agent.log` | Agent service | `AGENT-CHAT`, `AGENT-CODEGEN`, `AGENT-ERROR`, `SCREEN-DENIED`, `CODE-APPROVED`, `CODE-APPROVE-DENIED`, `CODE-APPROVE-FAILED` |
| LangSmith project `LANGSMITH_PROJECT` | Agent service | One trace per chat / Code Builder phase, with each Claude call and tool call |

Watch live: `Get-Content mcp_server\logs\auth.log -Wait -Tail 20`

## Common tasks (no code changes)

**Change what a role can do**: *Realm roles* → role → *Associated roles* → add/remove `screen:` or `action:` permissions.

**Change a screen's tools**: *Clients* → `orbiter-mcp` → *Roles* → `screen:<id>` → *Associated roles*.
The MCP server picks this up within 5 minutes.

**Add a new tool**
1. Register the tool in the MCP server as usual and restart it.
2. On startup the server creates the `tool:<name>` permission in Keycloak
   (log line: `[AUTH] Created Keycloak tool roles ...`). Nobody can use it yet (except `tool:*`).
3. Add it to the screens that should offer it (step above).

**Add a new role**: *Realm roles* → *Create role* → *Associated roles* → pick screens/actions →
give it to users (*Users* → user → *Role mapping*).

**Add a user**: *Users* → *Add user* → *Credentials* tab → set password → *Role mapping*.

Users get changes the next time their token refreshes (within 5 minutes) or at their next login.

**Turn auth off for local debugging**: `AUTH_ENABLED=false` in `frontend/.env`, restart all apps.
Never do this on a shared or deployed environment.

## Settings (`frontend/.env`, read by all apps)

| Setting | Used by | Meaning |
|---|---|---|
| `AUTH_ENABLED` | all | `false` disables login and permissions |
| `APP_URL` | frontend | Public URL of the frontend (Keycloak redirects back here) |
| `AUTH_SECRET` | frontend | Encrypts the login cookie; long random string |
| `KEYCLOAK_URL`, `KEYCLOAK_REALM` | all | Keycloak address and realm |
| `KEYCLOAK_CLIENT_ID`, `KEYCLOAK_CLIENT_SECRET` | frontend | Login client `orbiter-frontend` |
| `KEYCLOAK_RESOURCE_CLIENT`, `KEYCLOAK_RESOURCE_CLIENT_SECRET` | MCP server, agent | Client `orbiter-mcp` holding the permissions; the secret lets the server register new tools and read screen contents |
| `MCP_SERVER_URL` | frontend, agent | MCP server address |
| `AGENT_SERVICE_URL` | frontend | Agent service address |
| `OMS_API_ALLOWLIST` | MCP server | Optional: comma-separated read-only OMS APIs (overrides the default list) |

The secrets in `realm-orbiter.json` and `.env` are for local development only.

## Before deploying (AKS)

- Delete the test-only client `orbiter-test-cli` and the `test_limited` role / `test.user`.
- Run Keycloak in production mode with PostgreSQL and HTTPS, and create new client secrets.
- Deploy the agent service (`python agent_server.py`) next to the MCP server, with the settings above
  (secrets in Kubernetes Secrets).
- Add the deployed frontend URL to the `orbiter-frontend` client's *Valid redirect URIs*
  (`https://<frontend>/api/auth/callback`) and set `APP_URL` to it.
- `KEYCLOAK_URL` must be the same address for all apps, because tokens are checked against exactly that URL.
- Optional: connect Microsoft Entra ID under *Identity providers*; roles keep working the same way.
