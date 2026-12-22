import { redirect } from "next/navigation";

import {
  safeInternalPath,
} from "@/lib/permissions";

export const dynamic = "force-dynamic";

export default async function LoginPage({
  searchParams,
}: {
  searchParams: Promise<Record<string, string | string[] | undefined>>;
}) {
  const params = await searchParams;
  const rawNext = Array.isArray(params.next) ? params.next[0] : params.next;
  const next = safeInternalPath(rawNext);
  redirect(`/api/auth/sso-redirect?path=${encodeURIComponent(next)}`);
}
