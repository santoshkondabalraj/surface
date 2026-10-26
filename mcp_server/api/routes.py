"""HTTP API routes for checkpoint and notification management."""
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel
from typing import Optional, List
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
