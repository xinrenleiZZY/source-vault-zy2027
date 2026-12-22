import { cookies } from "next/headers";
import { redirect } from "next/navigation";

import LoginClient from "@/app/login/LoginClient";
import {
  safeInternalPath,
} from "@/lib/permissions";
import { SUPPRESSED_COOKIE } from "@/lib/portal-sso";

export const dynamic = "force-dynamic";

export default async function LoginPage({
  searchParams,
}: {
  searchParams: Promise<Record<string, string | string[] | undefined>>;
}) {
  const params = await searchParams;
  const cookieStore = await cookies();
  const rawNext = Array.isArray(params.next) ? params.next[0] : params.next;
  const next = safeInternalPath(rawNext);
  const error = Array.isArray(params.error) ? params.error[0] : params.error;
  const suppressed = cookieStore.get(SUPPRESSED_COOKIE)?.value === "1";
  const manual = params.manual === "1";

  if (!suppressed && !manual) {
    redirect(`/api/auth/sso-redirect?path=${encodeURIComponent(next)}`);
  }

  return <LoginClient nextPath={next} error={error || null} />;
}
