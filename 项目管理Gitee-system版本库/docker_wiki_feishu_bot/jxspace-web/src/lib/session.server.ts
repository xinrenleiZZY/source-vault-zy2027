import "server-only";

import { cookies } from "next/headers";

import {
  IDENTITY_COOKIE,
  readSessionCookieValue,
  SESSION_COOKIE,
  type SessionUser,
} from "@/lib/portal-sso";

export interface ServerSession {
  token: string;
  user: SessionUser;
}

export async function getServerSession(): Promise<ServerSession | null> {
  const cookieStore = await cookies();
  return readSessionCookieValue(cookieStore.get(SESSION_COOKIE)?.value, {
    identityToken: cookieStore.get(IDENTITY_COOKIE)?.value,
    verifyIdentityToken: true,
  });
}
