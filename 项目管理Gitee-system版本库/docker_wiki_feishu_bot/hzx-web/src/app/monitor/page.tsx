import { Suspense } from "react";
import { getMonitorProducts, getMonitorGroups } from "@/lib/api";
import MonitorControl from "@/components/MonitorControl";
import MessageFlowClient from "@/components/MessageFlowClient";
import ResendButton from "@/components/ResendButton";
import DetailedLogPanel from "@/components/DetailedLogPanel";

// ── 群状态卡片 ──
async function GroupStatusCards() {
  const data = await getMonitorGroups().catch(() => null);
  if (!data || data.groups.length === 0) {
    return <p className="text-sm" style={{ color: "var(--text-tertiary)" }}>暂无群监控数据</p>;
  }

  return (
    <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
      {data.groups.map((g) => (
        <div
          key={g.chat_id}
          className="rounded-xl p-4"
          style={{
            backgroundColor: "var(--card-bg)",
            border: "1px solid var(--border-color)",
            boxShadow: "var(--card-shadow)",
          }}
        >
          <div className="flex items-center justify-between mb-3">
            <h3 className="text-sm font-semibold" style={{ color: "var(--text-primary)" }}>
              💬 {g.name}
            </h3>
            {g.message_count > 0 ? (
              <span className="text-xs px-2 py-0.5 rounded-full" style={{ backgroundColor: "rgba(63,185,80,0.15)", color: "var(--accent-green)" }}>
                监控中
              </span>
            ) : (
              <span className="text-xs px-2 py-0.5 rounded-full" style={{ backgroundColor: "var(--bg-tertiary)", color: "var(--text-tertiary)" }}>
                等待消息
              </span>
            )}
          </div>
          <div className="grid grid-cols-3 gap-2 text-center">
            <div>
              <p className="text-lg font-semibold" style={{ color: "var(--accent-blue)" }}>{g.message_count}</p>
              <p className="text-xs" style={{ color: "var(--text-secondary)" }}>消息数</p>
            </div>
            <div>
              <p className="text-lg font-semibold" style={{ color: "var(--accent-green)" }}>{g.product_count}</p>
              <p className="text-xs" style={{ color: "var(--text-secondary)" }}>品名数</p>
            </div>
            <div>
              <p className="text-xs truncate" style={{ color: "var(--text-tertiary)" }}>
                {g.last_activity ? g.last_activity.split(" ")[1] : "-"}
              </p>
              <p className="text-xs" style={{ color: "var(--text-secondary)" }}>最近活动</p>
            </div>
          </div>
        </div>
      ))}
    </div>
  );
}

// ── 产品记录表（RSC） ──
async function ProductTable() {
  const data = await getMonitorProducts().catch(() => null);
  if (!data || data.products.length === 0) {
    return (
      <p className="text-sm py-4 text-center" style={{ color: "var(--text-tertiary)" }}>
        暂无产品记录
      </p>
    );
  }

  const displayProducts = data.products.slice(0, 30);

  return (
    <div className="overflow-x-auto">
      <table className="w-full text-sm">
        <thead>
          <tr style={{ backgroundColor: "var(--bg-secondary)" }}>
            <th className="text-left px-3 py-2 font-medium text-xs" style={{ color: "var(--text-secondary)" }}>SKU</th>
            <th className="text-left px-3 py-2 font-medium text-xs" style={{ color: "var(--text-secondary)" }}>品名</th>
            <th className="text-left px-3 py-2 font-medium text-xs" style={{ color: "var(--text-secondary)" }}>类型</th>
            <th className="text-right px-3 py-2 font-medium text-xs" style={{ color: "var(--text-secondary)" }}>单位加工费</th>
          </tr>
        </thead>
        <tbody>
          {displayProducts.map((p, i) => (
            <tr
              key={p.sku || i}
              className="border-t text-xs [&:hover]:bg-[var(--hover-bg)]"
              style={{ borderColor: "var(--border-color)" }}
            >
              <td className="px-3 py-2 font-mono" style={{ color: "var(--accent-blue)" }}>{p.sku}</td>
              <td className="px-3 py-2 max-w-48 truncate" style={{ color: "var(--text-primary)" }} title={p.name}>{p.name}</td>
              <td className="px-3 py-2">
                <span
                  className="px-1.5 py-0.5 rounded text-xs"
                  style={{
                    backgroundColor: p.product_type === "组合产品" ? "rgba(210,153,34,0.15)" : "rgba(88,166,255,0.15)",
                    color: p.product_type === "组合产品" ? "var(--accent-orange)" : "var(--accent-blue)",
                  }}
                >
                  {p.product_type}
                </span>
              </td>
              <td className="px-3 py-2 text-right font-medium" style={{ color: "var(--text-primary)" }}>
                {p.unit_price}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      {data.products.length > 30 && (
        <p className="text-xs text-center py-2" style={{ color: "var(--text-tertiary)" }}>
          仅显示前 30 条，共 {data.products.length} 条
        </p>
      )}
    </div>
  );
}

function CardFallback() {
  return (
    <div className="animate-pulse p-4">
      <div className="h-4 bg-gray-300 dark:bg-gray-700 rounded w-2/3 mb-3" />
      <div className="h-8 bg-gray-300 dark:bg-gray-700 rounded w-1/2" />
    </div>
  );
}

// ── 页面 ──
export default function MonitorPage() {
  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-semibold" style={{ color: "var(--text-primary)" }}>
            📡 群监控
          </h1>
          <p className="text-sm mt-1" style={{ color: "var(--text-secondary)" }}>
            实时监控飞书群消息 · 自动查领星SKU · 更新云文档
          </p>
        </div>
        <ResendButton />
      </div>

      {/* 守护进程控制 */}
      <MonitorControl />

      {/* 流程图 */}
      <div
        className="rounded-xl p-4 flex items-center justify-between text-xs flex-wrap gap-2"
        style={{
          backgroundColor: "var(--card-bg)",
          border: "1px solid var(--border-color)",
          boxShadow: "var(--card-shadow)",
        }}
      >
        {[
          { step: "1", label: "群消息监听", desc: "@机器人 + 记录品名：" },
          { step: "2", label: "解析品名", desc: "提取产品名和价格" },
          { step: "3", label: "领星查 SKU", desc: "自动匹配产品" },
          { step: "4", label: "合并数据", desc: "更新已有/追加新行" },
          { step: "5", label: "写入云文档", desc: "飞书电子表格同步" },
        ].map((s, i) => (
          <div key={s.step} className="flex items-center gap-2">
            <div
              className="w-6 h-6 rounded-full flex items-center justify-center text-xs font-bold"
              style={{ backgroundColor: "var(--accent-blue)", color: "#fff" }}
            >
              {s.step}
            </div>
            <div>
              <p className="font-medium" style={{ color: "var(--text-primary)" }}>{s.label}</p>
              <p style={{ color: "var(--text-tertiary)" }}>{s.desc}</p>
            </div>
            {i < 4 && <span className="text-lg px-1" style={{ color: "var(--text-tertiary)" }}>→</span>}
          </div>
        ))}
      </div>

      {/* 群状态 */}
      <Suspense fallback={<div className="text-sm" style={{ color: "var(--text-tertiary)" }}>加载群状态...</div>}>
        <GroupStatusCards />
      </Suspense>

      {/* 消息流 + 产品表 */}
      <div className="grid grid-cols-1 lg:grid-cols-5 gap-6">
        {/* 消息流 - 占 3 列 */}
        <div
          className="lg:col-span-3 rounded-xl p-4 flex flex-col"
          style={{
            backgroundColor: "var(--card-bg)",
            border: "1px solid var(--border-color)",
            boxShadow: "var(--card-shadow)",
          }}
        >
          <div className="flex items-center justify-between mb-4 shrink-0">
            <h2 className="text-sm font-semibold" style={{ color: "var(--text-primary)" }}>
              📨 消息处理流
            </h2>
            <span className="text-xs" style={{ color: "var(--text-tertiary)" }}>
              每 60 秒自动刷新
            </span>
          </div>
          <div className="overflow-y-auto min-h-0" style={{ maxHeight: "700px" }}>
            <MessageFlowClient />
          </div>
        </div>

        {/* 产品记录 - 占 2 列 */}
        <div
          className="lg:col-span-2 rounded-xl p-4 flex flex-col"
          style={{
            backgroundColor: "var(--card-bg)",
            border: "1px solid var(--border-color)",
            boxShadow: "var(--card-shadow)",
          }}
        >
          <div className="flex items-center justify-between mb-4 shrink-0">
            <h2 className="text-sm font-semibold" style={{ color: "var(--text-primary)" }}>
              📦 产品记录
            </h2>
            <a
              href="/api/monitor/download"
              className="flex items-center gap-1 px-3 py-1.5 rounded-lg text-xs font-medium text-white transition-opacity hover:opacity-90"
              style={{ backgroundColor: "var(--accent-blue)" }}
            >
              ⬇ 下载云文档
            </a>
          </div>
          <div className="overflow-y-auto min-h-0" style={{ maxHeight: "700px" }}>
            <Suspense fallback={<CardFallback />}>
              <ProductTable />
            </Suspense>
          </div>
        </div>
      </div>

      {/* 详细运行日志 */}
      <DetailedLogPanel />
    </div>
  );
}
