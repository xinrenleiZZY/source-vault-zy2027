"use client";

import { useCallback, useState } from "react";

export default function ResendButton() {
  const [status, setStatus] = useState<"idle" | "sending" | "ok" | "error">("idle");
  const [message, setMessage] = useState("");

  const handleClick = useCallback(async (e: React.MouseEvent) => {
    e.preventDefault();
    setStatus("sending");
    setMessage("");
    try {
      const res = await fetch("/api/monitor/resend", { method: "POST" });
      const data = await res.json();
      if (res.ok) {
        setStatus("ok");
        setMessage("✅ 已发送");
        setTimeout(() => { setStatus("idle"); setMessage(""); }, 3000);
      } else {
        setStatus("error");
        setMessage(`❌ ${data.message || "失败"}`);
        setTimeout(() => { setStatus("idle"); setMessage(""); }, 5000);
      }
    } catch {
      setStatus("error");
      setMessage("❌ 网络错误");
      setTimeout(() => { setStatus("idle"); setMessage(""); }, 3000);
    }
  }, []);

  return (
    <button
      onClick={handleClick}
      disabled={status === "sending"}
      className="flex items-center gap-1.5 px-4 py-2 rounded-lg text-sm font-medium text-white transition-opacity disabled:opacity-50"
      style={{
        backgroundColor: status === "ok" ? "var(--accent-green)" : status === "error" ? "var(--accent-red)" : "var(--accent-orange)",
      }}
    >
      {status === "idle" && "📤 重新发送到用户"}
      {status === "sending" && "⏳ 发送中..."}
      {status === "ok" && "✅ 已发送"}
      {status === "error" && message}
    </button>
  );
}
