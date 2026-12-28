"use client";

import { useEffect, useState } from "react";

export default function ExampleAlertPage() {
  const [message, setMessage] = useState("等待测试...");

  async function test() {
    const response = await fetch("/api/example-alert/hello", { cache: "no-store" });
    const payload = await response.json();
    setMessage(response.ok ? payload.message : payload.detail || `HTTP ${response.status}`);
  }

  useEffect(() => {
    test();
  }, []);

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold" style={{ color: "var(--text-primary)" }}>
          🧪 示例任务模块
        </h1>
        <p className="text-sm mt-1" style={{ color: "var(--text-secondary)" }}>
          原生 JXSpace 页面示例，不使用 iframe
        </p>
      </div>
      <section className="jxspace-card">
        <p className="text-sm" style={{ color: "var(--text-primary)" }}>{message}</p>
        <button
          onClick={test}
          className="mt-4 px-4 py-2 rounded-lg text-sm text-white"
          style={{ backgroundColor: "var(--accent-blue)" }}
        >
          测试平台代理
        </button>
      </section>
    </div>
  );
}
