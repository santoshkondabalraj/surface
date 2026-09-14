import { create } from "zustand";
import { persist } from "zustand/middleware";

export interface Notification {
  notification_id: string;
  type: string;
  title: string;
  message: string;
  file_path?: string;
  request_id?: string;
  is_read: boolean;
  created_at: string;
}

interface NotificationStore {
  notifications: Notification[];
  unreadCount: number;

  // Actions
  setNotifications: (notifications: Notification[]) => void;
  addNotification: (notification: Notification) => void;
  removeNotification: (notification_id: string) => void;
  markAsRead: (notification_id: string) => void;
  dismissNotification: (notification_id: string) => void;
  setUnreadCount: (count: number) => void;
  clear: () => void;
}

export const useNotificationStore = create<NotificationStore>()(
  persist(
    (set, get) => ({
      notifications: [],
      unreadCount: 0,

      setNotifications: (notifications) =>
        set({ notifications }),

      addNotification: (notification) =>
        set((state) => ({
          notifications: [notification, ...state.notifications],
          unreadCount: state.unreadCount + 1,
        })),

      removeNotification: (notification_id) =>
        set((state) => ({
          notifications: state.notifications.filter(
            (n) => n.notification_id !== notification_id
          ),
        })),

      markAsRead: (notification_id) =>
        set((state) => ({
          notifications: state.notifications.map((n) =>
            n.notification_id === notification_id ? { ...n, is_read: true } : n
          ),
          unreadCount: Math.max(0, state.unreadCount - 1),
        })),

      dismissNotification: (notification_id) =>
        set((state) => ({
          notifications: state.notifications.filter(
            (n) => n.notification_id !== notification_id
          ),
          unreadCount: Math.max(
            0,
            state.unreadCount -
              (state.notifications.find((n) => n.notification_id === notification_id)
                ?.is_read
                ? 0
                : 1)
          ),
        })),

      setUnreadCount: (count) => set({ unreadCount: count }),

      clear: () => set({ notifications: [], unreadCount: 0 }),
    }),
    {
      name: "notification-store",
    }
  )
);
