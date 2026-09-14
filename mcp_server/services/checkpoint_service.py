import json
import uuid
from datetime import datetime, timedelta
from typing import Optional, Dict, Any

from db.models import CodeGenerationCheckpoint, CheckpointPhase
from db.session import get_db_context
from config import CHECKPOINT_TTL_DAYS

class CheckpointService:
    @staticmethod
    def save_checkpoint(
        session_id: str,
        phase: CheckpointPhase,
        data: Dict[str, Any]
    ) -> str:
        """Save a checkpoint for a code generation session.

        Args:
            session_id: Unique session identifier
            phase: Checkpoint phase (research, clarification, generated_code, pending_approval)
            data: Checkpoint data to persist

        Returns:
            checkpoint_id: Unique checkpoint identifier
        """
        checkpoint_id = f"{phase.value}-{uuid.uuid4().hex[:8]}"

        with get_db_context() as db:
            checkpoint = CodeGenerationCheckpoint(
                session_id=session_id,
                checkpoint_id=checkpoint_id,
                phase=phase,
                data=json.dumps(data),
                expires_at=datetime.utcnow() + timedelta(days=CHECKPOINT_TTL_DAYS)
            )
            db.add(checkpoint)
            db.commit()

        return checkpoint_id

    @staticmethod
    def get_latest_checkpoint(session_id: str) -> Optional[Dict[str, Any]]:
        """Get the most recent checkpoint for a session.

        Args:
            session_id: Session identifier

        Returns:
            Dictionary with checkpoint_id, phase, data, or None if not found
        """
        with get_db_context() as db:
            checkpoint = db.query(CodeGenerationCheckpoint).filter(
                CodeGenerationCheckpoint.session_id == session_id,
                CodeGenerationCheckpoint.expires_at > datetime.utcnow()
            ).order_by(
                CodeGenerationCheckpoint.created_at.desc()
            ).first()

            if not checkpoint:
                return None

            return {
                "checkpoint_id": checkpoint.checkpoint_id,
                "phase": checkpoint.phase.value,
                "data": json.loads(checkpoint.data),
                "created_at": checkpoint.created_at.isoformat()
            }

    @staticmethod
    def get_checkpoint_by_id(
        session_id: str,
        checkpoint_id: str
    ) -> Optional[Dict[str, Any]]:
        """Get a specific checkpoint by ID.

        Args:
            session_id: Session identifier
            checkpoint_id: Checkpoint identifier

        Returns:
            Dictionary with checkpoint data or None if not found
        """
        with get_db_context() as db:
            checkpoint = db.query(CodeGenerationCheckpoint).filter(
                CodeGenerationCheckpoint.session_id == session_id,
                CodeGenerationCheckpoint.checkpoint_id == checkpoint_id,
                CodeGenerationCheckpoint.expires_at > datetime.utcnow()
            ).first()

            if not checkpoint:
                return None

            return {
                "checkpoint_id": checkpoint.checkpoint_id,
                "phase": checkpoint.phase.value,
                "data": json.loads(checkpoint.data),
                "created_at": checkpoint.created_at.isoformat()
            }

    @staticmethod
    def list_checkpoints(session_id: str) -> list:
        """List all active checkpoints for a session.

        Args:
            session_id: Session identifier

        Returns:
            List of checkpoint dictionaries
        """
        with get_db_context() as db:
            checkpoints = db.query(CodeGenerationCheckpoint).filter(
                CodeGenerationCheckpoint.session_id == session_id,
                CodeGenerationCheckpoint.expires_at > datetime.utcnow()
            ).order_by(
                CodeGenerationCheckpoint.created_at.desc()
            ).all()

            return [
                {
                    "checkpoint_id": cp.checkpoint_id,
                    "phase": cp.phase.value,
                    "created_at": cp.created_at.isoformat()
                }
                for cp in checkpoints
            ]

    @staticmethod
    def cleanup_expired_checkpoints() -> int:
        """Delete all expired checkpoints.

        Returns:
            Number of checkpoints deleted
        """
        with get_db_context() as db:
            result = db.query(CodeGenerationCheckpoint).filter(
                CodeGenerationCheckpoint.expires_at <= datetime.utcnow()
            ).delete()
            db.commit()
            return result
