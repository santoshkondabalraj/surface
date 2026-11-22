import { NextResponse, type NextRequest } from "next/server";
import { appUrl, endKeycloakSession } from "@/lib/auth/keycloak";
import { forgetTokens } from "@/lib/auth/session";
import { SESSION_COOKIE, readSession } from "@/lib/auth/session-cookie";

// Ends the Keycloak session and clears the local one; the next page load shows the login page
export async function GET(request: NextRequest) {
  const session = readSession(request.cookies.get(SESSION_COOKIE)?.value);
  if (session) {
    forgetTokens(session.sub);
    await endKeycloakSession(session.refreshToken);
  }

  const response = NextResponse.redirect(new URL("/", appUrl(request)));
  response.cookies.set(SESSION_COOKIE, "", { path: "/", maxAge: 0 });
  return response;
}
