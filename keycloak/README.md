# Login and tool permissions (Keycloak)

One setup for every client: the website, apps, Postman, Azure AI Foundry and other MCP clients.
**A user's (or app's) role decides which MCP tools it may use.** The MCP server enforces this on
every request. The website only hides pages whose tools the role does not have.

## How it works

```
Realm role (job)   →  Tool permissions (client roles of orbiter-mcp)
product_manager    →  tool:retrieve_skills_tool, tool:query_kg, ... (9 documentation tools)
support_analyst    →  all 13 tools, listed one by one
orbiter_admin      →  tool:*  (every tool, including tools added later; may approve code)
```

| Permission | Meaning |
|---|---|
| `tool:<name>` | May use one MCP tool |
| `tool:*` | Every tool, including future ones. Also needed to approve generated code (writes files) |

| Role | Tools | Website pages shown |
|---|---|---|
| `product_manager` | 9 (documentation, no live data) | Inventory Explorer, Inventory Alerts, Code Builder |
| `support_analyst` | 13 | all inventory pages + Code Builder |
| `orbiter_admin` | all (`tool:*`) | everything, can approve code |
| `test_limited` | 2 (`lookup_status_code`, `get_sterling_columns`), **test only** | none |

Website pages are shown when the role has one of the tools the page works with
(`frontend/src/components/dashboard/Sidebar.tsx`):

| Page | Shown with any of |
|---|---|
| Inventory Explorer, Inventory Alerts | `retrieve_skills_tool`, `query_kg`, `sterling_framework_guide` |
| Stock Availability | `execute_sql_query`, `call_oms_api` |
| Inventory Errors | `get_reprocess_errors` |
| Code Builder | `get_ue_schemas`, `get_event_templates`, `get_api_schema` |

`call_oms_api` additionally only runs read-only inventory APIs (list in `mcp_server/security/config.py`,
or `OMS_API_ALLOWLIST` in `.env`), for every role including admins.

## Run locally

1. Keycloak: load `keycloak/realm-orbiter.json`
   - **Existing Keycloak** (e.g. port 9494): admin console → realm dropdown → *Create realm* →
     *Resource file* → choose the file → *Create*. If `orbiter` exists, delete it first
     (*Realm settings → Action → Delete*). Set `KEYCLOAK_URL` in `frontend/.env`.
   - **New local Keycloak** on port 8080: `podman compose -f keycloak/compose.yml up -d`
   - To build it by hand instead, see `MANUAL_SETUP.md`.
2. MCP server: `cd mcp_server` → `python server.py` (port 8001)
3. Agent service: `cd mcp_server` → `python agent_server.py` (port 8002; runs every LLM call; traces to LangSmith)
4. Frontend: `cd frontend` → `npm run dev` (port 3000) → you are sent to the Keycloak login page

Dev mode keeps everything inside the container: changes made in the admin console are lost when the
container is removed. Put permanent changes in `realm-orbiter.json`.

### What the realm file contains

Two clients: one for the MCP server, one shared login client for everything else.

| Client | Purpose | Dev secret |
|---|---|---|
| `orbiter-mcp` | The MCP server only; holds the `tool:` roles; its service account creates roles for new tools. **Never share its secret** (it can change Keycloak clients) | `orbiter-mcp-dev-secret` |
| `orbiter-app` | **The one login client for every client**: website, Azure AI Foundry, Postman, scripts, apps. People log in as themselves (browser login or username/password); an app with no person uses `client_credentials` and gets the `product_manager` role | `orbiter-app-dev-secret` |

`orbiter-app` settings: Standard flow ON (browser login), Direct access grants ON (username/password for
Postman and scripts; turn off when not needed), Service accounts ON, audience mapper `orbiter-mcp`.
Add each client's login callback URL to its *Valid redirect URIs* (website: `<site>/api/auth/callback`).

### Test users (password = username)

| User | Role |
|---|---|
| `pm.user` | product_manager |
| `support.user` | support_analyst |
| `admin.user` | orbiter_admin |
| `test.user` | test_limited (for denial tests) |

Keycloak admin console: http://localhost:9494 (your admin user).

### Check access without the UI

`mcp_server/check_tool_access.py` logs in as a test user (through `orbiter-app`, using
`KEYCLOAK_CLIENT_ID` / `KEYCLOAK_CLIENT_SECRET`) and calls tools directly, so denials show up in
`mcp_server/logs/auth.log`:

```
cd mcp_server
python check_tool_access.py test.user
python check_tool_access.py pm.user --call lookup_status_code --call execute_sql_query
python check_tool_access.py support.user --call call_oms_api
```

## Other clients (apps, Postman, Azure AI Foundry)

They connect straight to the MCP server (Streamable HTTP, `/mcp-http/`) with `Authorization: Bearer <token>` and get
their role's tools. No agent service needed.

All of them use the one login client `orbiter-app` and its secret:

- **Tool used by people** (e.g. Azure AI Foundry): browser login (authorization code). Add the tool's
  redirect URL to `orbiter-app` *Valid redirect URIs*. Each person logs in with their own Keycloak user.
- **App with no person**: `grant_type=client_credentials`; gets the role on the `orbiter-app` service
  account (`product_manager`).
- **Postman / scripts**: `grant_type=password` with `client_id=orbiter-app`, `client_secret`, username, password.

Never give the `orbiter-mcp` secret to anyone; it stays with the MCP server.

## Logs

| File | Written by | Lines |
|---|---|---|
| `mcp_server/logs/auth.log` | MCP server | `LOGIN-CONNECT`, `TOOLS-LISTED`, `TOOL-ALLOWED`, `TOOL-DONE`, `TOOL-DENIED`, `OMS-API-DENIED`, `REJECTED` |
| `mcp_server/logs/agent.log` | Agent service | `AGENT-CHAT`, `AGENT-ANSWER` (allowed / no_access / used tools + full answer), `AGENT-CODEGEN`, `AGENT-ERROR`, `CODE-APPROVED`, `CODE-APPROVE-DENIED`, `CODE-APPROVE-FAILED` |
| LangSmith project `LANGSMITH_PROJECT` | Agent service | One trace per chat / Code Builder phase, with each Claude call and tool call |

Watch live: `Get-Content mcp_server\logs\auth.log -Wait -Tail 20`

## Common tasks (no code changes)

**Change what a role can do**: *Realm roles* → role → *Associated roles* → add/remove `tool:` permissions.

**Add a new tool**
1. Register the tool in the MCP server as usual and restart it.
2. On startup the server creates the `tool:<name>` permission in Keycloak
   (log line: `[AUTH] Created Keycloak tool roles ...`). Nobody can use it yet (except `tool:*`).
3. Add it to the roles that should have it (step above).

**Add a new role**: *Realm roles* → *Create role* → *Associated roles* → pick `tool:` permissions →
give it to users (*Users* → user → *Role mapping*).

**Add a user**: *Users* → *Add user* (username, email, first and last name, email verified) →
*Credentials* tab → set password (Temporary OFF) → *Role mapping*.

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
| `KEYCLOAK_CLIENT_ID`, `KEYCLOAK_CLIENT_SECRET` | frontend, `check_tool_access.py` | Login client `orbiter-app` |
| `KEYCLOAK_RESOURCE_CLIENT`, `KEYCLOAK_RESOURCE_CLIENT_SECRET` | MCP server, agent | Client `orbiter-mcp` holding the permissions; the secret lets the server register new tools and read the tool list |
| `MCP_SERVER_URL` | frontend, agent | MCP server address |
| `AGENT_SERVICE_URL` | frontend | Agent service address |
| `OMS_API_ALLOWLIST` | MCP server | Optional: comma-separated read-only OMS APIs (overrides the default list) |

The secrets in `realm-orbiter.json` and `.env` are for local development only.

## Before deploying (AKS)

- Delete the `test_limited` role and the test users; turn off *Direct access grants* on `orbiter-app`
  when Postman/script logins are no longer needed.
- Run Keycloak with PostgreSQL (or, for testing only, one pod with a disk at `/opt/keycloak/data`)
  and HTTPS, and create new client secrets.
- Deploy the agent service (`python agent_server.py`) next to the MCP server, with the settings above
  (secrets in Kubernetes Secrets).
- Add the deployed frontend URL to the `orbiter-app` client's *Valid redirect URIs*
  (`https://<frontend>/api/auth/callback`) and set `APP_URL` to it.
- `KEYCLOAK_URL` must be the same address for all apps, because tokens are checked against exactly that URL.
- Optional: connect Microsoft Entra ID under *Identity providers*; roles keep working the same way.

## UiPath Maestro (`/api/validate`) and other HTTP callers

Every MCP server route except `/health` needs a token, including `/api/validate`. A caller with no
person (UiPath Maestro, the UiPath relay) gets one from `orbiter-app` and sends it as
`Authorization: Bearer <token>`:

```
POST https://<keycloak>/realms/orbiter/protocol/openid-connect/token
grant_type=client_credentials&client_id=orbiter-app&client_secret=<orbiter-app secret>
```

Tokens last 5 minutes; fetch a new one per run (or when a call returns 401).
