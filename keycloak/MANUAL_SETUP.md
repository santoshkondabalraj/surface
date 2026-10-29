# Keycloak Manual Setup

Step-by-step setup of a Keycloak realm by hand in the admin console, and how to test it
against the Orbiter MCP server and agent service. Tool access comes from roles only, the same
for the website and every other client.

For the ready-made realm, import `realm-orbiter.json` instead (see `README.md`).

---

## Part 1: Start Keycloak

```powershell
podman run -d --name keycloak-manual -p 9595:8080 `
  -e KC_BOOTSTRAP_ADMIN_USERNAME=admin -e KC_BOOTSTRAP_ADMIN_PASSWORD=admin `
  quay.io/keycloak/keycloak:26.8.1 start-dev
```

Open `http://localhost:9595` and log in as `admin` / `admin`.

> Dev mode keeps its data inside the container. Deleting the container deletes all
> users, roles and clients.

## Part 2: Realm

Top-left realm dropdown → **Create realm** → Name `orbiter` → **Create**.

## Part 3: The MCP server's client (`orbiter-mcp`)

This client represents the MCP server. Its client roles are the tool permissions.

1. **Clients → Create client** → Client ID `orbiter-mcp` → **Next**
2. **Client authentication ON**, **Service accounts roles** ticked, untick **Standard flow**
   and **Direct access grants** → **Next → Save**
3. **Credentials** tab → copy the **Client secret** (called *SECRET-1* below)
4. **Service accounts roles** tab → **Assign role** → filter by **clients** → search and tick:
   - `realm-management` **view-clients**
   - `realm-management` **manage-clients**

   → **Assign**. The list shows 10 roles per page, so search by name.

These two permissions let the MCP server create a `tool:<name>` role for each of its tools.

## Part 4: Start the MCP server against this Keycloak

In the `mcp_server` folder. Command Prompt:

```cmd
set KEYCLOAK_URL=http://localhost:9595
set KEYCLOAK_RESOURCE_CLIENT_SECRET=<SECRET-1>
python server.py
```

PowerShell:

```powershell
$env:KEYCLOAK_URL="http://localhost:9595"
$env:KEYCLOAK_RESOURCE_CLIENT_SECRET="<SECRET-1>"
python server.py
```

These override `frontend/.env` for this window only. Check the startup output:

```
[AUTH] Created Keycloak tool roles (not granted to any role yet): tool:*, tool:call_oms_api, ...
[AUTH] Keycloak auth enabled (issuer=http://localhost:9595/realms/orbiter, audience=orbiter-mcp)
```

In Keycloak, **Clients → orbiter-mcp → Roles** now lists `tool:*` and one `tool:` role per tool.

### Settings the MCP server reads

| Setting | Required | Purpose |
|---|---|---|
| `KEYCLOAK_URL` | Yes | Keycloak address |
| `KEYCLOAK_REALM` | Yes | Realm name (`orbiter`) |
| `KEYCLOAK_RESOURCE_CLIENT_SECRET` | Recommended | `orbiter-mcp` secret, used to create the tool roles. Without it, tokens are still checked but the `tool:` roles must be created by hand. |
| `KEYCLOAK_RESOURCE_CLIENT` | No (default `orbiter-mcp`) | Name of the MCP server's client |
| `AUTH_ENABLED` | No (default `true`) | `false` turns off all checks (local development only) |

## Part 5: Roles

1. **Realm roles → Create role** → e.g. `product_manager` → **Save**
2. **Action → Add associated roles** → filter by **clients** → tick the `tool:` roles this job
   needs → **Assign**

Repeat for each job role. `tool:*` means every tool, including tools added later; give it only
to administrators.

## Part 6: Users (people)

1. **Users → Create new user**: fill in **Username, Email, First name, Last name**
   (Keycloak 26 requires all of them), turn **Email verified ON** → **Create**
2. **Credentials → Set password** → **Temporary OFF** → **Save**
3. **Details → Required user actions** must be empty
4. **Role mapping → Assign role** → filter by realm roles → e.g. `product_manager`

If a token request returns `"Account is not fully set up"`, one of steps 1–3 is incomplete
(usually a missing last name, unverified email, or a pending *Update Password*).

## Part 7: The login client for every client (`orbiter-app`)

One client for the website, Azure AI Foundry, Postman, scripts and apps. Only the MCP server
uses `orbiter-mcp`.

1. **Clients → Create client** → Client ID `orbiter-app` → **Next**
2. **Client authentication ON**, tick **Standard flow**, **Direct access grants** and
   **Service accounts roles** → **Next**
3. Login settings (for the website; add other clients' callback URLs to *Valid redirect URIs* later):
   - Root URL `http://localhost:3000`
   - Valid redirect URIs `http://localhost:3000/api/auth/callback`
   - Valid post logout redirect URIs `http://localhost:3000/*`
   - Web origins `http://localhost:3000`

   → **Save**
4. **Credentials** → copy the **Client secret** (*SECRET-2*). This is the secret every client uses
   (`KEYCLOAK_CLIENT_SECRET` in `frontend/.env`).
5. **Audience mapper**: the MCP server only accepts tokens meant for `orbiter-mcp`.
   **Client scopes** → `orbiter-app-dedicated` → **Configure a new mapper** → **Audience**:
   - Name `orbiter-mcp-audience`
   - Included Client Audience `orbiter-mcp`
   - **Add to access token ON** → **Save**
6. **Service accounts roles → Assign role** → filter by realm roles → `product_manager`.
   This is the role an app gets when it logs in with no person (`client_credentials`).

| Setting | Used for |
|---|---|
| Standard flow | Browser login: website, Azure AI Foundry |
| Direct access grants | Username + password: Postman, `check_tool_access.py`. Turn off when not needed |
| Service accounts roles | An app with no person (`client_credentials`) |

---

## Part 9: Testing

### A. Get a token

Postman: `POST http://localhost:9595/realms/orbiter/protocol/openid-connect/token`,
Authorization **No Auth**, Body `x-www-form-urlencoded`:

| As a person | As an app |
|---|---|
| `grant_type` = `password` | `grant_type` = `client_credentials` |
| `client_id` = `orbiter-app` | `client_id` = `orbiter-app` |
| `client_secret` = *SECRET-2* | `client_secret` = *SECRET-2* |
| `username`, `password` | |

Copy `access_token`. It is valid for 5 minutes.

`grant_type` tells Keycloak how you log in: `password` for a person, `client_credentials`
for an app logging in as itself.

### B. MCP server

Postman desktop → **New → MCP** → `http://localhost:8001/mcp-http/` → Authorization
**Bearer Token** → **Connect**. Only the role's tools are listed.

Postman reads the token when it connects: after changing the token or user,
**disconnect and connect again**.

### C. Chat (agent service)

Start the agent service with the same settings as Part 4, then `python agent_server.py`.

Postman: `POST http://localhost:8002/agent/chat`, Bearer token, Body raw JSON:

```json
{ "messages": [ { "role": "user", "content": "Which tables store inventory supply?" } ] }
```

The response is a stream of small events (`text_delta`, `tool_start`, ..., `message_stop`).
The full answer is written to `agent.log`.

Page chats (`/agent/inventory_explorer/chat`, ...) work the same way; they only add the page's purpose
to the prompt.

### D. Logs (`mcp_server/logs/`)

| File | Lines |
|---|---|
| `auth.log` | `LOGIN-CONNECT`, `TOOLS-LISTED visible=…/13 no_access=…`, `TOOL-ALLOWED`, `TOOL-DONE`, `TOOL-DENIED`, `REJECTED` |
| `agent.log` | `AGENT-CHAT`, `AGENT-ANSWER allowed=… no_access=… used=…` followed by the full answer |

### E. Negative tests

| Test | Expected |
|---|---|
| No token, or an expired token | `REJECTED` |
| Token from a different Keycloak | `REJECTED` (wrong issuer) |
| Audience mapper removed from `orbiter-app` | `REJECTED` (wrong audience) |
| Wrong client secret | Keycloak returns `unauthorized_client` |
| Ask for live data with a role that has no SQL / OMS API tool | Claude says right away that the access does not include it |
| Remove a tool from the role, get a new token, reconnect | One tool fewer |

---

## Part 10: Day-to-day changes

No code change or restart is needed for roles, users or apps.

| To | Do |
|---|---|
| Add a role | Realm roles → create → add `tool:` roles |
| Add a person | Users → create (Part 6) → assign a role |
| Add a client (app, Foundry, ...) | Give it the `orbiter-app` ID and secret; for browser login add its callback URL to *Valid redirect URIs* |
| Add a tool (code) | Deploy and restart the MCP server, which creates `tool:<name>`. Add it to the roles that should have it; until then nobody can use it. |

Changes apply from the user's next token (at most 5 minutes later).

## Part 11: Back to normal

- Restart the MCP server and agent service in new windows without the overrides, so they use
  the Keycloak in `frontend/.env` again.
- Stop the test Keycloak: `podman stop keycloak-manual`
- Before production: delete test users and turn off **Direct access grants** on `orbiter-app` if nobody needs it.
