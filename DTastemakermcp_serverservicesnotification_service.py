import uuid
from datetime import datetime
from mcp_server.db.models import Notification
from mcp_server.db.session import get_db_context

class NotificationService:
    """Service for managing notifications."""

    @staticmethod
    def create_notification(
        notification_type: str,
        title: str,
        message: str,
        session_id: str = None,
        request_id: str = None,
        user_id: str = None,
        file_path: str = None
    ) -> str:
        """Create a new notification."""
        notification_id = f"notif-{uuid.uuid4().hex[:12]}"

        with get_db_context() as db:
            notification = Notification(
                notification_id=notification_id,
                user_id=user_id,
                session_id=session_id,
                request_id=request_id,
                notification_type=notification_type,
                title=title,
                message=message,
                file_path=file_path,
                is_read=False,
                created_at=datetime.utcnow(),
            )
            db.add(notification)
            db.commit()

        print(f"[Notification] Created: {notification_id} - {notification_type}")
        return notification_id

    @staticmethod
    def get_notifications(user_id: str = None, unread_only: bool = False):
        """Get notifications for a user."""
        with get_db_context() as db:
            query = db.query(Notification)

            if user_id:
                query = query.filter(Notification.user_id == user_id)

            if unread_only:
                query = query.filter(Notification.is_read == False)
                query = query.filter(Notification.dismissed_at == None)

            notifications = query\
                .order_by(Notification.created_at.desc())\
                .all()

            return [
                {
                    "notification_id": n.notification_id,
                    "type": n.notification_type,
                    "title": n.title,
                    "message": n.message,
                    "file_path": n.file_path,
                    "session_id": n.session_id,
                    "request_id": n.request_id,
                    "is_read": n.is_read,
                    "created_at": n.created_at.isoformat(),
                }
                for n in notifications
            ]

    @staticmethod
    def mark_read(notification_id: str) -> bool:
        """Mark notification as read."""
        with get_db_context() as db:
            notification = db.query(Notification)\
                .filter(Notification.notification_id == notification_id)\
                .first()

            if not notification:
                return False

            notification.is_read = True
            db.commit()
            return True

    @staticmethod
    def dismiss_notification(notification_id: str) -> bool:
        """Dismiss a notification."""
        with get_db_context() as db:
            notification = db.query(Notification)\
                .filter(Notification.notification_id == notification_id)\
                .first()

            if not notification:
                return False

            notification.dismissed_at = datetime.utcnow()
            db.commit()
            return True

    @staticmethod
    def get_unread_count(user_id: str = None) -> int:
        """Get count of unread notifications."""
        with get_db_context() as db:
            query = db.query(Notification)\
                .filter(Notification.is_read == False)\
                .filter(Notification.dismissed_at == None)

            if user_id:
                query = query.filter(Notification.user_id == user_id)

            return query.count()
