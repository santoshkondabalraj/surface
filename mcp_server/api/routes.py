"""HTTP API routes for checkpoint, notification, and output-validation."""
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel
from typing import Optional, List, Any
from services import CheckpointService, NotificationService
from db.models import CheckpointPhase

router = APIRouter(prefix="/api")


def _caller_id(http_request: Request, body_user_id: Optional[str]) -> Optional[str]:
    """The logged-in user from the verified token; the body's user_id only counts when auth is off."""
    claims = getattr(http_request.state, "token_claims", None)
    if claims:
        return claims.get("preferred_username") or claims.get("sub")
    return body_user_id

# ============================================================================
# Golden-set output validator (gate for Maestro "Validate output").
# Imported defensively: if the uipath SDK or golden sets are missing, the
# MCP server still starts and /api/validate reports 503 instead of crashing.
# ============================================================================
try:
    from validation.golden_validator import validate as _validate_output_async
    _VALIDATOR_OK = True
    _VALIDATOR_ERR = None
except Exception as _e:  # missing uipath SDK, bad golden_sets.json, etc.
    _validate_output_async = None
    _VALIDATOR_OK = False
    _VALIDATOR_ERR = str(_e)

# ============================================================================
# Pydantic Models
# ============================================================================

class CheckpointListRequest(BaseModel):
    session_id: str

class CheckpointGetRequest(BaseModel):
    session_id: str
    checkpoint_id: str

class NotificationListRequest(BaseModel):
    user_id: Optional[str] = None
    unread_only: bool = False

class NotificationActionRequest(BaseModel):
    notification_id: str
    user_id: Optional[str] = None

class UnreadCountRequest(BaseModel):
    user_id: Optional[str] = None

class ValidateRequest(BaseModel):
    query: str                      # the user question the agent answered
    agent_output: Any               # the agent's live answer (str or structured)
    category: Optional[str] = None  # agent-declared bucket (routes to a golden set)

# ============================================================================
# Checkpoint Routes
# ============================================================================

@router.post("/checkpoints/list")
async def list_checkpoints(request: CheckpointListRequest):
    """List all checkpoints for a session."""
    try:
        checkpoints = CheckpointService.list_checkpoints(request.session_id)
        return {"checkpoints": checkpoints}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/checkpoints/latest")
async def get_latest_checkpoint(request: CheckpointListRequest):
    """Get the most recent checkpoint for a session."""
    try:
        checkpoint = CheckpointService.get_latest_checkpoint(request.session_id)
        if not checkpoint:
            raise HTTPException(status_code=404, detail="No checkpoint found")
        return checkpoint
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/checkpoints/get")
async def get_checkpoint(request: CheckpointGetRequest):
    """Get a specific checkpoint by ID."""
    try:
        checkpoint = CheckpointService.get_checkpoint_by_id(
            request.session_id,
            request.checkpoint_id
        )
        if not checkpoint:
            raise HTTPException(status_code=404, detail="Checkpoint not found")
        return checkpoint
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# ============================================================================
# Notification Routes
# ============================================================================

@router.post("/notifications/list")
async def list_notifications(request: NotificationListRequest, http_request: Request):
    """List the caller's notifications."""
    try:
        notifications = NotificationService.get_notifications(
            user_id=_caller_id(http_request, request.user_id),
            unread_only=request.unread_only
        )
        return {"notifications": notifications}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/notifications/mark_read")
async def mark_notification_read(request: NotificationActionRequest, http_request: Request):
    """Mark one of the caller's notifications as read."""
    try:
        success = NotificationService.mark_as_read(request.notification_id, _caller_id(http_request, request.user_id))
        if not success:
            raise HTTPException(status_code=404, detail="Notification not found")
        return {"success": True}
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/notifications/dismiss")
async def dismiss_notification(request: NotificationActionRequest, http_request: Request):
    """Dismiss one of the caller's notifications."""
    try:
        success = NotificationService.dismiss_notification(request.notification_id, _caller_id(http_request, request.user_id))
        if not success:
            raise HTTPException(status_code=404, detail="Notification not found")
        return {"success": True}
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/notifications/unread_count")
async def get_unread_count(request: UnreadCountRequest, http_request: Request):
    """Get the caller's count of unread notifications."""
    try:
        count = NotificationService.get_unread_count(user_id=_caller_id(http_request, request.user_id))
        return {"unread_count": count}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# ============================================================================
# Output Validation Route  (Maestro "Validate output" gate)
# ============================================================================

@router.post("/validate")
async def validate_output(request: ValidateRequest):
    """Compare the agent's live answer against the per-category golden set and
    return the gate verdict. Maestro's Validate node calls this and maps the
    `outputOk` field into its Output-OK? gateway.

    Returns e.g.:
      {"outputOk": true, "score": 0.91, "method": "json:numeric",
       "category": "status", "threshold": 0.85, "matched_question": "..."}
    """
    if not _VALIDATOR_OK:
        raise HTTPException(status_code=503,
                            detail=f"Validator unavailable: {_VALIDATOR_ERR}")
    try:
        return await _validate_output_async(
            request.query, request.agent_output, request.category or ""
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
