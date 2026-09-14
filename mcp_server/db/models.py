from sqlalchemy import Column, String, DateTime, JSON, Enum, Integer, Text, Boolean
from sqlalchemy.ext.declarative import declarative_base
from datetime import datetime, timedelta
import enum

Base = declarative_base()

class CheckpointPhase(str, enum.Enum):
    RESEARCH = "research"
    CLARIFICATION = "clarification"
    GENERATED_CODE = "generated_code"
    PENDING_APPROVAL = "pending_approval"

class ApprovalStatus(str, enum.Enum):
    PENDING = "pending"
    APPROVED = "approved"
    DENIED = "denied"

class CodeGenerationCheckpoint(Base):
    __tablename__ = "code_generation_checkpoints"

    session_id = Column(String(255), primary_key=True)
    checkpoint_id = Column(String(255), primary_key=True)
    phase = Column(Enum(CheckpointPhase))
    data = Column(JSON)
    created_at = Column(DateTime, default=datetime.utcnow)
    expires_at = Column(DateTime, default=lambda: datetime.utcnow() + timedelta(days=30))

    def __repr__(self):
        return f"<Checkpoint {self.session_id} - {self.phase.value}>"

class CodeApprovalRequest(Base):
    __tablename__ = "code_approval_requests"

    request_id = Column(String(255), primary_key=True)
    session_id = Column(String(255))
    file_path = Column(String(512))
    code_snippet = Column(Text)
    full_code = Column(Text)
    class_name = Column(String(255))
    compilation_valid = Column(Boolean, default=False)
    status = Column(Enum(ApprovalStatus), default=ApprovalStatus.PENDING)
    created_at = Column(DateTime, default=datetime.utcnow)
    expires_at = Column(DateTime, default=lambda: datetime.utcnow() + timedelta(days=30))
    approved_at = Column(DateTime, nullable=True)
    approved_by = Column(String(255), nullable=True)

    def __repr__(self):
        return f"<ApprovalRequest {self.request_id} - {self.status.value}>"

class Notification(Base):
    __tablename__ = "notifications"

    notification_id = Column(String(255), primary_key=True)
    user_id = Column(String(255), nullable=True)
    session_id = Column(String(255), nullable=True)
    request_id = Column(String(255), nullable=True)
    notification_type = Column(String(100))
    title = Column(String(255))
    message = Column(Text)
    file_path = Column(String(512), nullable=True)
    is_read = Column(Boolean, default=False)
    created_at = Column(DateTime, default=datetime.utcnow)
    dismissed_at = Column(DateTime, nullable=True)

    def __repr__(self):
        return f"<Notification {self.notification_id} - {self.notification_type}>"
