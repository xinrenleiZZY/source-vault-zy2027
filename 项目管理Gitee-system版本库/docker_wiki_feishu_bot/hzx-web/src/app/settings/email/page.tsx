"use client";

import { useCallback, useState } from "react";

export default function EmailFeedbackPage() {
  const [to, setTo] = useState("2787326121@qq.com");
  const [subject, setSubject] = useState("");
  const [body, setBody] = useState("");
  const [sending, setSending] = useState(false);
  const [result, setResult] = useState<{ ok: boolean; msg: string } | null>(null);

  const send = useCallback(async () => {
    if (!body.trim()) {
      setResult({ ok: false, msg: "请填写反馈内容" });
      return;
    }
    setSending(true);
    setResult(null);
    try {
      const res = await fetch("/api/email/send", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ to_addr: to, subject, body }),
      });
      const data = await res.json();
      setResult({ ok: res.ok, msg: data.message || (res.ok ? "发送成功" : "发送失败") });
      if (res.ok) {
        setSubject("");
        setBody("");
      }
    } catch {
      setResult({ ok: false, msg: "网络错误" });
    } finally {
      setSending(false);
    }
  }, [to, subject, body]);

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold" style={{ color: "var(--text-primary)" }}>
          ✉️ 邮箱反馈
        </h1>
        <p className="text-sm mt-1" style={{ color: "var(--text-secondary)" }}>
          发送邮件反馈问题或建议
        </p>
      </div>

      {result && (
        <div
          className="rounded-lg px-4 py-2 text-sm"
          style={{
            backgroundColor: result.ok
              ? "rgba(63,185,80,0.15)"
              : "rgba(248,81,73,0.15)",
            color: result.ok ? "var(--accent-green)" : "var(--accent-red)",
          }}
        >
          {result.msg}
        </div>
      )}

      <div
        className="rounded-xl p-6"
        style={{
          backgroundColor: "var(--card-bg)",
          border: "1px solid var(--border-color)",
          boxShadow: "var(--card-shadow)",
        }}
      >
        <div className="space-y-4">
          <div>
            <label className="block text-sm mb-1" style={{ color: "var(--text-secondary)" }}>
              收件人
            </label>
            <input
              type="email"
              value={to}
              onChange={(e) => setTo(e.target.value)}
              className="w-full px-3 py-2 rounded-lg text-sm outline-none"
              style={{
                backgroundColor: "var(--bg-secondary)",
                border: "1px solid var(--border-color)",
                color: "var(--text-primary)",
              }}
            />
          </div>
          <div>
            <label className="block text-sm mb-1" style={{ color: "var(--text-secondary)" }}>
              主题
            </label>
            <input
              type="text"
              value={subject}
              onChange={(e) => setSubject(e.target.value)}
              className="w-full px-3 py-2 rounded-lg text-sm outline-none"
              style={{
                backgroundColor: "var(--bg-secondary)",
                border: "1px solid var(--border-color)",
                color: "var(--text-primary)",
              }}
              placeholder="反馈主题（可选）"
            />
          </div>
          <div>
            <label className="block text-sm mb-1" style={{ color: "var(--text-secondary)" }}>
              内容
            </label>
            <textarea
              value={body}
              onChange={(e) => setBody(e.target.value)}
              rows={6}
              className="w-full px-3 py-2 rounded-lg text-sm outline-none resize-y"
              style={{
                backgroundColor: "var(--bg-secondary)",
                border: "1px solid var(--border-color)",
                color: "var(--text-primary)",
              }}
              placeholder="请描述您的问题或建议..."
            />
          </div>
          <button
            onClick={send}
            disabled={sending}
            className="px-6 py-2 rounded-lg text-sm font-medium text-white transition-opacity disabled:opacity-50"
            style={{ backgroundColor: "var(--accent-blue)" }}
          >
            {sending ? "发送中..." : "发送反馈"}
          </button>
        </div>
      </div>

      {/* Email config info */}
      <div
        className="rounded-xl p-6 text-sm"
        style={{
          backgroundColor: "var(--card-bg)",
          border: "1px solid var(--border-color)",
          boxShadow: "var(--card-shadow)",
        }}
      >
        <h2 className="font-semibold mb-3" style={{ color: "var(--text-primary)" }}>
          邮箱配置
        </h2>
        <dl className="space-y-1 text-xs" style={{ color: "var(--text-secondary)" }}>
          <dd>服务器: smtp.qq.com (TLS: 587)</dd>
          <dd>发件人: 2787326121@qq.com</dd>
        </dl>
      </div>
    </div>
  );
}
