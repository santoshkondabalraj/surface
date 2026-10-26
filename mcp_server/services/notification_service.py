import uuid
from datetime import datetime
from typing import Optional, List, Dict, Any

from sqlalchemy import or_

from db.models import Notification, CodeApprovalRequest, ApprovalStatus
from db.session import get_db_context

class NotificationService:
    @staticmethod
    def create_approval_notification(
        session_id: str,
        request_id: str,
        file_path: str,
        user_id: Optional[str] = None
    ) -> str:
        """Create a code approval notification.

        Args:
            session_id: Code generation session ID
            request_id: Approval request ID
            file_path: Target file path
            user_id: Optional user ID for notification targeting

        Returns:
            notification_id
        """
        notification_id = f"notif-{uuid.uuid4().hex[:12]}"

        with get_db_context() as db:
            notification = Notification(
                notification_id=notification_id,
                user_id=user_id,
                session_id=session_id,
                request_id=request_id,
                notification_type="CODE_APPROVAL_REQUIRED",
                title="Code generation ready for review",
                message=f"Your Java code is ready for approval. Review and approve in {file_path}",
                file_path=file_path
            )
            db.add(notification)
            db.commit()

        return notification_id

    @staticmethod
    def get_notifications(
        user_id: Optional[str] = None,
        unread_only: bool = False
    ) -> List[Dict[str, Any]]:
        """Get notifications.

        Args:
            user_id: Optional user ID: their notifications plus shared ones (no user)
            unread_only: Only return unread notifications

        Returns:
            List of notification dictionaries
        """
        with get_db_context() as db:
            query = db.query(Notification).filter(
                Notification.dismissed_at.is_(None)
            )

            if user_id:
                query = query.filter(_visible_to(user_id))

            if unread_only:
                query = query.filter(Notification.is_read == False)

            notifications = query.order_by(
                Notification.created_at.desc()
            ).all()

            return [
                {
                    "notification_id": n.notification_id,
                    "type": n.notification_type,
                    "title": n.title,
                    "message": n.message,
                    "file_path": n.file_path,
                    "request_id": n.request_id,
                    "is_read": n.is_read,
                    "created_at": n.created_at.isoformat()
                }
                for n in notifications
            ]

    @staticmethod
    def mark_as_read(notification_id: str, user_id: Optional[str] = None) -> bool:
        """Mark a notification as read.

        Args:
            notification_id: Notification ID
            user_id: Optional user ID; the notification must be theirs or shared

        Returns:
            True if successful
        """
        with get_db_context() as db:
            query = db.query(Notification).filter(
                Notification.notification_id == notification_id
            )
            if user_id:
                query = query.filter(_visible_to(user_id))
            notification = query.first()

            if not notification:
                return False

            notification.is_read = True
            db.commit()
            return True

    @staticmethod
    def dismiss_notification(notification_id: str, user_id: Optional[str] = None) -> bool:
        """Dismiss a notification.

        Args:
            notification_id: Notification ID
            user_id: Optional user ID; the notification must be theirs or shared

        Returns:
            True if successful
        """
        with get_db_context() as db:
            query = db.query(Notification).filter(
                Notification.notification_id == notification_id
            )
            if user_id:
                query = query.filter(_visible_to(user_id))
            notification = query.first()

            if not notification:
                return False

            notification.dismissed_at = datetime.utcnow()
            db.commit()
            return True

    @staticmethod
    def get_unread_count(user_id: Optional[str] = None) -> int:
        """Get count of unread notifications.

        Args:
            user_id: Optional user ID: their notifications plus shared ones (no user)

        Returns:
            Count of unread notifications
        """
        with get_db_context() as db:
            query = db.query(Notification).filter(
                Notification.is_read == False,
                Notification.dismissed_at.is_(None)
            )

            if user_id:
                query = query.filter(_visible_to(user_id))

            return query.count()


def _visible_to(user_id: str):
    """A user's own notifications plus shared ones that have no user."""
    return or_(Notification.user_id == user_id, Notification.user_id.is_(None))
