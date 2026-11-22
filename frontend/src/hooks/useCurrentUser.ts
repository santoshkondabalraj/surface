"use client";

import { useEffect, useState } from "react";

export interface CurrentUser {
  authEnabled: boolean;
  username?: string;
  name?: string;
  roles?: string[];
  // Tool names from the user's "tool:<name>" roles
  tools?: string[];
  // "tool:*": every tool, and approving code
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

// A page is shown when the user's role has at least one of the tools it needs.
// Pages are only hidden when auth is on; with AUTH_ENABLED=false everything is shown.
export function hasAnyTool(user: CurrentUser | null, tools: string[]): boolean {
  if (!user) return false;
  if (!user.authEnabled || user.isAdmin) return true;
  return tools.some((tool) => user.tools?.includes(tool));
}
