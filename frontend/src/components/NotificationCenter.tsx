"use client";

import { useState, useEffect } from "react";
import { useNotificationStore } from "@/store/notification-store";

export default function NotificationCenter() {
  const [open, setOpen] = useState(false);
  const { notifications, unreadCount, markAsRead, dismissNotification } =
    useNotificationStore();

  useEffect(() => {
    const fetchNotifications = async () => {
      try {
        const response = await fetch("/api/notifications");
        if (response.ok) {
          const data = await response.json();
          useNotificationStore.setState({ notifications: data.notifications || [] });
        }
      } catch (error) {
        console.error("Failed to fetch notifications:", error);
      }
    };

    // Fetch on mount and refresh every 30 seconds
    fetchNotifications();
    const interval = setInterval(fetchNotifications, 30000);
    return () => clearInterval(interval);
  }, []);

  const handleDismiss = async (notification_id: string) => {
    try {
      await fetch("/api/notifications", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ action: "dismiss", notification_id }),
      });
      dismissNotification(notification_id);
    } catch (error) {
      console.error("Failed to dismiss notification:", error);
    }
  };

  const handleMarkRead = async (notification_id: string) => {
    try {
      await fetch("/api/notifications", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ action: "mark_read", notification_id }),
      });
      markAsRead(notification_id);
    } catch (error) {
      console.error("Failed to mark notification as read:", error);
    }
  };

  return (
    <div className="relative">
      {/* Notification Badge */}
      <button
        onClick={() => setOpen(!open)}
        className="relative p-2 text-[var(--color-text-muted)] hover:text-[var(--color-text-primary)] transition-colors"
        title="Notifications"
      >
        <svg
          className="w-5 h-5"
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          strokeWidth="2"
        >
          <path d="M18 8A6 6 0 0 0 6 8c0 7-3 9-3 9h18s-3-2-3-9" />
          <path d="M13.73 21a2 2 0 0 1-3.46 0" />
        </svg>

        {unreadCount > 0 && (
          <span className="absolute top-1 right-1 w-4 h-4 bg-[var(--color-error)] text-white text-[10px] font-bold rounded-full flex items-center justify-center">
            {unreadCount > 9 ? "9+" : unreadCount}
          </span>
        )}
      </button>

      {/* Notification Dropdown */}
      {open && (
        <div className="absolute right-0 mt-2 w-80 bg-[var(--color-surface-raised)] border border-[var(--color-surface-border)] rounded-lg shadow-lg z-50">
          <div className="p-4 border-b border-[var(--color-surface-border)]">
            <h3 className="font-semibold text-[var(--color-text-primary)]">
              Notifications
            </h3>
          </div>

          {notifications.length === 0 ? (
            <div className="p-8 text-center text-[var(--color-text-muted)] text-sm">
              No notifications
            </div>
          ) : (
            <div className="max-h-96 overflow-y-auto divide-y divide-[var(--color-surface-border)]">
              {notifications.map((notif) => (
                <div
                  key={notif.notification_id}
                  className={`p-3 cursor-pointer transition-colors ${
                    notif.is_read
                      ? "bg-[var(--color-surface-raised)]"
                      : "bg-[var(--color-accent)]/5"
                  } hover:bg-[var(--color-surface-overlay)]`}
                  onClick={() =>
                    !notif.is_read &&
                    handleMarkRead(notif.notification_id)
                  }
                >
                  <div className="flex items-start justify-between gap-2">
                    <div className="flex-1 min-w-0">
                      <p className="font-semibold text-[13px] text-[var(--color-text-primary)]">
                        {notif.title}
                      </p>
                      <p className="text-[12px] text-[var(--color-text-secondary)] mt-1">
                        {notif.message}
                      </p>
                      {notif.file_path && (
                        <p className="text-[11px] text-[var(--color-text-muted)] mt-1 font-mono break-all">
                          {notif.file_path}
                        </p>
                      )}
                      <p className="text-[11px] text-[var(--color-text-muted)] mt-2">
                        {new Date(notif.created_at).toLocaleString()}
                      </p>
                    </div>
                    <button
                      onClick={(e) => {
                        e.stopPropagation();
                        handleDismiss(notif.notification_id);
                      }}
                      className="p-1 text-[var(--color-text-muted)] hover:text-[var(--color-text-primary)] flex-shrink-0"
                    >
                      <svg
                        className="w-4 h-4"
                        viewBox="0 0 20 20"
                        fill="currentColor"
                      >
                        <path
                          fillRule="evenodd"
                          d="M4.293 4.293a1 1 0 011.414 0L10 8.586l4.293-4.293a1 1 0 111.414 1.414L11.414 10l4.293 4.293a1 1 0 01-1.414 1.414L10 11.414l-4.293 4.293a1 1 0 01-1.414-1.414L8.586 10 4.293 5.707a1 1 0 010-1.414z"
                          clipRule="evenodd"
                        />
                      </svg>
                    </button>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {/* Backdrop */}
      {open && (
        <div
          className="fixed inset-0 z-40"
          onClick={() => setOpen(false)}
        />
      )}
    </div>
  );
}
