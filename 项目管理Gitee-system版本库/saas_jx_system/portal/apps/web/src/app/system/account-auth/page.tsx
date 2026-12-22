"use client";

import { useEffect } from "react";
import { useRouter } from "next/navigation";
import { Loader2 } from "lucide-react";

export default function AccountAuthRedirectPage() {
  const router = useRouter();

  useEffect(() => {
    router.replace("/approval/initiated");
  }, [router]);

  return (
    <div className="panel p-10 text-center" style={{ color: "var(--text-muted)" }}>
      <Loader2 className="w-5 h-5 inline mr-2 animate-spin" />
      账户认证已迁移到审批中心…
    </div>
  );
}
