import { keycloakConfig } from "@/lib/auth/keycloak";
import { getPermissions, getSession } from "@/lib/auth/session";
import { isAuthEnabled } from "@/lib/auth/session-cookie";

// Logged-in user for the UI: name, roles, screens and actions they may use, link to change password
export async function GET() {
  if (!isAuthEnabled()) {
    return Response.json({ authEnabled: false });
  }
  const session = await getSession();
  if (!session) {
    return Response.json({ error: "Not logged in" }, { status: 401 });
  }
  try {
    const permissions = await getPermissions(session);
    return Response.json({
      authEnabled: true,
      username: session.username,
      name: session.name,
      roles: session.roles,
      ...permissions,
      accountUrl: keycloakConfig().accountUrl,
    });
  } catch {
    return Response.json({ error: "Session expired" }, { status: 401 });
  }
}
