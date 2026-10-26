"use client";

import { useEffect, useState } from "react";

export interface CurrentUser {
  authEnabled: boolean;
  username?: string;
  name?: string;
  roles?: string[];
  screens?: string[];
  actions?: string[];
  isAdmin?: boolean;
  accountUrl?: string;
}

// Logged-in user from /api/auth/me; null while loading or if the request fails
export function useCurrentUser(): CurrentUser | null {
  const [user, setUser] = useState<CurrentUser | null>(null);

  useEffect(() => {
    fetch("/api/auth/me")
      .then((res) => (res.ok ? res.json() : null))
      .then(setUser)
      .catch(() => setUser(null));
  }, []);

  return user;
}

// Screens are only hidden when auth is on; with AUTH_ENABLED=false everything is shown
export function canOpenScreen(user: CurrentUser | null, screen: string): boolean {
  if (!user) return false;
  if (!user.authEnabled || user.isAdmin) return true;
  return user.screens?.includes(screen) ?? false;
}
