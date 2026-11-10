"""HTTP API of the agent service. The website forwards these with the user's token.

POST /agent/chat            general chat (Order Enquiry, Root Cause, Query Generator, /chat page)
POST /agent/{page}/chat     inventory page chat (adds the page's purpose to the prompt)
POST /agent/code/generate   Code Builder (research / clarification / generation)
POST /agent/code/approve    write approved code to disk; administrators only (tool:*)
GET  /health                liveness probe (no token)

Every route needs a valid token. The tools Claude may use come from the user's role only:
the MCP server lists and runs just those tools.
"""
import json
from typing import AsyncIterator, Literal

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from agent.approval import ApprovalError, write_approved_files
from agent.chat import run_chat
from agent.code_generation import run_code_generation
from agent.pages import PAGES
from agent.prompts import CHAT_SYSTEM_PROMPT, page_prompt, role_access_prompt
from agent.tracing import Trace
from security import add_keycloak_auth, client_roles, load_auth_config
from security.audit_log import audit, user_label, user_roles
from security.config import ALL_TOOLS_ROLE
from security.tool_access import allowed_tools
from security.tool_catalog import ToolCatalog

auth_config = load_auth_config()
tool_catalog = ToolCatalog(auth_config)

app = FastAPI(title="Orbiter Agent Service")
add_keycloak_auth(app, auth_config)


class ChatMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str


class ChatRequest(BaseModel):
    messages: list[ChatMessage]


class CodeGenerationRequest(ChatRequest):
    phase: Literal["research", "clarification", "generation"] = "research"
    session_id: str | None = None
    research_context: dict | None = None
    clarifications: list[dict] | None = None


class ApproveRequest(BaseModel):
    approval_request_id: str
    files: list[dict]


def _claims(request: Request) -> dict | None:
    return getattr(request.state, "token_claims", None)


def _is_admin(claims: dict | None) -> bool:
    return not auth_config.enabled or ALL_TOOLS_ROLE in client_roles(claims, auth_config.resource_client)


async def _role_tools(claims: dict | None) -> tuple[dict[str, str], dict[str, str]]:
    """(allowed, not allowed) tools for the token's role: the same rule the MCP server applies."""
    user_tools = allowed_tools(claims, auth_config.resource_client)
    every_tool = await tool_catalog.all_tools()
    allowed = {n: d for n, d in every_tool.items() if "*" in user_tools or n in user_tools}
    return allowed, {n: d for n, d in every_tool.items() if n not in allowed}


async def _chat_prompts(claims: dict | None, user: str) -> list[str]:
    """The shared system prompt, plus (with auth on) what the user's role allows."""
    prompts = [CHAT_SYSTEM_PROMPT]
    if auth_config.enabled:
        prompts.append(role_access_prompt(user, user_roles(claims), *await _role_tools(claims)))
    return prompts


def _root_cause(error: BaseException) -> BaseException:
    """MCP/anyio wrap failures in exception groups; report the first real error."""
    while isinstance(error, BaseExceptionGroup) and error.exceptions:
        error = error.exceptions[0]
    return error


def _bearer_token(request: Request) -> str | None:
    scheme, _, token = request.headers.get("authorization", "").partition(" ")
    return token if scheme.lower() == "bearer" and token else None


def _stream(events: AsyncIterator[dict], trace: Trace, user: str, label: str, end_trace: bool = True) -> StreamingResponse:
    """Server-sent events for the UI; errors become an "error" event and end the trace."""
    async def body():
        answer, tools_used, allowed = [], [], []
        try:
            async for event in events:
                if event.get("type") == "tools_available":
                    allowed = event["tools"]
                    continue
                if event.get("type") == "text_delta":
                    answer.append(event["delta"])
                elif event.get("type") == "tool_start":
                    tools_used.append(event["toolName"])
                yield f"data: {json.dumps(event, default=str)}\n\n"
            # The full answer in one place, instead of the streamed pieces
            no_access = sorted((await tool_catalog.all_tools()).keys() - set(allowed)) if auth_config.enabled else []
            audit.info(
                "AGENT-ANSWER  user=%s %s allowed=%s no_access=%s used=%s\n%s",
                user, label, ",".join(sorted(allowed)) or "-", ",".join(no_access) or "-",
                ",".join(tools_used) or "-", "".join(answer),
            )
            if end_trace:
                trace.end(outputs={"status": "complete"})
        except Exception as e:
            cause = _root_cause(e)
            audit.error("AGENT-ERROR   user=%s %s error=%r", user, label, cause)
            trace.end(error=str(cause))
            yield f"data: {json.dumps({'type': 'error', 'message': str(cause)})}\n\n"

    return StreamingResponse(body(), media_type="text/event-stream", headers={"Cache-Control": "no-cache"})


@app.get("/health")
def health():
    return {"status": "healthy"}


@app.post("/agent/chat")
async def general_chat(body: ChatRequest, request: Request):
    claims = _claims(request)
    user = user_label(claims)
    if not body.messages:
        raise HTTPException(status_code=400, detail="messages must not be empty")

    audit.info("AGENT-CHAT    user=%s page=- turns=%d", user, len(body.messages))
    trace = Trace("OMS Q&A Chat", {"messages": [m.model_dump() for m in body.messages]},
                  {"user": user, "page": "-"})
    events = run_chat([m.model_dump() for m in body.messages], _bearer_token(request),
                      await _chat_prompts(claims, user), trace, user)
    return _stream(events, trace, user, "page=-")


@app.post("/agent/code/generate")
async def code_generate(body: CodeGenerationRequest, request: Request):
    claims = _claims(request)
    user = user_label(claims)
    if not body.messages:
        raise HTTPException(status_code=400, detail="messages must not be empty")

    audit.info("AGENT-CODEGEN user=%s phase=%s session=%s", user, body.phase, body.session_id or "-")
    trace = Trace(
        f"Code Generation Phase: {body.phase}",
        {"phase": body.phase, "session_id": body.session_id, "initial_messages": len(body.messages),
         "research_context": bool(body.research_context), "clarifications": len(body.clarifications or [])},
        {"user": user, "page": "code_builder"},
    )
    events = run_code_generation(
        [m.model_dump() for m in body.messages], body.phase, body.research_context, body.clarifications,
        _bearer_token(request), trace,
    )
    # run_code_generation ends the trace itself with the phase summary
    return _stream(events, trace, user, "page=code_builder", end_trace=False)


@app.post("/agent/code/approve")
async def approve_code(body: ApproveRequest, request: Request):
    claims = _claims(request)
    user = user_label(claims)
    # Writing files to disk: administrators only
    if not _is_admin(claims):
        audit.warning("CODE-APPROVE-DENIED user=%s request=%s", user, body.approval_request_id)
        raise HTTPException(status_code=403, detail="Only administrators can approve code")
    if not body.files:
        raise HTTPException(status_code=400, detail="No files to write")

    try:
        written = write_approved_files(body.files)
    except ApprovalError as e:
        audit.warning("CODE-APPROVE-FAILED user=%s request=%s reason=%s", user, body.approval_request_id, e)
        raise HTTPException(status_code=e.status, detail=str(e))

    audit.info("CODE-APPROVED user=%s request=%s files=%s", user, body.approval_request_id,
               [f["relative_path"] for f in written])
    return {
        "success": True,
        "files_written": written,
        "file_path": written[0]["file_path"],
        "message": f"Code approved and written to disk successfully ({len(written)} file{'s' if len(written) > 1 else ''})",
    }


# Declared last so the fixed /agent/code/... and /agent/chat paths win over the page pattern
@app.post("/agent/{page_id}/chat")
async def page_chat(page_id: str, body: ChatRequest, request: Request):
    page = PAGES.get(page_id)
    if page is None:
        raise HTTPException(status_code=404, detail=f"Unknown page: {page_id}")

    claims = _claims(request)
    user = user_label(claims)
    if not body.messages:
        raise HTTPException(status_code=400, detail="messages must not be empty")

    audit.info("AGENT-CHAT    user=%s page=%s turns=%d", user, page_id, len(body.messages))
    trace = Trace(f"{page.title} Chat", {"messages": [m.model_dump() for m in body.messages]},
                  {"user": user, "page": page_id})
    events = run_chat(
        [m.model_dump() for m in body.messages], _bearer_token(request),
        [*await _chat_prompts(claims, user), page_prompt(page)], trace, user,
    )
    return _stream(events, trace, user, f"page={page_id}")
