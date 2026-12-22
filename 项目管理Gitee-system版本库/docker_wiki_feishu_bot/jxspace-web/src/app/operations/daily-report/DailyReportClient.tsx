"use client";

import { useState } from "react";

const REPORT_URL = "http://192.168.40.194:9100/daily-report";
const HOME_URL = "http://192.168.40.194:9100/";

export default function DailyReportClient() {
  const [loading, setLoading] = useState(true);
  const [key, setKey] = useState(0);

  const reload = () => {
    setLoading(true);
    setKey(k => k + 1);
  };

  return (
    <div className="flex flex-col" style={{ height: "calc(100vh - 112px)" }}>
      {/* 头部：标题 + 右上角操作按钮 */}
      <div className="flex items-center justify-between pb-4">
        <div>
          <h1 className="text-2xl font-semibold" style={{ color: "var(--text-primary)" }}>
            📊 自动补货系统日报
          </h1>
          <p className="text-sm mt-1" style={{ color: "var(--text-secondary)" }}>
            同步自自动补货系统 · 数据每日更新
          </p>
        </div>
        <div className="flex items-center gap-2">
          <button onClick={reload}
            className="px-4 py-2 rounded-lg text-sm font-medium transition-opacity hover:opacity-90"
            style={{ color: "var(--text-primary)", backgroundColor: "var(--bg-tertiary)" }}>
            🔄 刷新
          </button>
          <button onClick={() => window.open(HOME_URL, "_blank")}
            className="px-4 py-2 rounded-lg text-sm font-medium text-white transition-opacity hover:opacity-90"
            style={{ backgroundColor: "var(--accent-blue)" }}>
            🏠 前往主页
          </button>
        </div>
      </div>

      {/* 内嵌日报页面 */}
      <div className="relative flex-1 min-h-0">
        {loading && (
          <div className="absolute inset-0 z-10 flex items-center justify-center rounded-lg"
            style={{ backgroundColor: "var(--bg-primary)" }}>
            <span className="text-sm" style={{ color: "var(--text-secondary)" }}>⏳ 加载中...</span>
          </div>
        )}
        <iframe
          key={key}
          src={REPORT_URL}
          onLoad={() => setLoading(false)}
          className="w-full h-full border-0 rounded-lg"
          style={{ backgroundColor: "#fff" }}
        />
      </div>
    </div>
  );
}
