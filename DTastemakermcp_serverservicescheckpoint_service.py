import json
import uuid
from datetime import datetime, timedelta
from sqlalchemy.orm import Session
from mcp_server.db.models import CodeGenerationCheckpoint, CheckpointPhase
from mcp_server.db.session import get_db_context

class CheckpointService:
    """Service for managing code generation checkpoints."""

    @staticmethod
    def save_checkpoint(session_id: str, phase: str, data: dict) -> str:
        """Save a checkpoint for a code generation session."""
        checkpoint_id = f"{phase}-{uuid.uuid4().hex[:8]}"

        with get_db_context() as db:
            checkpoint = CodeGenerationCheckpoint(
                session_id=session_id,
                checkpoint_id=checkpoint_id,
                phase=CheckpointPhase(phase),
                data=data,
                created_at=datetime.utcnow(),
                expires_at=datetime.utcnow() + timedelta(days=30)
            )
            db.add(checkpoint)
            db.commit()

        print(f"[Checkpoint] Saved: {session_id} - {checkpoint_id}")
        return checkpoint_id

    @staticmethod
    def get_latest_checkpoint(session_id: str):
        """Get the most recent checkpoint for a session."""
        with get_db_context() as db:
            checkpoint = db.query(CodeGenerationCheckpoint)\
                .filter(CodeGenerationCheckpoint.session_id == session_id)\
                .order_by(CodeGenerationCheckpoint.created_at.desc())\
                .first()

            if not checkpoint:
                return None

            return {
                "checkpoint_id": checkpoint.checkpoint_id,
                "phase": checkpoint.phase.value,
                "data": checkpoint.data,
                "created_at": checkpoint.created_at.isoformat(),
            }

    @staticmethod
    def get_checkpoint(session_id: str, checkpoint_id: str):
        """Get a specific checkpoint by ID."""
        with get_db_context() as db:
            checkpoint = db.query(CodeGenerationCheckpoint)\
                .filter(
                    CodeGenerationCheckpoint.session_id == session_id,
                    CodeGenerationCheckpoint.checkpoint_id == checkpoint_id
                )\
                .first()

            if not checkpoint:
                return None

            return {
                "checkpoint_id": checkpoint.checkpoint_id,
                "phase": checkpoint.phase.value,
                "data": checkpoint.data,
                "created_at": checkpoint.created_at.isoformat(),
            }

    @staticmethod
    def list_checkpoints(session_id: str):
        """List all checkpoints for a session."""
        with get_db_context() as db:
            checkpoints = db.query(CodeGenerationCheckpoint)\
                .filter(CodeGenerationCheckpoint.session_id == session_id)\
                .order_by(CodeGenerationCheckpoint.created_at.desc())\
                .all()

            return [
                {
                    "checkpoint_id": c.checkpoint_id,
                    "phase": c.phase.value,
                    "created_at": c.created_at.isoformat(),
                }
                for c in checkpoints
            ]

    @staticmethod
    def restore_checkpoint(session_id: str, checkpoint_id: str):
        """Restore data from a checkpoint."""
        checkpoint = CheckpointService.get_checkpoint(session_id, checkpoint_id)
        if checkpoint:
            print(f"[Checkpoint] Restored: {session_id} - {checkpoint_id}")
        return checkpoint
