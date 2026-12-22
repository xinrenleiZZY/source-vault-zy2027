"use client";

import { useEffect, useState } from "react";
import {
  Bot,
  ChevronLeft,
  ChevronRight,
  Loader2,
  RefreshCw,
  Search,
  ShieldCheck,
} from "lucide-react";

import { api, HttpError } from "@/lib/api";
import { formatDateTime, PORTAL_TIME_ZONE } from "@/lib/types";

interface BotTool {
  category: string;
  tool: string;
  detail?: string | null;
}

interface BotAuditItem {
  id: number;
  created_at: string;
  source: string;
  actor: {
    type: string;
    name: string | null;
    ref: string;
    id?: string;
    account_matched: boolean;
    portal_user_id: number | null;
    portal_username: string | null;
    portal_display_name: string | null;
  };
  bot: {
    name: string | null;
    app_id: string | null;
  };
  session: {
    chat_id: string | null;
    message_id: string | null;
  };
  query_hash: string;
  answer_mode: string | null;
  tools: BotTool[];
  replenishment_used: boolean;
  replenishment_asins: string[];
  image_count: number;
  status: string;
  duration_ms: number | null;
}

interface BotAuditResponse {
  start_date: string;
  end_date: string;
  timezone: string;
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
  items: BotAuditItem[];
}

const SOURCE_LABELS: Record<string, string> = {
  web: "网页",
  feishu: "飞书",
  api: "API",
};

const CATEGORY_LABELS: Record<string, string> = {
  replenishment: "补货系统侧",
  profit: "经营利润",
  lingxing_api: "领星 API",
  portal: "门户检索",
  monitor: "监控系统",
  knowledge: "飞书知识库",
  other: "其他工具",
};

const STATUS_LABELS: Record<string, string> = {
  success: "成功",
  failed: "失败",
  cancelled: "已取消",
};

function durationText(value: number | null): string {
  if (value == null) return "—";
  if (value < 1000) return `${value} ms`;
  return `${(value / 1000).toFixed(1)} s`;
}

export default function BotAuditPanel({
  embedded = false,
}: {
  embedded?: boolean;
}) {
  const [days, setDays] = useState("30");
  const [source, setSource] = useState("");
  const [category, setCategory] = useState("");
  const [status, setStatus] = useState("");
  const [replenishment, setReplenishment] = useState("");
  const [tool, setTool] = useState("");
  const [query, setQuery] = useState("");
  const [appliedQuery, setAppliedQuery] = useState("");
  const [includeIds, setIncludeIds] = useState(false);
  const [page, setPage] = useState(1);
  const [data, setData] = useState<BotAuditResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = async () => {
    setLoading(true);
    setError(null);
    const params = new URLSearchParams({
      days,
      page: String(page),
      page_size: "50",
    });
    if (source) params.set("source", source);
    if (category) params.set("category", category);
    if (status) params.set("status", status);
    if (replenishment) params.set("replenishment", replenishment);
    if (tool.trim()) params.set("tool", tool.trim());
    if (appliedQuery) params.set("q", appliedQuery);
    if (includeIds) params.set("include_ids", "true");
    try {
      setData(
        await api.get<BotAuditResponse>(
          `/api/analytics/xiaohui-usage/events?${params.toString()}`
        )
      );
    } catch (e) {
      setError(e instanceof HttpError ? e.message : "Bot 审计记录加载失败");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [
    days,
    source,
    category,
    status,
    replenishment,
    tool,
    appliedQuery,
    includeIds,
    page,
  ]);

  const submitSearch = () => {
    setPage(1);
    setAppliedQuery(query.trim());
  };

  return (
    <div className="space-y-5 animate-fade-in">
      <div className="flex flex-col lg:flex-row lg:items-end lg:justify-between gap-3">
        <div>
          {embedded ? (
            <div
              className="flex items-center gap-2 text-sm font-semibold"
              style={{ color: "var(--text-primary)" }}
            >
              <Bot className="w-4 h-4" style={{ color: "var(--accent-primary)" }} />
              小汇 Bot 调用明细
            </div>
          ) : (
            <h1 className="page-title">Bot审计</h1>
          )}
          <div className="page-subtitle">
            查看网页、飞书私聊和群聊的小汇请求；不展示问题和回答正文。
          </div>
        </div>
        <button
          type="button"
          className="btn-ghost"
          onClick={() => void load()}
          disabled={loading}
        >
          {loading ? (
            <Loader2 className="w-4 h-4 animate-spin" />
          ) : (
            <RefreshCw className="w-4 h-4" />
          )}
          刷新
        </button>
      </div>

      <div className="panel hud p-4">
        <div className="grid md:grid-cols-2 xl:grid-cols-6 gap-3">
          <label className="text-xs space-y-1.5" style={{ color: "var(--text-muted)" }}>
            <span>时间范围</span>
            <select
              className="select w-full"
              value={days}
              onChange={(event) => {
                setDays(event.target.value);
                setPage(1);
              }}
            >
              <option value="7">最近 7 天</option>
              <option value="30">最近 30 天</option>
              <option value="90">最近 90 天</option>
              <option value="180">最近 180 天</option>
            </select>
          </label>
          <label className="text-xs space-y-1.5" style={{ color: "var(--text-muted)" }}>
            <span>来源</span>
            <select
              className="select w-full"
              value={source}
              onChange={(event) => {
                setSource(event.target.value);
                setPage(1);
              }}
            >
              <option value="">全部来源</option>
              <option value="web">网页</option>
              <option value="feishu">飞书</option>
              <option value="api">API</option>
            </select>
          </label>
          <label className="text-xs space-y-1.5" style={{ color: "var(--text-muted)" }}>
            <span>业务分类</span>
            <select
              className="select w-full"
              value={category}
              onChange={(event) => {
                setCategory(event.target.value);
                setPage(1);
              }}
            >
              <option value="">全部分类</option>
              <option value="replenishment">补货系统侧</option>
              <option value="profit">经营利润</option>
              <option value="lingxing_api">领星 API</option>
              <option value="portal">门户检索</option>
              <option value="monitor">监控系统</option>
              <option value="knowledge">飞书知识库</option>
              <option value="other">其他工具</option>
            </select>
          </label>
          <label className="text-xs space-y-1.5" style={{ color: "var(--text-muted)" }}>
            <span>补货侧</span>
            <select
              className="select w-full"
              value={replenishment}
              onChange={(event) => {
                setReplenishment(event.target.value);
                setPage(1);
              }}
            >
              <option value="">不限</option>
              <option value="true">仅补货系统侧</option>
              <option value="false">非补货系统侧</option>
            </select>
          </label>
          <label className="text-xs space-y-1.5" style={{ color: "var(--text-muted)" }}>
            <span>状态</span>
            <select
              className="select w-full"
              value={status}
              onChange={(event) => {
                setStatus(event.target.value);
                setPage(1);
              }}
            >
              <option value="">全部状态</option>
              <option value="success">成功</option>
              <option value="failed">失败</option>
              <option value="cancelled">已取消</option>
            </select>
          </label>
          <label className="text-xs space-y-1.5" style={{ color: "var(--text-muted)" }}>
            <span>工具 / 子接口</span>
            <input
              className="input w-full"
              value={tool}
              onChange={(event) => {
                setTool(event.target.value);
                setPage(1);
              }}
              placeholder="query_profit / calc_detail"
            />
          </label>
        </div>
        <div className="flex flex-col lg:flex-row lg:items-center gap-3 mt-3">
          <div className="relative flex-1 max-w-xl">
            <Search
              className="w-4 h-4 absolute left-3 top-1/2 -translate-y-1/2"
              style={{ color: "var(--text-muted)" }}
            />
            <input
              className="input w-full pl-9"
              value={query}
              onChange={(event) => setQuery(event.target.value)}
              onKeyDown={(event) => {
                if (event.key === "Enter") submitSearch();
              }}
              placeholder="搜索人员、门户用户名、身份标识或机器人"
            />
          </div>
          <button type="button" className="btn-primary" onClick={submitSearch}>
            <Search className="w-4 h-4" />
            查询
          </button>
          <label
            className="flex items-center gap-2 text-xs cursor-pointer"
            style={{ color: "var(--text-secondary)" }}
          >
            <input
              type="checkbox"
              checked={includeIds}
              onChange={(event) => {
                setIncludeIds(event.target.checked);
                setPage(1);
              }}
            />
            显示完整内部标识
          </label>
        </div>
      </div>

      {error && (
        <div
          className="panel p-4 text-sm"
          style={{
            borderColor: "color-mix(in srgb, var(--accent-danger) 40%, transparent)",
            color: "var(--accent-danger)",
          }}
        >
          {error}
        </div>
      )}

      <div className="panel hud overflow-hidden">
        <div
          className="flex items-center justify-between gap-3 px-4 py-3 border-b"
          style={{ borderColor: "var(--border-color)" }}
        >
          <div
            className="flex items-center gap-2 text-sm font-medium"
            style={{ color: "var(--text-primary)" }}
          >
            <ShieldCheck
              className="w-4 h-4"
              style={{ color: "var(--accent-primary)" }}
            />
            Bot 调用审计
          </div>
          <span className="text-xs" style={{ color: "var(--text-muted)" }}>
            共 {data?.total || 0} 条 · 时区 {data?.timezone || PORTAL_TIME_ZONE}
          </span>
        </div>
        <div className="overflow-x-auto">
          <table className="table">
            <thead>
              <tr>
                <th style={{ width: 155 }}>时间</th>
                <th style={{ width: 70 }}>来源</th>
                <th style={{ width: 210 }}>使用人 / 飞书身份</th>
                <th style={{ width: 170 }}>门户账户</th>
                <th style={{ width: 150 }}>机器人 / 会话</th>
                <th>分类 / 工具</th>
                <th style={{ width: 120 }}>补货侧</th>
                <th style={{ width: 105 }}>结果</th>
              </tr>
            </thead>
            <tbody>
              {loading && (
                <tr>
                  <td
                    colSpan={8}
                    className="py-12 text-center"
                    style={{ color: "var(--text-muted)" }}
                  >
                    <Loader2 className="w-5 h-5 inline mr-2 animate-spin" />
                    正在加载 Bot 审计记录…
                  </td>
                </tr>
              )}
              {!loading && !error && data?.items.length === 0 && (
                <tr>
                  <td
                    colSpan={8}
                    className="py-12 text-center"
                    style={{ color: "var(--text-muted)" }}
                  >
                    <Bot className="w-8 h-8 mx-auto mb-2 opacity-50" />
                    当前筛选条件下暂无小汇调用记录
                  </td>
                </tr>
              )}
              {!loading &&
                !error &&
                data?.items.map((item) => (
                  <tr key={item.id}>
                    <td
                      className="whitespace-nowrap font-mono text-xs"
                      style={{ color: "var(--text-muted)" }}
                    >
                      {formatDateTime(item.created_at, { seconds: true })}
                    </td>
                    <td>
                      <span className="badge primary">
                        {SOURCE_LABELS[item.source] || item.source}
                      </span>
                    </td>
                    <td>
                      <div
                        className="font-medium"
                        style={{ color: "var(--text-primary)" }}
                      >
                        {item.actor.name ||
                          (item.source === "feishu"
                            ? "飞书用户（姓名未解析）"
                            : "未命名用户")}
                      </div>
                      <div
                        className="text-[10px] mt-0.5 font-mono"
                        style={{ color: "var(--text-muted)" }}
                      >
                        {item.actor.id || item.actor.ref}
                      </div>
                    </td>
                    <td>
                      {item.actor.account_matched ? (
                        <>
                          <div
                            className="text-xs font-medium"
                            style={{ color: "var(--accent-green)" }}
                          >
                            {item.actor.portal_username || "已匹配"}
                          </div>
                          {item.actor.portal_display_name
                            && item.actor.portal_display_name
                              !== item.actor.portal_username && (
                            <div
                              className="text-[10px] mt-0.5"
                              style={{ color: "var(--text-muted)" }}
                            >
                              {item.actor.portal_display_name}
                            </div>
                          )}
                        </>
                      ) : (
                        <span
                          className="text-[11px]"
                          style={{ color: "var(--text-muted)" }}
                        >
                          未绑定门户账户
                        </span>
                      )}
                    </td>
                    <td>
                      <div className="text-xs">
                        {item.bot.name || "—"}
                      </div>
                      {item.bot.app_id && (
                        <div
                          className="text-[10px] mt-0.5 font-mono"
                          style={{ color: "var(--text-muted)" }}
                        >
                          {item.bot.app_id}
                        </div>
                      )}
                      {item.session.chat_id && (
                        <div
                          className="text-[10px] mt-0.5 font-mono break-all"
                          style={{ color: "var(--text-muted)" }}
                        >
                          {item.session.chat_id}
                        </div>
                      )}
                    </td>
                    <td>
                      <div className="flex flex-wrap gap-1.5">
                        {item.tools.length === 0 ? (
                          <span
                            className="text-xs"
                            style={{ color: "var(--text-muted)" }}
                          >
                            未调用工具
                          </span>
                        ) : (
                          item.tools.map((toolItem, index) => (
                            <span
                              className="badge"
                              key={`${toolItem.category}-${toolItem.tool}-${index}`}
                              title={`${toolItem.tool}${toolItem.detail ? ` · ${toolItem.detail}` : ""}`}
                            >
                              {CATEGORY_LABELS[toolItem.category] ||
                                toolItem.category}
                              {" · "}
                              {toolItem.detail || toolItem.tool}
                            </span>
                          ))
                        )}
                      </div>
                      {item.replenishment_asins.length > 0 && (
                        <div
                          className="text-[10px] mt-1 font-mono"
                          style={{ color: "var(--text-muted)" }}
                        >
                          ASIN：{item.replenishment_asins.join("、")}
                        </div>
                      )}
                    </td>
                    <td>
                      <span
                        className={`badge ${item.replenishment_used ? "success" : ""}`}
                      >
                        {item.replenishment_used ? "是" : "否"}
                      </span>
                    </td>
                    <td>
                      <span
                        className={`badge ${
                          item.status === "success"
                            ? "success"
                            : item.status === "failed"
                              ? "danger"
                              : "warn"
                        }`}
                      >
                        {STATUS_LABELS[item.status] || item.status}
                      </span>
                      <div
                        className="text-[10px] mt-1 font-mono"
                        style={{ color: "var(--text-muted)" }}
                      >
                        {durationText(item.duration_ms)}
                      </div>
                    </td>
                  </tr>
                ))}
            </tbody>
          </table>
        </div>
      </div>

      {data && data.total_pages > 1 && (
        <div className="flex items-center justify-end gap-2 text-sm">
          <button
            type="button"
            className="btn-ghost"
            disabled={page <= 1 || loading}
            onClick={() => setPage((value) => Math.max(1, value - 1))}
          >
            <ChevronLeft className="w-4 h-4" />
            上一页
          </button>
          <span style={{ color: "var(--text-muted)" }}>
            {page} / {data.total_pages}
          </span>
          <button
            type="button"
            className="btn-ghost"
            disabled={page >= data.total_pages || loading}
            onClick={() => setPage((value) => value + 1)}
          >
            下一页
            <ChevronRight className="w-4 h-4" />
          </button>
        </div>
      )}
    </div>
  );
}
