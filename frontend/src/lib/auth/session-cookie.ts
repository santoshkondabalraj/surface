// Encrypted session cookie. Kept free of next/headers so proxy.ts can import it.
import { createCipheriv, createDecipheriv, createHash, randomBytes } from "node:crypto";

export const SESSION_COOKIE = "orbiter_session";
export const LOGIN_COOKIE = "orbiter_login";

export interface Session {
  sub: string;
  username: string;
  name: string;
  // Realm roles, for display only; the MCP server enforces tool access from the access token
  roles: string[];
  refreshToken: string;
  // When the Keycloak session (refresh token) expires, in ms
  expiresAt: number;
}

function sessionKey(): Buffer {
  const secret = process.env.AUTH_SECRET;
  if (!secret || secret.length < 32) {
    throw new Error("Set AUTH_SECRET (at least 32 random characters) in .env");
  }
  return createHash("sha256").update(secret).digest();
}

// AES-256-GCM: base64url(iv | auth tag | ciphertext)
export function seal(data: unknown): string {
  const iv = randomBytes(12);
  const cipher = createCipheriv("aes-256-gcm", sessionKey(), iv);
  const body = Buffer.concat([cipher.update(JSON.stringify(data), "utf8"), cipher.final()]);
  return Buffer.concat([iv, cipher.getAuthTag(), body]).toString("base64url");
}

export function unseal<T>(value: string | undefined): T | null {
  if (!value) return null;
  const key = sessionKey();
  try {
    const raw = Buffer.from(value, "base64url");
    const decipher = createDecipheriv("aes-256-gcm", key, raw.subarray(0, 12));
    decipher.setAuthTag(raw.subarray(12, 28));
    const plain = Buffer.concat([decipher.update(raw.subarray(28)), decipher.final()]);
    return JSON.parse(plain.toString("utf8")) as T;
  } catch {
    // Tampered, or sealed with a different AUTH_SECRET
    return null;
  }
}

export function readSession(value: string | undefined): Session | null {
  const session = unseal<Session>(value);
  return session && session.expiresAt > Date.now() ? session : null;
}

export function isAuthEnabled(): boolean {
  return process.env.AUTH_ENABLED !== "false";
}
