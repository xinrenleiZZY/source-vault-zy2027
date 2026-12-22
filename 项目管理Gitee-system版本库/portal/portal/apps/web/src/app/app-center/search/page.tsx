"use client";

/**
 * 小汇智能搜索 — 聚合搜索门户应用 + 虚拟机 + 外部数据库
 * 复刻 HZX ASIN 智能搜索风格：艺术标题 · 模式切换 · 沉浸模式
 *
 * AI 问答（llmMode）走 /api/search/llm/stream 流式请求：
 *   后端先判定意图（内部数据问题 / 通用问题），再决定「检索 + 基于数据回答」
 *   还是「跳过检索 + 通用回答」，因此问「长城在哪里」也能正常答出来；
 *   回答逐字返回，且会带上历史对话，支持「那第一台的 IP 是多少」这类追问。
 */
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { Archive, ArchiveRestore, ArrowRight, ArrowUp, Brain, Check, ChevronRight, ClipboardList, Copy, ExternalLink, History, ListChecks, Loader2, Maximize2, Minimize2, Monitor, Pencil, Pin, PinOff, Plus, Search, Server, Sparkles, Trash2, TrendingUp, X, Zap } from "lucide-react";
import { api } from "@/lib/api";
import { openVmRdp } from "@/lib/rdp";
import { streamSearchAgent, streamSearchLLM, type AnalysisItem, type ToolResultDisplay } from "@/lib/searchStream";
import MarkdownLite from "@/components/MarkdownLite";
import { useBrand } from "@/components/BrandProvider";

interface SearchResult {
  apps: AppHit[];
  vms: VMHit[];
  external: any[];
}

interface AppHit {
  id: number; name: string; url: string; icon: string;
  description?: string; category?: string; type: string;
}

interface VMHit {
  id: number; name: string; ip: string; port: number;
  username?: string | null; password?: string | null;
  description?: string; type: string;
}

const QUICK_TAGS = ["领星", "ASIN", "虚拟机", "监控", "数据库", "排名"];
const ARTISTIC_COLORS = ["#22d3ee", "#34d399", "#fbbf24", "#a78bfa", "#f87171"];

// AI 回答模式 → 徽标文案（后端 answer_mode）
const MODE_CHIP: Record<string, { label: string; color: string }> = {
  portal: { label: "基于门户数据", color: "var(--accent-green)" },
  "portal-partial": { label: "基于门户数据 + 通用补充", color: "var(--accent-warn)" },
  "portal-miss": { label: "门户数据未命中 · 通用回答", color: "var(--accent-warn)" },
  general: { label: "通用回答", color: "var(--accent-secondary)" },
};

// 等首字期间的阶段提示（拿到首个增量后自动切换为正文）
const LLM_STAGES = ["正在理解问题…", "正在检索门户数据…", "正在生成回答…"];

// 多轮会话中的一轮
interface Turn {
  q: string;
  answer: string;
  mode: string;
}

interface AgentTurn {
  q: string;
  answer: string;
  mode: string;
  tools: ToolResultDisplay[];
  error?: string;
  images?: string[];
}

interface AgentImage {
  id: string;
  name: string;
  previewUrl: string;
  ref?: string;
  publicUrl?: string;
  uploading: boolean;
}

interface AgentImageUpload {
  id: string;
  name: string;
  ref: string;
  url: string;
  size: number;
  mime_type: string;
}

interface AgentConversationMeta {
  id: number;
  title: string;
  pinned: boolean;
  archived: boolean;
  message_count: number;
  last_message_at: string | null;
  created_at?: string;
  updated_at?: string;
}

interface AgentConversationListResponse {
  scope: "active" | "archived";
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
  items: AgentConversationMeta[];
}

interface StoredAgentTool {
  category?: string;
  tool?: string;
  detail?: string | null;
}

interface StoredAgentMessage {
  id: string;
  client_message_id?: string;
  role: "user" | "assistant";
  content: string;
  images?: Array<{ ref?: string; url?: string }>;
  tools?: StoredAgentTool[];
  status?: string;
  answer_mode?: string | null;
  created_at?: string;
}

interface AgentConversationMessagesResponse {
  conversation: AgentConversationMeta;
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
  has_more: boolean;
  items: StoredAgentMessage[];
}

interface AgentResponse {
  answer?: string;
  answer_mode?: string;
  tool_results?: ToolResultDisplay[];
  error?: string;
}

type ImmersivePhase = "closed" | "entering" | "open" | "exiting";

async function writeClipboardText(text: string): Promise<void> {
  if (typeof navigator !== "undefined" && navigator.clipboard) {
    try {
      await navigator.clipboard.writeText(text);
      return;
    } catch {
      // 内网 HTTP 通常不是安全上下文，继续走兼容回退。
    }
  }
  const textarea = document.createElement("textarea");
  textarea.value = text;
  textarea.setAttribute("readonly", "");
  textarea.style.position = "fixed";
  textarea.style.opacity = "0";
  textarea.style.pointerEvents = "none";
  textarea.style.left = "-9999px";
  document.body.appendChild(textarea);
  textarea.select();
  textarea.setSelectionRange(0, textarea.value.length);
  const copied = document.execCommand("copy");
  textarea.remove();
  if (!copied) throw new Error("浏览器不允许写入剪贴板");
}

const HISTORY_TOOL_CATEGORIES: Record<string, string> = {
  replenishment: "补货系统",
  profit: "经营利润",
  lingxing_api: "领星 API",
  portal: "门户检索",
  monitor: "监控系统",
  knowledge: "飞书知识库",
  other: "其他工具",
};

function storedMessagesToTurns(
  messages: StoredAgentMessage[]
): AgentTurn[] {
  const turns: AgentTurn[] = [];
  let current: AgentTurn | null = null;
  for (const message of messages) {
    if (message.role === "user") {
      if (current) turns.push(current);
      current = {
        q: message.content,
        answer: "",
        mode: "agent",
        tools: [],
        images: (message.images || [])
          .map((image) => image.url || "")
          .filter(Boolean),
      };
      continue;
    }
    if (!current) {
      current = {
        q: "",
        answer: message.content || "",
        mode: message.answer_mode || "agent",
        tools: [],
      };
    } else {
      current.answer = message.content || "";
      current.mode = message.answer_mode || "agent";
    }
    current.tools = (message.tools || []).map((tool) => {
      const toolName = tool.tool || "工具调用";
      const category =
        HISTORY_TOOL_CATEGORIES[String(tool.category || "")] ||
        tool.category ||
        "业务工具";
      return {
        tool: toolName,
        title: `历史工具记录 · ${category}`,
        lines: [
          tool.detail ? `${toolName} / ${tool.detail}` : toolName,
        ],
      };
    });
    if (message.status && message.status !== "success") {
      current.error =
        message.status === "interrupted"
          ? "该回答曾中断"
          : "该次回答未正常完成";
    }
  }
  if (current) turns.push(current);
  return turns;
}

interface CapabilityItem {
  name: string;
  desc: string;
  examples: string[];
  tool: string;
}

interface CapabilityCategory {
  key: string;
  name: string;
  items: CapabilityItem[];
}

interface DataSourceStatus {
  name: string;
  type: string;
  status: string;
  detail: string;
}

interface CapabilityResponse {
  categories: CapabilityCategory[];
  data_sources: DataSourceStatus[];
  tips: string[];
}

const HELP_RE = /(帮助|help|你会什么|能做什么|有什么功能|能力清单|支持哪些|怎么用|使用说明)/i;
const CATEGORY_NAMES: [string, string][] = [
  ["运营决策", "decision"],
  ["产品与销售", "product"],
  ["成本与利润", "profit"],
  ["数据质量", "quality"],
  ["基础资料", "basic"],
  ["门户检索", "portal"],
  ["通用问答", "general"],
];

function ModeChip({ mode }: { mode: string }) {
  const chip = MODE_CHIP[mode];
  if (!chip) return null;
  return (
    <span
      className="badge text-xs"
      style={{
        background: `color-mix(in srgb, ${chip.color} 15%, transparent)`,
        color: chip.color,
        border: "none",
      }}
    >
      {chip.label}
    </span>
  );
}

function ToolRecordGroup({ tools }: { tools: ToolResultDisplay[] }) {
  if (!tools.length) return null;
  const latest = tools[tools.length - 1];
  return (
    <details className="sr-agent-tools">
      <summary className="sr-agent-tools-summary">
        <ChevronRight className="sr-agent-tools-chevron h-4 w-4" />
        <span className="sr-agent-tools-summary-title">工具记录</span>
        <span className="sr-agent-tools-count">{tools.length} 项</span>
        <span className="sr-agent-tools-preview" title={latest.title}>
          {latest.title}
        </span>
      </summary>
      <div className="sr-agent-tools-body">
        {tools.map((tool, toolIndex) => (
          <div
            className="sr-agent-tool"
            key={`${tool.tool}-${toolIndex}`}
          >
            <div className="sr-agent-tool-title">{tool.title}</div>
            {tool.lines.slice(0, 8).map((line, lineIndex) => (
              <div key={lineIndex}>{line}</div>
            ))}
          </div>
        ))}
      </div>
    </details>
  );
}

/**
 * 经营利润指标卡：毛利润 / 毛利率 / 销量。
 * 毛利率上游是小数口径（0.2721），这里统一显示成百分数。
 */
function AnalysisCard({ item }: { item: AnalysisItem }) {
  const symbol = item.currency === "CNY" ? "¥" : item.currency === "USD" ? "$" : "";
  const money =
    item.gross_profit == null
      ? "—"
      : `${symbol}${item.gross_profit.toFixed(2)}`;
  const margin =
    item.gross_margin_pct == null ? "—" : `${item.gross_margin_pct.toFixed(2)}%`;
  const units = item.units == null ? "—" : String(item.units);

  return (
    <div className="panel hud p-4">
      <div className="flex items-center gap-2 mb-3 flex-wrap">
        <span className="badge primary text-xs font-mono">{item.asin}</span>
        <span className="text-sm font-semibold">{item.product_name || "未命名商品"}</span>
        <span className="text-xs" style={{ color: "var(--text-muted)" }}>
          {item.period || item.period_label || ""}
        </span>
        {item.default_period && (
          <span className="badge text-xs" style={{ background: "color-mix(in srgb, var(--accent-warn) 15%, transparent)", color: "var(--accent-warn)", border: "none" }}>
            未指定区间 · 默认今年至今
          </span>
        )}
      </div>
      <div className="grid gap-3" style={{ gridTemplateColumns: "repeat(3, minmax(0, 1fr))" }}>
        {[
          { label: "毛利润", value: money },
          { label: "毛利率", value: margin },
          { label: "销量", value: units },
        ].map((m) => (
          <div key={m.label} className="text-center rounded-lg py-2" style={{ background: "var(--bg-surface-2)" }}>
            <div className="text-lg font-bold font-mono" style={{ color: "var(--accent-primary)" }}>{m.value}</div>
            <div className="text-xs" style={{ color: "var(--text-muted)" }}>{m.label}</div>
          </div>
        ))}
      </div>
      <div className="text-xs mt-2" style={{ color: "var(--text-muted)" }}>
        来源：{item.source}
        {item.gross_margin != null && `（毛利率小数 ${item.gross_margin.toFixed(4)}）`}
        {item.sales_amount != null && ` · 销售额 ${symbol}${item.sales_amount.toFixed(2)}`}
      </div>
    </div>
  );
}

export default function SearchPage() {
  const brand = useBrand();
  const router = useRouter();
  const pathname = usePathname();
  const initialImmersive = pathname === "/agent";
  const titleRef = useRef<HTMLHeadingElement>(null);

  const [query, setQuery] = useState("");
  const [loading, setLoading] = useState(false);
  const [results, setResults] = useState<SearchResult | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [immersivePhase, setImmersivePhase] =
    useState<ImmersivePhase>(initialImmersive ? "entering" : "closed");
  const [llmMode, setLlmMode] = useState(true);
  const [turns, setTurns] = useState<Turn[]>([]);
  const [streaming, setStreaming] = useState(false);
  const [streamText, setStreamText] = useState("");
  const [streamQ, setStreamQ] = useState("");
  const [analysis, setAnalysis] = useState<AnalysisItem[]>([]);
  const [analysisError, setAnalysisError] = useState<string | null>(null);
  const [toolResults, setToolResults] = useState<ToolResultDisplay[]>([]);
  const [toolError, setToolError] = useState<string | null>(null);
  const [capsOpen, setCapsOpen] = useState(false);
  const [caps, setCaps] = useState<CapabilityResponse | null>(null);
  const [capsLoading, setCapsLoading] = useState(false);
  const [capsCategory, setCapsCategory] = useState<string | null>(null);
  const [llmNote, setLlmNote] = useState<string | null>(null);
  const [stage, setStage] = useState(0);
  const [agentInput, setAgentInput] = useState("");
  const [agentTurns, setAgentTurns] = useState<AgentTurn[]>([]);
  const [agentLoading, setAgentLoading] = useState(false);
  const [agentError, setAgentError] = useState<string | null>(null);
  const [agentStreamText, setAgentStreamText] = useState("");
  const [agentStreamQ, setAgentStreamQ] = useState("");
  const [agentTools, setAgentTools] = useState<ToolResultDisplay[]>([]);
  const [agentImages, setAgentImages] = useState<
    AgentImage[]
  >([]);
  const [agentStreamImages, setAgentStreamImages] = useState<string[]>([]);
  const [agentDragActive, setAgentDragActive] = useState(false);
  const [copiedTurn, setCopiedTurn] = useState<string | null>(null);
  const [agentConversationId, setAgentConversationId] = useState<number | null>(
    null
  );
  const [agentConversationTitle, setAgentConversationTitle] = useState("");
  const [agentConversationArchived, setAgentConversationArchived] =
    useState(false);
  const [agentConversationLoading, setAgentConversationLoading] =
    useState(false);
  const [agentMessagesPage, setAgentMessagesPage] = useState(1);
  const [agentMessagesHasMore, setAgentMessagesHasMore] = useState(false);
  const [historyOpen, setHistoryOpen] = useState(false);
  const [historyScope, setHistoryScope] =
    useState<"active" | "archived">("active");
  const [historyQuery, setHistoryQuery] = useState("");
  const [appliedHistoryQuery, setAppliedHistoryQuery] = useState("");
  const [historyItems, setHistoryItems] = useState<AgentConversationMeta[]>([]);
  const [historyTotal, setHistoryTotal] = useState(0);
  const [historyLoading, setHistoryLoading] = useState(false);
  const [historyError, setHistoryError] = useState<string | null>(null);
  const abortRef = useRef<AbortController | null>(null);
  const agentAbortRef = useRef<AbortController | null>(null);
  const agentRunIdRef = useRef(0);
  const immersiveTimerRef = useRef<number | null>(null);
  const enterButtonRef = useRef<HTMLButtonElement | null>(null);
  const agentConvRef = useRef<HTMLDivElement | null>(null);
  const agentInputRef = useRef<HTMLTextAreaElement | null>(null);
  const agentFileRef = useRef<HTMLInputElement | null>(null);
  const agentImagesRef = useRef<AgentImage[]>([]);
  const copiedTimerRef = useRef<number | null>(null);
  // 运行代次：每次搜索/新对话都自增，旧的请求回来时发现代次不匹配就整段丢弃，
  // 否则被取消的旧流可能把半截回答写回新会话
  const runIdRef = useRef(0);
  // 会话滚动区：流式输出时自动贴底；用户手动往上翻则暂停自动滚动
  const convRef = useRef<HTMLDivElement | null>(null);
  const stickBottomRef = useRef(true);

  const loadConversationHistory = async (
    scope: "active" | "archived" = historyScope,
    keyword: string = appliedHistoryQuery
  ) => {
    setHistoryLoading(true);
    setHistoryError(null);
    try {
      const params = new URLSearchParams({
        scope,
        page: "1",
        page_size: "30",
      });
      if (keyword.trim()) params.set("q", keyword.trim());
      const result = await api.get<AgentConversationListResponse>(
        `/api/search/agent/conversations?${params.toString()}`
      );
      setHistoryItems(result.items || []);
      setHistoryTotal(result.total || 0);
    } catch (error: unknown) {
      setHistoryError(
        error instanceof Error ? error.message : "加载历史会话失败"
      );
    } finally {
      setHistoryLoading(false);
    }
  };

  useEffect(() => {
    router.prefetch(initialImmersive ? "/app-center/search" : "/agent");
  }, [initialImmersive, router]);

  useEffect(() => {
    if (!initialImmersive || !historyOpen) return;
    void loadConversationHistory(historyScope, appliedHistoryQuery);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [initialImmersive, historyOpen, historyScope, appliedHistoryQuery]);

  useEffect(() => {
    agentImagesRef.current = agentImages;
  }, [agentImages]);

  useEffect(() => {
    if (!agentError) return;
    const timer = window.setTimeout(() => setAgentError(null), 6500);
    return () => window.clearTimeout(timer);
  }, [agentError]);

  useEffect(() => {
    return () => {
      agentImagesRef.current.forEach((image) => {
        URL.revokeObjectURL(image.previewUrl);
      });
      if (copiedTimerRef.current != null) {
        window.clearTimeout(copiedTimerRef.current);
      }
    };
  }, []);

  useEffect(() => {
    const el = convRef.current;
    if (!el || !stickBottomRef.current) return;
    el.scrollTop = el.scrollHeight;
  }, [streamText, turns, streaming]);

  const onConvScroll = () => {
    const el = convRef.current;
    if (!el) return;
    stickBottomRef.current = el.scrollHeight - el.scrollTop - el.clientHeight < 32;
  };

  // 等待 AI 回答时的阶段推进
  useEffect(() => {
    if (!streaming) {
      setStage(0);
      return;
    }
    const t1 = setTimeout(() => setStage(1), 1200);
    const t2 = setTimeout(() => setStage(2), 4000);
    return () => {
      clearTimeout(t1);
      clearTimeout(t2);
    };
  }, [streaming]);

  const clearImmersiveTimer = () => {
    if (immersiveTimerRef.current != null) {
      window.clearTimeout(immersiveTimerRef.current);
      immersiveTimerRef.current = null;
    }
  };

  const enterImmerse = () => {
    router.push("/agent");
  };

  const exitImmerse = () => {
    if (immersivePhase === "closed" || immersivePhase === "exiting") return;
    agentRunIdRef.current += 1;
    agentAbortRef.current?.abort();
    setAgentLoading(false);
    clearImmersiveTimer();
    setImmersivePhase("exiting");
    immersiveTimerRef.current = window.setTimeout(() => {
      if (initialImmersive) {
        router.replace("/app-center/search");
        return;
      }
      setImmersivePhase("closed");
      immersiveTimerRef.current = null;
      window.setTimeout(() => enterButtonRef.current?.focus(), 30);
    }, 460);
  };

  useEffect(() => {
    if (!initialImmersive) return;
    clearImmersiveTimer();
    immersiveTimerRef.current = window.setTimeout(() => {
      setImmersivePhase("open");
      immersiveTimerRef.current = null;
      window.setTimeout(() => agentInputRef.current?.focus(), 40);
    }, 880);
    return clearImmersiveTimer;
    // Initial route mode is immutable for this page instance.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [initialImmersive]);

  useEffect(() => {
    if (immersivePhase === "closed") return;
    const previousOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        event.preventDefault();
        if (historyOpen) {
          setHistoryOpen(false);
          return;
        }
        exitImmerse();
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => {
      window.removeEventListener("keydown", onKeyDown);
      document.body.style.overflow = previousOverflow;
    };
    // exitImmerse closes over the current phase and is intentionally not a dependency.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [immersivePhase, historyOpen]);

  useEffect(() => {
    return () => {
      clearImmersiveTimer();
      document.body.style.overflow = "";
    };
  }, []);

  useEffect(() => {
    const el = agentConvRef.current;
    if (el) el.scrollTop = el.scrollHeight;
  }, [agentTurns, agentLoading, agentStreamText, agentTools]);

  const openCapabilities = async (category?: string | null) => {
    setCapsOpen(true);
    setCapsCategory(category ?? null);
    if (caps) return;
    setCapsLoading(true);
    try {
      setCaps(await api.get<CapabilityResponse>("/api/search/capabilities"));
    } catch (e: unknown) {
      setErr(e instanceof Error ? e.message : "加载能力清单失败");
    } finally {
      setCapsLoading(false);
    }
  };

  const doSearch = async (raw?: string) => {
    const q = (raw ?? query).trim();
    if (!q) return;

    // 「运营决策类帮助」这类问题直接展开能力清单，不走检索
    if (q.length <= 40 && HELP_RE.test(q)) {
      setQuery(q);
      const hit = CATEGORY_NAMES.find(([name]) => q.includes(name));
      void openCapabilities(hit?.[1] ?? null);
      return;
    }

    // 新搜索作废上一次未完成的流，并取消它的连接
    runIdRef.current += 1;
    const runId = runIdRef.current;
    const stale = () => runIdRef.current !== runId;
    abortRef.current?.abort();
    const ctrl = new AbortController();
    abortRef.current = ctrl;
    const timer = setTimeout(() => ctrl.abort(), 120000);

    setLoading(true);
    setErr(null);
    setLlmNote(null);
    setStreamText("");
    setAnalysis([]);
    setAnalysisError(null);
    setToolResults([]);
    setToolError(null);
    stickBottomRef.current = true; // 新一轮回答重新自动贴底
    try {
      if (llmMode) {
        // AI 模式：一次流式请求，先出检索结果，再逐字出回答；
        // 历史对话一并带上，追问（「那第一台的 IP 是多少」）才能接得住
        setStreaming(true);
        setStreamQ(q);
        const history = turns.flatMap((t) => [
          { role: "user" as const, content: t.q },
          { role: "assistant" as const, content: t.answer },
        ]);
        let acc = "";
        try {
          await streamSearchLLM(
            {
              q,
              mode: "auto",
              history,
              client: { source: "web" },
            },
            {
              onResults: (e) => {
                if (stale()) return;
                setResults(e.results as SearchResult);
                setAnalysis(e.analysis || []);
                setAnalysisError(e.analysis_error || null);
                setToolResults(e.tool_results || []);
                setToolError(e.tool_error || null);
              },
              onDelta: (text) => {
                if (stale()) return;
                acc += text;
                setStreamText(acc);
              },
              onDone: (e) => {
                if (stale()) return;
                const final = e.answer || acc;
                if (final) {
                  setTurns((prev) => [
                    ...prev,
                    { q, answer: final, mode: e.answer_mode || "" },
                  ]);
                }
                if (e.llm_error) {
                  setLlmNote(
                    final
                      ? `AI 提示：${e.llm_error}`
                      : `AI 没有返回内容（${e.llm_error}）`
                  );
                } else if (!final) {
                  setLlmNote("AI 没有返回内容");
                }
              },
            },
            ctrl.signal
          );
        } catch (e: unknown) {
          // 流式失败（超时 / 代理缓冲 / 后端异常）时尽量保留已收到的内容
          if (stale()) return;
          if (acc) {
            setTurns((prev) => [...prev, { q, answer: acc, mode: "" }]);
          }
          const aborted = ctrl.signal.aborted;
          setLlmNote(
            aborted
              ? "AI 回答超时或已取消"
              : e instanceof Error
                ? `AI 流式回答中断（${e.message}），以下为检索结果`
                : "AI 流式回答中断，以下为检索结果"
          );
          try {
            const res = await api.get<any>(`/api/search?q=${encodeURIComponent(q)}`);
            if (!stale()) setResults(res.results);
          } catch {
            // 检索结果保持原样
          }
        } finally {
          if (!stale()) {
            setStreaming(false);
            setStreamText("");
          }
        }
      } else {
        const res = await api.get<any>(`/api/search?q=${encodeURIComponent(q)}`);
        setResults(res.results);
      }
    } catch (e: unknown) {
      setErr(e instanceof Error ? e.message : "搜索失败");
    } finally {
      clearTimeout(timer);
      setLoading(false);
    }
  };

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === "Enter") doSearch();
  };

  // 开始新一轮问答：清空会话历史，避免旧上下文干扰新话题
  const startNewConversation = () => {
    runIdRef.current += 1; // 作废进行中的请求，它的收尾不会再写回界面
    abortRef.current?.abort();
    setStreaming(false);
    setStreamText("");
    setTurns([]);
    setLlmNote(null);
    stickBottomRef.current = true;
  };

  const startNewAgentConversation = () => {
    agentRunIdRef.current += 1;
    agentAbortRef.current?.abort();
    setAgentTurns([]);
    setAgentError(null);
    setAgentInput("");
    setAgentLoading(false);
    setAgentStreamText("");
    setAgentStreamQ("");
    setAgentTools([]);
    agentImages.forEach((image) => URL.revokeObjectURL(image.previewUrl));
    setAgentImages([]);
    setAgentStreamImages([]);
    setCopiedTurn(null);
    setAgentConversationId(null);
    setAgentConversationTitle("");
    setAgentConversationArchived(false);
    setAgentMessagesPage(1);
    setAgentMessagesHasMore(false);
    setHistoryOpen(false);
    window.setTimeout(() => agentInputRef.current?.focus(), 30);
  };

  const submitAgentMessage = async (raw?: string) => {
    const typed = (raw ?? agentInput).trim();
    if ((!typed && agentImages.length === 0) || agentLoading) return;
    if (agentImages.some((image) => image.uploading || !image.ref)) {
      setAgentError("图片仍在上传，请稍候再发送");
      return;
    }
    if (agentConversationArchived) {
      setAgentError("当前会话已归档，请先从历史记录中恢复后再继续");
      return;
    }
    const q = typed || "请分析这些图片，并给出清晰的中文结论。";
    if (q.length <= 40 && HELP_RE.test(q)) {
      setAgentInput("");
      void openCapabilities(
        CATEGORY_NAMES.find(([name]) => q.includes(name))?.[1] ?? null
      );
      return;
    }

    agentRunIdRef.current += 1;
    const runId = agentRunIdRef.current;
    agentAbortRef.current?.abort();
    const controller = new AbortController();
    agentAbortRef.current = controller;
    const clientMessageId =
      crypto.randomUUID?.() || `${Date.now()}-${Math.random()}`;
    const history = agentTurns.flatMap((turn) => [
      { role: "user" as const, content: turn.q },
      { role: "assistant" as const, content: turn.answer },
    ]);
    const submittedImages = [...agentImages];
    const imageRefs = submittedImages.map((image) => image.ref!).filter(Boolean);
    const imagePreviews = submittedImages.map(
      (image) => image.publicUrl || image.previewUrl
    );
    setAgentInput("");
    setAgentImages([]);
    submittedImages.forEach((image) => {
      URL.revokeObjectURL(image.previewUrl);
    });
    setAgentError(null);
    setAgentLoading(true);
    setAgentStreamText("");
    setAgentStreamQ(q);
    setAgentTools([]);
    setAgentStreamImages(imagePreviews);
    try {
      let accumulated = "";
      let finalTools: ToolResultDisplay[] = [];
      await streamSearchAgent(
        {
          q,
          mode: "auto",
          history,
          images: imageRefs,
          conversation_id: agentConversationId,
          client_message_id: clientMessageId,
          client: { source: "web" },
        },
        {
          onConversation: (event) => {
            if (runId !== agentRunIdRef.current) return;
            setAgentConversationId(event.conversation.id);
            setAgentConversationTitle(event.conversation.title);
            setAgentConversationArchived(event.conversation.archived);
            if (historyOpen) {
              void loadConversationHistory(historyScope, appliedHistoryQuery);
            }
          },
          onResults: (event) => {
            if (runId !== agentRunIdRef.current) return;
            finalTools = event.tool_results || [];
            setAgentTools(finalTools);
          },
          onDelta: (text) => {
            if (runId !== agentRunIdRef.current) return;
            accumulated += text;
            setAgentStreamText(accumulated);
          },
          onDone: (event) => {
            if (runId !== agentRunIdRef.current) return;
            const answer = (event.answer || accumulated).trim();
            if (!answer) return;
            setAgentTurns((prev) => [
              ...prev,
              {
                q,
                answer,
                mode: event.answer_mode || "agent",
                tools: event.tool_results || finalTools,
                images: imagePreviews,
              },
            ]);
          },
        },
        controller.signal
      );
      if (runId !== agentRunIdRef.current) return;
      if (!accumulated) {
        setAgentError("智能体没有返回内容");
      }
    } catch (e: unknown) {
      if (runId !== agentRunIdRef.current) return;
      setAgentError(
        controller.signal.aborted
          ? "已停止生成"
          : e instanceof Error
            ? e.message
            : "智能体问答失败"
      );
    } finally {
      if (runId === agentRunIdRef.current) {
        setAgentLoading(false);
        setAgentStreamText("");
        setAgentStreamQ("");
        setAgentTools([]);
        setAgentStreamImages([]);
        if (historyOpen) {
          void loadConversationHistory(historyScope, appliedHistoryQuery);
        }
      }
    }
  };

  const openConversation = async (conversation: AgentConversationMeta) => {
    agentRunIdRef.current += 1;
    const runId = agentRunIdRef.current;
    agentAbortRef.current?.abort();
    setAgentLoading(false);
    setAgentConversationLoading(true);
    setAgentError(null);
    try {
      const result = await api.get<AgentConversationMessagesResponse>(
        `/api/search/agent/conversations/${conversation.id}/messages?page=1&page_size=30`
      );
      if (runId !== agentRunIdRef.current) return;
      setAgentConversationId(result.conversation.id);
      setAgentConversationTitle(result.conversation.title);
      setAgentConversationArchived(result.conversation.archived);
      setAgentTurns(storedMessagesToTurns(result.items || []));
      setAgentMessagesPage(1);
      setAgentMessagesHasMore(Boolean(result.has_more));
      setAgentStreamText("");
      setAgentStreamQ("");
      setAgentTools([]);
      setAgentStreamImages([]);
      setHistoryOpen(false);
      window.setTimeout(() => {
        if (!result.conversation.archived) {
          agentInputRef.current?.focus();
        }
      }, 40);
    } catch (error: unknown) {
      if (runId !== agentRunIdRef.current) return;
      setAgentError(
        error instanceof Error ? error.message : "加载历史会话失败"
      );
    } finally {
      if (runId === agentRunIdRef.current) {
        setAgentConversationLoading(false);
      }
    }
  };

  const loadOlderMessages = async () => {
    if (
      !agentConversationId ||
      !agentMessagesHasMore ||
      agentConversationLoading
    ) {
      return;
    }
    const conversationId = agentConversationId;
    const nextPage = agentMessagesPage + 1;
    setAgentConversationLoading(true);
    try {
      const result = await api.get<AgentConversationMessagesResponse>(
        `/api/search/agent/conversations/${conversationId}/messages?page=${nextPage}&page_size=30`
      );
      if (agentConversationId !== conversationId) return;
      const olderTurns = storedMessagesToTurns(result.items || []);
      setAgentTurns((prev) => [...olderTurns, ...prev]);
      setAgentMessagesPage(nextPage);
      setAgentMessagesHasMore(Boolean(result.has_more));
    } catch (error: unknown) {
      setAgentError(
        error instanceof Error ? error.message : "加载更早消息失败"
      );
    } finally {
      setAgentConversationLoading(false);
    }
  };

  const refreshCurrentHistory = async (
    scope: "active" | "archived" = historyScope
  ) => {
    if (historyOpen) {
      await loadConversationHistory(scope, appliedHistoryQuery);
    }
  };

  const patchConversation = async (
    conversation: AgentConversationMeta,
    patch: { title?: string; pinned?: boolean; archived?: boolean }
  ) => {
    try {
      const updated = await api.patch<AgentConversationMeta>(
        `/api/search/agent/conversations/${conversation.id}`,
        patch
      );
      if (agentConversationId === conversation.id) {
        setAgentConversationTitle(updated.title);
        setAgentConversationArchived(updated.archived);
      }
      await refreshCurrentHistory(historyScope);
    } catch (error: unknown) {
      setAgentError(
        error instanceof Error ? error.message : "更新历史会话失败"
      );
    }
  };

  const renameConversation = async (conversation: AgentConversationMeta) => {
    const title = window.prompt("重命名会话", conversation.title)?.trim();
    if (!title || title === conversation.title) return;
    await patchConversation(conversation, { title: title.slice(0, 120) });
  };

  const deleteConversation = async (conversation: AgentConversationMeta) => {
    if (!window.confirm(`确定删除会话“${conversation.title}”吗？`)) return;
    try {
      await api.delete(
        `/api/search/agent/conversations/${conversation.id}`
      );
      if (agentConversationId === conversation.id) {
        startNewAgentConversation();
      }
      await refreshCurrentHistory();
    } catch (error: unknown) {
      setAgentError(
        error instanceof Error ? error.message : "删除历史会话失败"
      );
    }
  };

  const restoreCurrentConversation = async () => {
    if (!agentConversationId) return;
    try {
      const updated = await api.patch<AgentConversationMeta>(
        `/api/search/agent/conversations/${agentConversationId}`,
        { archived: false }
      );
      setAgentConversationArchived(updated.archived);
      setAgentConversationTitle(updated.title);
      await refreshCurrentHistory("active");
      window.setTimeout(() => agentInputRef.current?.focus(), 30);
    } catch (error: unknown) {
      setAgentError(
        error instanceof Error ? error.message : "恢复历史会话失败"
      );
    }
  };

  const handleAgentKeyDown = (event: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      void submitAgentMessage();
    }
  };

  const addAgentFiles = async (selected: File[]) => {
    if (!selected.length) return;
    if (agentConversationArchived) {
      setAgentError("当前会话已归档，请先恢复后再添加图片");
      return;
    }
    const available = Math.max(0, 4 - agentImages.length);
    const files = selected.slice(0, available);
    if (!files.length) {
      setAgentError("最多添加 4 张图片");
      return;
    }
    const validTypes = new Set([
      "image/png",
      "image/jpeg",
      "image/webp",
      "image/gif",
    ]);
    for (const file of files) {
      if (!validTypes.has(file.type)) {
        setAgentError(`不支持的图片格式：${file.name}`);
        return;
      }
      if (file.size > 8 * 1024 * 1024) {
        setAgentError(`图片不能超过 8MB：${file.name}`);
        return;
      }
    }
    const next = files.map((file) => ({
      id: crypto.randomUUID?.() || `${Date.now()}-${Math.random()}`,
      name: file.name,
      previewUrl: URL.createObjectURL(file),
      uploading: true,
    }));
    setAgentImages((prev) => [...prev, ...next].slice(0, 4));
    setAgentError(null);
    window.setTimeout(() => agentInputRef.current?.focus(), 20);

    await Promise.all(
      next.map(async (image, index) => {
        const file = files[index];
        const form = new FormData();
        form.append("file", file, file.name);
        try {
          const uploaded = await api.upload<AgentImageUpload>(
            "/api/search/agent/images",
            form,
            { timeout: 30_000 }
          );
          setAgentImages((prev) =>
            prev.map((item) =>
              item.id === image.id
                ? {
                    ...item,
                    uploading: false,
                    ref: uploaded.ref,
                    publicUrl: uploaded.url,
                  }
                : item
            )
          );
        } catch (e: unknown) {
          URL.revokeObjectURL(image.previewUrl);
          setAgentImages((prev) =>
            prev.filter((item) => item.id !== image.id)
          );
          setAgentError(
            e instanceof Error ? e.message : `图片上传失败：${image.name}`
          );
        }
      })
    );
  };

  const handleAgentFiles = (event: React.ChangeEvent<HTMLInputElement>) => {
    const selected = Array.from(event.target.files || []);
    event.target.value = "";
    void addAgentFiles(selected);
  };

  const handleAgentPaste = (
    event: React.ClipboardEvent<HTMLTextAreaElement>
  ) => {
    const pasted = Array.from(event.clipboardData.items)
      .filter((item) => item.kind === "file" && item.type.startsWith("image/"))
      .map((item, index) => {
        const file = item.getAsFile();
        if (!file) return null;
        const ext = file.type.split("/")[1]?.replace("jpeg", "jpg") || "png";
        return new File(
          [file],
          `粘贴图片-${Date.now()}-${index + 1}.${ext}`,
          { type: file.type, lastModified: Date.now() }
        );
      })
      .filter((file): file is File => file !== null);
    if (pasted.length > 0) {
      event.preventDefault();
      void addAgentFiles(pasted);
    }
  };

  const handleAgentDrop = (event: React.DragEvent<HTMLDivElement>) => {
    event.preventDefault();
    setAgentDragActive(false);
    const files = Array.from(event.dataTransfer.files || []).filter((file) =>
      file.type.startsWith("image/")
    );
    void addAgentFiles(files);
  };

  const copyAgentTurn = async (turn: AgentTurn, index: number) => {
    const toolText = turn.tools.length
      ? "\n\n工具结果：\n" +
        turn.tools
          .map(
            (tool) =>
              `${tool.title}\n${tool.lines.map((line) => `- ${line}`).join("\n")}`
          )
          .join("\n\n")
      : "";
    const text = `问：${turn.q}\n\n答：${turn.answer}${toolText}`;
    try {
      await writeClipboardText(text);
      setCopiedTurn(`turn-${index}`);
      if (copiedTimerRef.current != null) {
        window.clearTimeout(copiedTimerRef.current);
      }
      copiedTimerRef.current = window.setTimeout(() => {
        setCopiedTurn(null);
        copiedTimerRef.current = null;
      }, 1800);
    } catch (e: unknown) {
      setAgentError(e instanceof Error ? e.message : "复制失败");
    }
  };

  // 深链支持：/search?q=xxx（飞书卡片「在门户中打开」按钮）
  // 用 window.location 读取而不是 useSearchParams，避免静态预渲染需要 Suspense 包裹
  useEffect(() => {
    const q = new URLSearchParams(window.location.search).get("q")?.trim();
    if (!q) return;
    setQuery(q);
    void doSearch(q);
    // 只在首次挂载时执行一次
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const connectVM = (vm: VMHit) => {
    openVmRdp(vm);
  };

  const total = results ? results.apps.length + results.vms.length + results.external.length : 0;

  const content = (
    <div className="space-y-5 animate-fade-in">
      {/* 字体一律用本机字体栈：内网无法访问外网 CDN，
          挂起的 @import 会阻塞整个页面的渲染（登录后跳转/刷新时表现为「卡住」）。 */}
      <style>{`
        .sr-artistic {
          display: inline-block;
          background: linear-gradient(120deg, #22d3ee, #34d399, #fbbf24, #a78bfa, #f87171, #22d3ee);
          background-size: 300% 100%;
          -webkit-background-clip: text; background-clip: text;
          -webkit-text-fill-color: transparent; color: transparent !important;
          text-shadow: 0 0 18px rgba(34,211,238,.35);
          animation: srArtFlow 5s linear infinite;
          transition: transform .25s, filter .25s;
        }
        @keyframes srArtFlow { 0% { background-position: 0% 50%; } 100% { background-position: 300% 50%; } }

        .sr-hero { text-align: center; padding: 30px 20px 10px; }
        .sr-hero h1 { font-size: 32px; font-weight: 700; margin-bottom: 6px; }
        .sr-hero .sub { font-size: 13px; color: var(--text-muted); margin-bottom: 14px; }
        .sr-box { display: flex; max-width: 720px; margin: 0 auto; gap: 8px; }
        .sr-box input { flex: 1; padding: 14px 20px; font-size: 15px; border-radius: 12px; }
        .sr-box button { padding: 14px 28px; font-size: 15px; border-radius: 12px; white-space: nowrap; }

        .sr-stats { display: flex; gap: 20px; justify-content: center; flex-wrap: wrap; margin-bottom: 16px; }
        .sr-stat { text-align: center; min-width: 90px; }
        .sr-stat .num { font-size: 28px; font-weight: 700; color: var(--accent-primary); font-family: ui-monospace, 'Cascadia Mono', Consolas, 'Courier New', monospace; }
        .sr-stat .lbl { font-size: 11px; color: var(--text-muted); }

        .sr-result-item {
          display: flex; align-items: flex-start; gap: 14px;
          padding: 14px; border-radius: 10px; cursor: pointer;
          border: 1px solid var(--border-color); margin-bottom: 8px;
          transition: all .2s; background: var(--bg-surface);
        }
        .sr-result-item:hover {
          border-color: var(--accent-primary);
          transform: translateX(4px);
          box-shadow: 0 4px 16px rgba(0,0,0,.1);
        }
        .sr-result-item .sr-icon {
          width: 48px; height: 48px; border-radius: 12px;
          display: flex; align-items: center; justify-content: center;
          font-size: 22px; flex-shrink: 0;
          border: 1px solid var(--border-color);
          background: var(--bg-surface-2);
        }
        .sr-result-item .sr-info { flex: 1; min-width: 0; }
        .sr-result-item .sr-title { font-weight: 600; font-size: 14px; margin-bottom: 4px; }
        .sr-result-item .sr-meta { font-size: 12px; color: var(--text-muted); display: flex; flex-wrap: wrap; gap: 8px; align-items: center; }

        /* 独立按钮（沉浸模式内的「退出沉浸」）——悬停填充为实心强调色 */
        .sr-immerse-btn {
          position: fixed; top: 16px; right: 20px; z-index: 100;
          display: inline-flex; align-items: center; gap: 6px;
          padding: 8px 16px; font-size: 12px; font-weight: 600;
          border-radius: 8px; cursor: pointer;
          border: 1px solid rgba(88,166,255,.3);
          background: rgba(88,166,255,.1); color: var(--accent-primary);
          transition: all .3s; backdrop-filter: blur(8px);
        }
        .sr-immerse-btn:hover {
          background: var(--accent-primary); color: #fff;
          border-color: var(--accent-primary); box-shadow: 0 0 16px rgba(88,166,255,.4);
        }

        /* 右上角悬浮工具条：玻璃面板 + 组内按钮各自的悬停态
           （面板本身不填充强调色，避免按钮文字与背景同色） */
        .sr-toolbar {
          position: fixed; top: 16px; right: 20px; z-index: 100;
          display: inline-flex; align-items: center; gap: 6px;
          padding: 4px; border-radius: 12px;
          border: 1px solid color-mix(in srgb, var(--accent-primary) 22%, transparent);
          background: color-mix(in srgb, var(--bg-surface) 78%, transparent);
          box-shadow: 0 8px 22px -12px var(--glow-color);
          backdrop-filter: blur(10px);
          transition: border-color .3s, box-shadow .3s;
        }
        .sr-toolbar:hover {
          border-color: color-mix(in srgb, var(--accent-primary) 40%, transparent);
          box-shadow: 0 10px 26px -12px var(--glow-color);
        }
        .sr-tb-btn {
          display: inline-flex; align-items: center; gap: 6px;
          padding: 7px 14px; font-size: 12px; font-weight: 600;
          border-radius: 8px; cursor: pointer; white-space: nowrap;
          border: 1px solid transparent; background: transparent;
          color: var(--accent-primary);
          transition: background .25s, border-color .25s, color .25s, box-shadow .25s;
        }
        .sr-tb-btn:hover {
          background: color-mix(in srgb, var(--accent-primary) 16%, transparent);
          border-color: color-mix(in srgb, var(--accent-primary) 42%, transparent);
          box-shadow: 0 0 14px -2px var(--glow-color);
        }
        .sr-tb-btn:active { transform: translateY(1px); }
        .sr-tb-btn:focus-visible {
          outline: none; border-color: var(--accent-primary);
          box-shadow: 0 0 0 3px color-mix(in srgb, var(--accent-primary) 22%, transparent);
        }
        /* 开关打开态：淡强调底色 + 强调色文字，悬停加深 */
        .sr-tb-btn.on {
          background: color-mix(in srgb, var(--accent-primary) 14%, transparent);
          border-color: color-mix(in srgb, var(--accent-primary) 36%, transparent);
        }
        .sr-tb-btn.on:hover {
          background: color-mix(in srgb, var(--accent-primary) 24%, transparent);
          border-color: color-mix(in srgb, var(--accent-primary) 55%, transparent);
        }
        /* 开关关闭态：中性灰，悬停才转为常规文字色 */
        .sr-tb-btn.off {
          color: var(--text-muted);
          background: color-mix(in srgb, var(--bg-surface-2) 70%, transparent);
          border-color: var(--border-color);
        }
        .sr-tb-btn.off:hover {
          color: var(--text-primary);
          background: color-mix(in srgb, var(--text-muted) 14%, transparent);
          border-color: var(--border-strong);
          box-shadow: none;
        }

        /* 沉浸式智能体：进入、退出与主界面 */
        .sr-agent-enter {
          position: fixed; inset: 0; z-index: 10020;
          display: flex; flex-direction: column;
          align-items: center; justify-content: center;
          overflow: hidden; background: #0b0d10; color: #fff;
          animation: srAgentEnterBg 880ms ease both;
        }
        .sr-agent-enter-glow {
          position: absolute; width: 70vw; height: 70vw; max-width: 920px;
          max-height: 920px; border-radius: 50%;
          background:
            radial-gradient(circle at 35% 35%, rgba(34,211,238,.17), transparent 48%),
            radial-gradient(circle at 70% 60%, rgba(167,139,250,.13), transparent 52%);
          filter: blur(12px);
          animation: srAgentGlow 880ms ease both;
        }
        .sr-agent-enter-title {
          position: relative; z-index: 1; display: flex;
          font-size: clamp(36px, 6vw, 66px); font-weight: 800;
          letter-spacing: .08em; line-height: 1.1;
          background: linear-gradient(100deg,#22d3ee,#34d399,#fbbf24,#a78bfa,#f87171);
          background-size: 240% 100%;
          -webkit-background-clip: text; background-clip: text;
          -webkit-text-fill-color: transparent;
          animation: srAgentTitleFlow 1600ms linear infinite;
        }
        .sr-agent-enter-title span {
          display: inline-block; opacity: 0;
          filter: blur(8px);
          animation: srAgentCharIn 620ms cubic-bezier(.2,.75,.2,1) both;
        }
        .sr-agent-enter-sub {
          position: relative; z-index: 1; margin-top: 14px;
          color: rgba(255,255,255,.58); font-size: 14px;
          letter-spacing: .28em;
          animation: srAgentSubIn 360ms ease 420ms both;
        }
        @keyframes srAgentEnterBg {
          0% { opacity: 0; }
          12% { opacity: 1; }
          84% { opacity: 1; }
          100% { opacity: 0; }
        }
        @keyframes srAgentGlow {
          0% { opacity: 0; transform: scale(.7); }
          65% { opacity: 1; transform: scale(1.04); }
          100% { opacity: 0; transform: scale(1.12); }
        }
        @keyframes srAgentCharIn {
          0% { opacity: 0; transform: translateX(-18px) scale(.86); filter: blur(8px); }
          62% { opacity: 1; transform: translateX(0) scale(1.1); filter: blur(0); }
          100% { opacity: 1; transform: translateX(0) scale(1); filter: blur(0); }
        }
        @keyframes srAgentSubIn {
          from { opacity: 0; transform: translateY(8px); }
          to { opacity: 1; transform: translateY(0); }
        }
        @keyframes srAgentTitleFlow {
          from { background-position: 0% 50%; }
          to { background-position: 240% 50%; }
        }

        .sr-agent-stage {
          position: fixed; inset: 0; z-index: 10010;
          display: flex; flex-direction: column;
          background: #101114; color: #f4f4f5;
          overflow: hidden;
          color-scheme: dark;
          --text-primary: #edf4ff;
          --text-secondary: #b8c5d9;
          --text-muted: #7f8da3;
          --border-color: rgba(148, 163, 184, .18);
          --border-strong: rgba(148, 163, 184, .3);
          --bg-page: #0b0f15;
          --bg-surface: rgba(20, 25, 33, .94);
          --bg-surface-2: rgba(30, 37, 48, .9);
          --accent-primary: #63b3ff;
          --accent-secondary: #a78bfa;
          --accent-green: #4ade80;
          --accent-warn: #fbbf24;
          --accent-danger: #f87171;
          --glow-color: rgba(99, 179, 255, .2);
          animation: srAgentStageIn 300ms ease both;
        }
        .sr-agent-stage[data-phase="exiting"] {
          pointer-events: none;
          animation: srAgentCollapse 460ms cubic-bezier(.4,0,.2,1) both;
        }
        @keyframes srAgentStageIn {
          from { opacity: 0; transform: scale(.992); }
          to { opacity: 1; transform: scale(1); }
        }
        @keyframes srAgentCollapse {
          0% { clip-path: circle(150% at 93% 4%); opacity: 1; transform: scale(1); }
          35% { opacity: .96; transform: scale(.995); }
          100% { clip-path: circle(0 at 93% 4%); opacity: 0; transform: scale(.985); }
        }
        .sr-agent-ambient {
          position: absolute; inset: 0; pointer-events: none;
          background:
            radial-gradient(circle at 18% -8%, rgba(34,211,238,.09), transparent 34%),
            radial-gradient(circle at 82% 0%, rgba(167,139,250,.07), transparent 36%);
        }
        .sr-agent-header {
          position: relative; z-index: 3; flex: 0 0 auto;
          display: flex; align-items: center; justify-content: space-between;
          gap: 16px; padding: 16px clamp(18px, 4vw, 48px);
          border-bottom: 1px solid rgba(255,255,255,.055);
          background: rgba(16,17,20,.78); backdrop-filter: blur(18px);
        }
        .sr-agent-brand { display: flex; align-items: center; gap: 10px; min-width: 0; }
        .sr-agent-mark {
          width: 34px; height: 34px; display: grid; place-items: center;
          border-radius: 11px; color: #22d3ee;
          background: rgba(34,211,238,.1);
          border: 1px solid rgba(34,211,238,.2);
        }
        .sr-agent-name { font-size: 14px; font-weight: 700; letter-spacing: .02em; }
        .sr-agent-caption { margin-top: 2px; font-size: 10px; color: rgba(255,255,255,.42); }
        .sr-agent-head-actions { display: flex; align-items: center; gap: 7px; }
        .sr-agent-head-actions button {
          display: inline-flex; align-items: center; gap: 6px;
          padding: 7px 11px; border-radius: 9px; cursor: pointer;
          border: 1px solid rgba(255,255,255,.1);
          background: rgba(255,255,255,.035);
          color: rgba(255,255,255,.68); font-size: 11px;
          transition: background .2s, border-color .2s, color .2s;
        }
        .sr-agent-head-actions button:hover {
          color: #fff; background: rgba(255,255,255,.075);
          border-color: rgba(255,255,255,.18);
        }
        .sr-agent-head-actions .sr-agent-exit {
          color: #22d3ee; border-color: rgba(34,211,238,.28);
          background: rgba(34,211,238,.08);
        }
        .sr-agent-session-title {
          min-width: 0; max-width: min(34vw, 380px);
          overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
          color: rgba(255,255,255,.44); font-size: 11px;
        }
        .sr-history-backdrop {
          position: absolute; inset: 0; z-index: 25;
          border: 0; background: rgba(3,7,12,.56);
          backdrop-filter: blur(2px); cursor: default;
        }
        .sr-history-drawer {
          position: absolute; inset: 0 auto 0 0; z-index: 26;
          width: min(360px, 88vw); display: flex; flex-direction: column;
          background: #11151c; color: var(--text-primary);
          border-right: 1px solid rgba(255,255,255,.1);
          box-shadow: 24px 0 70px rgba(0,0,0,.42);
          animation: srHistoryIn 220ms cubic-bezier(.2,.8,.2,1) both;
        }
        @keyframes srHistoryIn {
          from { opacity: 0; transform: translateX(-18px); }
          to { opacity: 1; transform: translateX(0); }
        }
        .sr-history-head {
          flex: 0 0 auto; display: flex; align-items: center; justify-content: space-between;
          gap: 10px; padding: 16px 14px 12px;
          border-bottom: 1px solid rgba(255,255,255,.07);
        }
        .sr-history-head h3 {
          margin: 0; display: flex; align-items: center; gap: 8px;
          font-size: 14px; font-weight: 650;
        }
        .sr-history-close {
          width: 30px; height: 30px; display: grid; place-items: center;
          border-radius: 8px; cursor: pointer; color: rgba(255,255,255,.55);
          border: 1px solid rgba(255,255,255,.08);
          background: rgba(255,255,255,.025);
        }
        .sr-history-new {
          margin: 12px 14px 8px; height: 38px; display: flex; align-items: center;
          justify-content: center; gap: 7px; border-radius: 10px; cursor: pointer;
          color: #071014; font-size: 12px; font-weight: 650;
          border: 0; background: linear-gradient(135deg,#67e8f9,#60a5fa);
        }
        .sr-history-tabs {
          display: grid; grid-template-columns: 1fr 1fr; gap: 5px;
          margin: 0 14px; padding: 4px; border-radius: 10px;
          background: rgba(255,255,255,.035);
        }
        .sr-history-tabs button {
          height: 30px; border-radius: 7px; cursor: pointer; font-size: 11px;
          color: rgba(255,255,255,.48); border: 0; background: transparent;
        }
        .sr-history-tabs button.active {
          color: #eef8ff; background: rgba(96,165,250,.18);
        }
        .sr-history-search {
          display: flex; gap: 6px; padding: 10px 14px;
        }
        .sr-history-search input {
          flex: 1; min-width: 0; height: 34px; border-radius: 9px;
          padding: 0 10px; color: #edf4ff; font-size: 11px;
          border: 1px solid rgba(255,255,255,.09);
          background: rgba(255,255,255,.035); outline: 0;
        }
        .sr-history-search button {
          width: 34px; height: 34px; display: grid; place-items: center;
          border-radius: 9px; cursor: pointer; color: #93c5fd;
          border: 1px solid rgba(96,165,250,.22);
          background: rgba(96,165,250,.08);
        }
        .sr-history-list {
          flex: 1 1 auto; min-height: 0; overflow-y: auto;
          padding: 4px 10px 14px;
        }
        .sr-history-empty {
          padding: 40px 16px; text-align: center;
          color: rgba(255,255,255,.38); font-size: 12px;
        }
        .sr-history-item {
          position: relative; padding: 10px 9px; margin-bottom: 5px;
          border-radius: 10px; cursor: pointer;
          border: 1px solid transparent;
          transition: background .18s, border-color .18s;
        }
        .sr-history-item:hover {
          background: rgba(255,255,255,.035);
          border-color: rgba(255,255,255,.06);
        }
        .sr-history-item.active {
          background: rgba(96,165,250,.1);
          border-color: rgba(96,165,250,.25);
        }
        .sr-history-item-main {
          padding-right: 62px;
        }
        .sr-history-title {
          overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
          color: rgba(255,255,255,.86); font-size: 12px; font-weight: 550;
        }
        .sr-history-meta {
          margin-top: 4px; display: flex; align-items: center; gap: 7px;
          color: rgba(255,255,255,.34); font-size: 9.5px;
        }
        .sr-history-actions {
          position: absolute; top: 8px; right: 7px;
          display: flex; align-items: center; gap: 2px;
        }
        .sr-history-actions button {
          width: 24px; height: 24px; display: grid; place-items: center;
          border-radius: 6px; cursor: pointer; color: rgba(255,255,255,.42);
          border: 0; background: transparent;
        }
        .sr-history-actions button:hover {
          color: #cee8ff; background: rgba(96,165,250,.12);
        }
        .sr-history-actions button.danger:hover {
          color: #fca5a5; background: rgba(248,113,113,.1);
        }
        .sr-agent-main {
          position: relative; z-index: 2; flex: 1 1 auto; min-height: 0;
          width: min(980px, 100%); margin: 0 auto;
          display: flex; flex-direction: column; padding: 0 clamp(16px, 4vw, 32px);
        }
        .sr-agent-conversation {
          flex: 1 1 auto; min-height: 0; overflow-y: auto;
          padding: 34px 4px 20px; scroll-behavior: smooth;
          scrollbar-width: thin;
        }
        .sr-agent-stage.is-welcome .sr-agent-conversation {
          display: flex; flex-direction: column;
          align-items: center; justify-content: center;
        }
        .sr-agent-welcome { width: 100%; text-align: center; padding-bottom: 12px; }
        .sr-agent-welcome-mark {
          width: 52px; height: 52px; margin: 0 auto 16px;
          display: grid; place-items: center; border-radius: 16px;
          color: #22d3ee; background: rgba(34,211,238,.09);
          border: 1px solid rgba(34,211,238,.18);
          box-shadow: 0 0 44px rgba(34,211,238,.09);
        }
        .sr-agent-welcome h1 {
          margin: 0; font-size: clamp(25px, 4vw, 38px);
          font-weight: 650; letter-spacing: -.02em;
        }
        .sr-agent-welcome p {
          margin: 10px auto 0; max-width: 560px;
          color: rgba(255,255,255,.46); font-size: 13px; line-height: 1.7;
        }
        .sr-agent-suggestions {
          max-width: 780px; margin: 26px auto 0;
          display: grid; grid-template-columns: repeat(2,minmax(0,1fr)); gap: 10px;
        }
        .sr-agent-suggestions button {
          display: flex; align-items: center; gap: 10px; min-height: 58px;
          padding: 12px 14px; border-radius: 13px; cursor: pointer;
          text-align: left; color: rgba(255,255,255,.74); font-size: 12px;
          border: 1px solid rgba(255,255,255,.075);
          background: rgba(255,255,255,.025);
          transition: transform .2s, border-color .2s, background .2s;
        }
        .sr-agent-suggestions button:hover {
          transform: translateY(-2px); color: #fff;
          border-color: rgba(34,211,238,.28);
          background: rgba(34,211,238,.055);
        }
        .sr-agent-suggestions svg { color: #22d3ee; flex: 0 0 auto; }
        .sr-agent-load-older {
          display: inline-flex; align-items: center; gap: 6px;
          margin: 0 auto 16px; padding: 6px 10px; border-radius: 8px;
          cursor: pointer; color: rgba(255,255,255,.52); font-size: 10.5px;
          border: 1px solid rgba(255,255,255,.08);
          background: rgba(255,255,255,.025);
        }
        .sr-agent-load-older:hover:not(:disabled) {
          color: #cce9ff; border-color: rgba(96,165,250,.3);
        }
        .sr-agent-load-older:disabled { opacity: .45; cursor: wait; }
        .sr-agent-turn { margin: 0 0 28px; }
        .sr-agent-question {
          width: fit-content; max-width: min(76%, 680px);
          margin-left: auto; padding: 10px 14px;
          border-radius: 16px 16px 4px 16px;
          background: #26272c; color: rgba(255,255,255,.92);
          font-size: 13px; line-height: 1.6;
        }
        .sr-agent-answer {
          max-width: 820px; margin-top: 16px;
          color: var(--text-primary);
        }
        .sr-agent-images {
          display: flex; flex-wrap: wrap; gap: 8px; margin: 0 0 12px;
        }
        .sr-agent-images img {
          width: auto; max-width: min(240px, 100%); max-height: 180px;
          object-fit: cover; border-radius: 12px;
          border: 1px solid rgba(148,163,184,.2);
          background: #0b0f15;
        }
        .sr-agent-answer .sr-md {
          font-size: 13.5px; line-height: 1.82;
          color: var(--text-primary);
        }
        .sr-agent-answer .sr-md h1,
        .sr-agent-answer .sr-md h2,
        .sr-agent-answer .sr-md h3,
        .sr-agent-answer .sr-md h4,
        .sr-agent-answer .sr-md strong { color: #f7fbff; }
        .sr-agent-answer .sr-md p,
        .sr-agent-answer .sr-md li { color: var(--text-primary); }
        .sr-agent-answer .sr-md em { color: var(--text-secondary); }
        .sr-agent-answer .sr-md a { color: #7dc4ff; }
        .sr-agent-answer .sr-md th {
          color: #eef6ff;
          background: rgba(99, 179, 255, .14);
          border-color: rgba(125, 196, 255, .24);
        }
        .sr-agent-answer .sr-md td {
          color: #d8e3f2;
          border-color: rgba(148, 163, 184, .17);
          background: rgba(15, 20, 28, .58);
        }
        .sr-agent-answer .sr-md tbody tr:nth-child(even) td {
          background: rgba(28, 35, 46, .62);
        }
        .sr-agent-answer .sr-md tbody tr:hover td {
          background: rgba(99, 179, 255, .07);
        }
        .sr-agent-answer .sr-md .sr-md-code {
          color: #7dd3fc;
          background: rgba(56, 189, 248, .12);
        }
        .sr-agent-answer .sr-md pre {
          border-color: rgba(148, 163, 184, .18);
          background: #090d13;
          color: #dbeafe;
        }
        .sr-agent-answer .sr-md blockquote {
          color: var(--text-secondary);
          border-left-color: rgba(167, 139, 250, .58);
          background: rgba(167, 139, 250, .07);
        }
        .sr-agent-answer .badge {
          filter: saturate(1.08);
        }
        .sr-agent-answer-meta {
          display: flex; align-items: center; flex-wrap: wrap; gap: 8px;
          margin-top: 10px; color: rgba(255,255,255,.35); font-size: 10px;
        }
        .sr-agent-copy-btn {
          display: inline-flex; align-items: center; gap: 5px;
          padding: 4px 8px; border-radius: 7px; cursor: pointer;
          color: rgba(255,255,255,.52); font-size: 10px;
          border: 1px solid rgba(255,255,255,.09);
          background: rgba(255,255,255,.025);
          transition: color .18s, border-color .18s, background .18s;
        }
        .sr-agent-copy-btn:hover {
          color: #cce9ff; border-color: rgba(96,165,250,.32);
          background: rgba(96,165,250,.08);
        }
        .sr-agent-tools {
          margin-top: 12px; border-radius: 10px;
          border: 1px solid rgba(96,165,250,.18);
          background: rgba(30,41,59,.34);
          overflow: hidden;
        }
        .sr-agent-tools-summary {
          display: flex; align-items: center; gap: 7px;
          padding: 9px 11px; cursor: pointer; list-style: none;
          color: #7dd3fc; font-size: 11px; font-weight: 650;
          user-select: none;
        }
        .sr-agent-tools-summary::-webkit-details-marker { display: none; }
        .sr-agent-tools-chevron {
          flex: 0 0 auto; transition: transform .18s ease;
        }
        .sr-agent-tools[open] .sr-agent-tools-chevron {
          transform: rotate(90deg);
        }
        .sr-agent-tools-count {
          padding: 1px 6px; border-radius: 999px;
          color: rgba(255,255,255,.58); background: rgba(255,255,255,.055);
          font-size: 9.5px; font-weight: 500;
        }
        .sr-agent-tools-preview {
          margin-left: auto; min-width: 0; max-width: 56%;
          overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
          color: rgba(255,255,255,.32); font-size: 9.5px; font-weight: 400;
        }
        .sr-agent-tools-body {
          display: grid; gap: 7px;
          padding: 0 8px 8px;
        }
        .sr-agent-tool {
          padding: 11px 13px; border-radius: 10px;
          border: 1px solid rgba(96,165,250,.18);
          background: rgba(30,41,59,.5);
          color: var(--text-secondary); font-size: 11px; line-height: 1.7;
        }
        .sr-agent-tool-title {
          margin-bottom: 5px; color: #7dd3fc; font-weight: 650;
        }
        .sr-agent-thinking {
          display: inline-flex; align-items: center; gap: 9px;
          padding: 8px 12px; border-radius: 10px;
          color: rgba(255,255,255,.48); font-size: 12px;
          background: rgba(255,255,255,.025);
        }
        .sr-agent-thinking-dot {
          width: 7px; height: 7px; border-radius: 50%; background: #22d3ee;
          animation: srPulse 1s ease-in-out infinite;
        }
        .sr-agent-error-toast {
          position: absolute; z-index: 9; top: 76px; left: 50%;
          width: min(680px, calc(100% - 32px));
          transform: translateX(-50%);
          display: flex; align-items: flex-start; gap: 9px;
          padding: 10px 11px 10px 13px; border-radius: 11px;
          border: 1px solid rgba(248,113,113,.24);
          background: rgba(43,21,25,.94);
          color: #fecaca; font-size: 12px; line-height: 1.55;
          box-shadow: 0 14px 38px rgba(0,0,0,.32);
          backdrop-filter: blur(14px);
          animation: srAgentToastIn 180ms ease both;
        }
        .sr-agent-error-toast span { flex: 1 1 auto; min-width: 0; }
        .sr-agent-error-toast button {
          flex: 0 0 auto; width: 22px; height: 22px;
          display: grid; place-items: center; border-radius: 6px;
          color: #fca5a5; cursor: pointer;
          border: 1px solid rgba(248,113,113,.16);
          background: rgba(248,113,113,.06);
        }
        @keyframes srAgentToastIn {
          from { opacity: 0; transform: translate(-50%,-6px); }
          to { opacity: 1; transform: translate(-50%,0); }
        }
        .sr-agent-composer-zone {
          flex: 0 0 auto; padding: 10px 0 max(14px, env(safe-area-inset-bottom));
        }
        .sr-agent-archived-bar {
          flex: 0 0 auto; display: flex; align-items: center; gap: 8px;
          margin-bottom: 7px; padding: 8px 11px; border-radius: 10px;
          color: #fde68a; font-size: 11px;
          border: 1px solid rgba(251,191,36,.2);
          background: rgba(251,191,36,.07);
        }
        .sr-agent-archived-bar span { flex: 1; }
        .sr-agent-archived-bar button {
          display: inline-flex; align-items: center; gap: 5px;
          padding: 5px 8px; border-radius: 7px; cursor: pointer;
          color: #fde68a; font-size: 10.5px;
          border: 1px solid rgba(251,191,36,.24);
          background: rgba(251,191,36,.07);
        }
        .sr-agent-composer {
          border-radius: 18px; overflow: hidden;
          border: 1px solid rgba(255,255,255,.11);
          background: #1b2029;
          box-shadow: 0 18px 55px rgba(0,0,0,.28);
          transition: border-color .2s, box-shadow .2s;
          position: relative;
        }
        .sr-agent-composer.is-dragging {
          border-color: rgba(34,211,238,.58);
          box-shadow: 0 18px 55px rgba(0,0,0,.3), 0 0 0 4px rgba(34,211,238,.08);
        }
        .sr-agent-composer.is-archived { opacity: .58; }
        .sr-agent-drop-hint {
          position: absolute; inset: 7px; z-index: 4;
          display: flex; align-items: center; justify-content: center; gap: 8px;
          border: 1px dashed rgba(34,211,238,.52); border-radius: 13px;
          color: #a5f3fc; background: rgba(15,23,42,.88);
          backdrop-filter: blur(8px); font-size: 12px; pointer-events: none;
        }
        .sr-agent-attachments {
          display: flex; gap: 8px; flex-wrap: wrap; padding: 11px 12px 0;
        }
        .sr-agent-attachment {
          position: relative; width: 66px; height: 66px;
          border-radius: 10px; overflow: hidden;
          border: 1px solid rgba(148,163,184,.22);
          background: #0b0f15;
        }
        .sr-agent-attachment img {
          width: 100%; height: 100%; object-fit: cover;
        }
        .sr-agent-attachment button {
          position: absolute; top: 3px; right: 3px;
          width: 20px; height: 20px; display: grid; place-items: center;
          border-radius: 50%; cursor: pointer; color: #fff;
          border: 1px solid rgba(255,255,255,.25);
          background: rgba(0,0,0,.7);
        }
        .sr-agent-uploading {
          position: absolute; inset: 0; display: grid; place-items: center;
          color: #a5f3fc; background: rgba(5,10,18,.64);
          backdrop-filter: blur(2px);
        }
        .sr-agent-composer:focus-within {
          border-color: rgba(34,211,238,.34);
          box-shadow: 0 18px 55px rgba(0,0,0,.3), 0 0 0 3px rgba(34,211,238,.05);
        }
        .sr-agent-composer textarea {
          display: block; width: 100%; min-height: 58px; max-height: 154px;
          resize: none; border: 0; outline: 0; padding: 16px 16px 6px;
          color: #edf4ff; background: transparent;
          caret-color: #7dd3fc;
          font-size: 14px; line-height: 1.55;
          field-sizing: content;
        }
        .sr-agent-composer textarea::placeholder { color: #748299; }
        .sr-agent-composer textarea:disabled { cursor: not-allowed; }
        .sr-agent-composer-bar {
          display: flex; align-items: center; gap: 7px; padding: 7px 9px 9px;
        }
        .sr-agent-composer-bar button { cursor: pointer; }
        .sr-agent-round-btn {
          width: 32px; height: 32px; display: grid; place-items: center;
          border-radius: 50%; border: 1px solid rgba(255,255,255,.1);
          color: rgba(255,255,255,.6); background: rgba(255,255,255,.035);
        }
        .sr-agent-round-btn:disabled { opacity: .35; cursor: not-allowed; }
        .sr-agent-capability-chip,
        .sr-agent-model-chip {
          display: inline-flex; align-items: center; gap: 6px;
          height: 30px; padding: 0 10px; border-radius: 999px;
          color: rgba(255,255,255,.57); font-size: 10.5px;
          border: 1px solid rgba(255,255,255,.075);
          background: rgba(255,255,255,.025);
        }
        .sr-agent-model-chip { margin-left: auto; color: rgba(255,255,255,.4); }
        .sr-agent-send {
          width: 36px; height: 36px; display: grid; place-items: center;
          border-radius: 50%; border: 0; color: #071014;
          background: #60a5fa;
          box-shadow: 0 6px 18px rgba(96,165,250,.22);
          transition: transform .2s, opacity .2s;
        }
        .sr-agent-send:hover:not(:disabled) { transform: translateY(-1px) scale(1.03); }
        .sr-agent-send:disabled { opacity: .35; cursor: not-allowed; }
        .sr-agent-footnote {
          padding-top: 7px; text-align: center;
          color: #66758b; font-size: 9.5px;
        }
        .sr-underlying { transition: opacity .2s, transform .2s; }
        .sr-underlying-hidden {
          position: fixed; inset: 0; visibility: hidden;
          pointer-events: none; opacity: 0;
        }
        .sr-underlying-exiting {
          animation: srUnderlyingReveal 460ms cubic-bezier(.4,0,.2,1) both;
        }
        @keyframes srUnderlyingReveal {
          from { opacity: .55; transform: scale(.988); }
          to { opacity: 1; transform: scale(1); }
        }
        @media (max-width: 640px) {
          .sr-agent-header { padding: 12px 14px; }
          .sr-agent-error-toast { top: 66px; }
          .sr-agent-caption,
          .sr-agent-head-actions button:not(.sr-agent-exit):not(.sr-agent-history-trigger) {
            display: none;
          }
          .sr-agent-exit { padding: 7px 9px !important; font-size: 0 !important; }
          .sr-agent-exit svg { width: 17px; height: 17px; }
          .sr-agent-main { padding: 0 12px; }
          .sr-agent-conversation { padding-top: 22px; }
          .sr-agent-suggestions { grid-template-columns: 1fr; }
          .sr-agent-question { max-width: 88%; }
          .sr-agent-welcome h1 { font-size: 26px; }
          .sr-agent-enter-title { font-size: clamp(29px, 10vw, 44px); }
        }
        @media (prefers-reduced-motion: reduce) {
          .sr-agent-enter,
          .sr-agent-enter-glow,
          .sr-agent-enter-title,
          .sr-agent-enter-title span,
          .sr-agent-enter-sub,
          .sr-agent-stage,
          .sr-agent-stage[data-phase="exiting"],
          .sr-underlying-exiting {
            animation-duration: 120ms !important;
            animation-iteration-count: 1 !important;
          }
          .sr-agent-enter-title span { filter: none; }
        }

        .sr-immerse-cover {
          position: fixed; inset: 0; z-index: 99999;
          display: flex; align-items: center; justify-content: center;
          background: #0f1419; opacity: 1;
          transition: opacity 0.3s ease;
        }
        .sr-immerse-cover.hidden { opacity: 0; pointer-events: none; }
        .sr-immerse-sweep {
          position: absolute; inset: 0; background: var(--accent-primary);
          z-index: 100; pointer-events: none;
          transform: translateX(-100%);
        }
        .sr-immerse-sweep.sweeping {
          transform: translateX(0);
          transition: transform 0.8s ease-in-out;
        }
        .sr-immerse-bar-wrap {
          position: absolute; left: 0; top: 0; height: 100%; width: 8px;
          background: rgba(255,255,255,.1);
        }
        .sr-immerse-bar {
          position: absolute; left: 0; top: 0; width: 100%;
          background: var(--accent-primary);
          transition: height 0.08s;
        }
        .sr-immerse-core {
          position: relative; z-index: 110; text-align: center;
          font-family: ui-monospace, 'Cascadia Mono', Consolas, 'Courier New', monospace;
        }
        .sr-immerse-core .site { font-size: 3rem; font-weight: 700; letter-spacing: .15em; color: #fff; }
        .sr-immerse-core .pct { font-size: 1.5rem; font-weight: 700; letter-spacing: .05em; color: var(--accent-primary); margin-top: 8px; }
        .sr-immerse-core .status { display: flex; align-items: center; justify-content: center; gap: 8px; margin-top: 8px; }
        .sr-immerse-core .dot { width: 6px; height: 6px; border-radius: 50%; background: var(--accent-primary); animation: srPulse 1s ease-in-out infinite; }
        .sr-immerse-core .status-text { font-size: 12px; letter-spacing: .2em; color: rgba(255,255,255,.6); }
        @keyframes srPulse { 0%, 100% { opacity: .3; } 50% { opacity: 1; } }

        .sr-immerse-overlay {
          position: fixed; inset: 0; z-index: 9999;
          background: var(--bg-page);
          overflow-y: auto;
        }
        .sr-immerse-inner { max-width: 960px; margin: 0 auto; padding: 40px 24px; position: relative; z-index: 1; }

        /* 沉浸模式背景网格 */
        .sr-immerse-grid {
          position: fixed; inset: 0; z-index: 0; pointer-events: none;
          background-image:
            linear-gradient(rgba(88,166,255,.04) 1px, transparent 1px),
            linear-gradient(90deg, rgba(88,166,255,.04) 1px, transparent 1px);
          background-size: 40px 40px;
        }
        /* 沉浸模式 HUD 四角 */
        .sr-immerse-hud {
          position: fixed; width: 30px; height: 30px; pointer-events: none; z-index: 1; opacity: 0.5;
        }
        .sr-immerse-hud.tl { top: 12px; left: 12px; border-top: 1px solid var(--accent-primary); border-left: 1px solid var(--accent-primary); }
        .sr-immerse-hud.tr { top: 12px; right: 12px; border-top: 1px solid var(--accent-primary); border-right: 1px solid var(--accent-primary); }
        .sr-immerse-hud.bl { bottom: 12px; left: 12px; border-bottom: 1px solid var(--accent-primary); border-left: 1px solid var(--accent-primary); }
        .sr-immerse-hud.br { bottom: 12px; right: 12px; border-bottom: 1px solid var(--accent-primary); border-right: 1px solid var(--accent-primary); }
        /* 沉浸模式扫描线 */
        .sr-immerse-scan-v {
          position: fixed; top: 0; left: 0; width: 1px; height: 100vh;
          background: linear-gradient(180deg, transparent 0%, var(--accent-primary) 50%, transparent 100%);
          opacity: 0.12; z-index: 1; pointer-events: none;
          animation: srScanV 10s linear infinite;
        }
        @keyframes srScanV { 0% { left: 0; } 100% { left: 100vw; } }
        .sr-immerse-scan-h {
          position: fixed; top: 0; left: 0; width: 100vw; height: 1px;
          background: linear-gradient(90deg, transparent 0%, var(--accent-primary) 50%, transparent 100%);
          opacity: 0.08; z-index: 1; pointer-events: none;
          animation: srScanH 8s linear infinite;
        }
        @keyframes srScanH { 0% { top: 0; } 100% { top: 100vh; } }

        /* 数据总览 KPI 增强 */
        .sr-kpi-grid { display: grid; gap: 12px; grid-template-columns: repeat(4, 1fr); margin-bottom: 16px; }
        @media (max-width: 640px) { .sr-kpi-grid { grid-template-columns: repeat(2, 1fr); } }
        .sr-kpi-card {
          text-align: center; padding: 16px 12px; border-radius: 10px;
          border: 1px solid var(--border-color); background: var(--bg-surface);
          transition: all .3s;
        }
        .sr-kpi-card:hover { border-color: var(--accent-primary); transform: translateY(-2px); }
        .sr-kpi-card .kpi-val {
          font-size: 28px; font-weight: 700; font-family: ui-monospace, 'Cascadia Mono', Consolas, 'Courier New', monospace;
          background: linear-gradient(135deg, #22d3ee, #a78bfa);
          -webkit-background-clip: text; -webkit-text-fill-color: transparent; background-clip: text;
        }
        .sr-kpi-card .kpi-lbl { font-size: 11px; color: var(--text-muted); margin-top: 4px; }

        /* AI 多轮会话：每轮左侧一条细竖线做分隔，流式输出末尾一个闪烁光标 */
        .sr-turn {
          border-left: 2px solid color-mix(in srgb, var(--accent-primary) 35%, transparent);
          padding-left: 12px;
        }
        .sr-caret {
          display: inline-block; width: 7px; height: 14px; margin-left: 2px;
          vertical-align: -2px; background: var(--accent-primary);
          animation: srCaret 1s steps(2, start) infinite;
        }
        @keyframes srCaret { 0%, 100% { opacity: 1; } 50% { opacity: 0; } }

        /* AI 回答排版（MarkdownLite 渲染出的元素） */
        .sr-md { font-size: 14px; line-height: 1.75; color: var(--text-primary); word-break: break-word; }
        .sr-md > :first-child { margin-top: 0 !important; }
        .sr-md > :last-child { margin-bottom: 0 !important; }
        .sr-md p { margin: 0 0 10px; }
        .sr-md h1, .sr-md h2, .sr-md h3, .sr-md h4 { margin: 16px 0 8px; font-weight: 700; line-height: 1.4; }
        .sr-md h1 { font-size: 19px; }
        .sr-md h2 { font-size: 17px; }
        .sr-md h3 { font-size: 15px; padding-left: 8px; border-left: 3px solid var(--accent-primary); }
        .sr-md h4 { font-size: 14px; color: var(--text-secondary); }
        .sr-md ul, .sr-md ol { margin: 0 0 10px; padding-left: 20px; }
        .sr-md ul { list-style: disc; }
        .sr-md ol { list-style: decimal; }
        .sr-md li { margin: 3px 0; }
        .sr-md li::marker { color: var(--accent-primary); }
        .sr-md strong { font-weight: 700; }
        .sr-md em { color: var(--text-secondary); }
        .sr-md .sr-md-code {
          padding: 1px 5px; border-radius: 4px; font-size: 12.5px;
          font-family: ui-monospace, 'Cascadia Mono', Consolas, 'Courier New', monospace;
          background: color-mix(in srgb, var(--accent-primary) 12%, transparent);
          color: var(--accent-primary);
        }
        .sr-md pre {
          margin: 0 0 10px; padding: 10px 12px; border-radius: 8px; overflow-x: auto;
          border: 1px solid var(--border-color);
          background: color-mix(in srgb, var(--bg-page) 85%, #000);
        }
        .sr-md pre code {
          font-size: 12.5px; line-height: 1.6; white-space: pre;
          font-family: ui-monospace, 'Cascadia Mono', Consolas, 'Courier New', monospace;
        }
        .sr-md blockquote {
          margin: 0 0 10px; padding: 6px 12px; border-radius: 0 6px 6px 0;
          border-left: 3px solid color-mix(in srgb, var(--accent-secondary) 60%, transparent);
          background: color-mix(in srgb, var(--accent-secondary) 8%, transparent);
          color: var(--text-secondary);
        }
        .sr-md hr { margin: 14px 0; border: none; border-top: 1px dashed var(--border-color); }
        .sr-md a { color: var(--accent-primary); text-decoration: underline; }
        .sr-md-tablewrap { margin: 0 0 10px; overflow-x: auto; }
        .sr-md table { width: 100%; border-collapse: collapse; font-size: 13px; }
        .sr-md th, .sr-md td {
          border: 1px solid var(--border-color); padding: 6px 10px;
          text-align: left; vertical-align: top;
        }
        .sr-md th { background: color-mix(in srgb, var(--accent-primary) 10%, transparent); font-weight: 600; }

        /* 会话滚动区：限高 + 内置滚轮，回答再长也不会一直把页面往下顶 */
        .sr-conv {
          max-height: min(60vh, 480px);
          overflow-y: auto;
          overscroll-behavior: contain;
          padding-right: 8px;
          scrollbar-width: thin;
        }
        .sr-conv::-webkit-scrollbar-thumb { background: color-mix(in srgb, var(--accent-primary) 45%, transparent); }
        .sr-conv::-webkit-scrollbar-thumb:hover { background: var(--accent-primary); }

        /* 能力清单弹层 */
        .sr-caps-overlay {
          position: fixed; inset: 0; z-index: 100000;
          background: rgba(0,0,0,.55); backdrop-filter: blur(4px);
          display: flex; align-items: center; justify-content: center; padding: 24px;
        }
        .sr-caps-panel {
          width: min(880px, 100%); max-height: 84vh; overflow-y: auto;
          background: var(--bg-surface);
          border: 1px solid color-mix(in srgb, var(--accent-primary) 45%, transparent);
          border-radius: 14px; padding: 20px;
          box-shadow: 0 24px 60px -20px var(--glow-color);
        }
      `}</style>

      {/* 沉浸模式按钮 + LLM 开关 */}
      {immersivePhase === "closed" && (
        <div className="sr-toolbar">
          <button
            ref={enterButtonRef}
            type="button"
            className={`sr-tb-btn ${llmMode ? "on" : "off"}`}
            onClick={() => setLlmMode(!llmMode)}
            title="AI 问答：内部数据检索 + DeepSeek 通用问答"
            aria-pressed={llmMode}
          >
            <Brain className="w-3.5 h-3.5" /> AI问答 {llmMode ? "ON" : "OFF"}
          </button>
          <button
            type="button"
            className="sr-tb-btn"
            onClick={() => openCapabilities()}
            title="查看小汇能回答哪些问题"
          >
            <ListChecks className="w-3.5 h-3.5" /> 能力清单
          </button>
          <button
            type="button"
            className="sr-tb-btn"
            onClick={enterImmerse}
            title="沉浸模式 - 无侧边栏全屏搜索"
          >
            <Maximize2 className="w-3.5 h-3.5" /> 沉浸模式
          </button>
        </div>
      )}

      {/* 搜索 Hero */}
      <div className="sr-hero">
        <h1 ref={titleRef} data-artistic-title>
          {"小汇智能搜索".split("").map((char, index) => (
            <span
              key={`${char}-${index}`}
              className="sr-artistic"
              style={{
                animationDelay: `${index * 0.3}s`,
                color: ARTISTIC_COLORS[index % ARTISTIC_COLORS.length],
              }}
            >
              {char}
            </span>
          ))}
        </h1>
        <p className="sub">自然语言查询 · 聚合搜索 · 门户应用 · 虚拟机 · 数据源</p>

        <div className="sr-box">
          <input
            className="input flex-1"
            placeholder="输入关键词搜索，如：领星、ASIN、虚拟机、监控..."
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            onKeyDown={handleKeyDown}
            autoFocus
          />
          <button className="btn-primary" onClick={() => doSearch()} disabled={loading}>
            {loading ? <Loader2 className="w-5 h-5 animate-spin" /> : <Search className="w-5 h-5" />}
            {loading ? "搜索中" : "搜索"}
          </button>
        </div>

        <div className="flex flex-wrap gap-1.5 max-w-[720px] mx-auto mt-3 justify-center">
          {QUICK_TAGS.map((t) => (
            <button
              key={t}
              type="button"
              className="text-xs px-3 py-1 rounded-full border transition-colors"
              style={{ borderColor: "var(--border-color)", color: "var(--text-muted)", background: "transparent" }}
              // 显式把标签值传进去：setQuery 是异步的，直接调 doSearch()
              // 拿到的是上一次渲染的 query（点第一次会搜到空查询）
              onClick={() => { setQuery(t); doSearch(t); }}
            >
              {t}
            </button>
          ))}
        </div>
      </div>

      {err && (
        <div className="panel p-4" style={{ borderColor: "color-mix(in srgb, var(--accent-danger) 40%, transparent)", color: "var(--accent-danger)" }}>
          {err}
        </div>
      )}

      {/* 统计栏 / 数据总览 */}
      {results && (
        <div className="sr-kpi-grid">
          <div className="sr-kpi-card"><div className="kpi-val">{total}</div><div className="kpi-lbl">总结果</div></div>
          <div className="sr-kpi-card"><div className="kpi-val">{results.apps.length}</div><div className="kpi-lbl">应用</div></div>
          <div className="sr-kpi-card"><div className="kpi-val">{results.vms.length}</div><div className="kpi-lbl">虚拟机</div></div>
          <div className="sr-kpi-card"><div className="kpi-val">{results.external.length}</div><div className="kpi-lbl">外部数据</div></div>
        </div>
      )}

      {/* 加载中 */}
      {loading && !streaming && (
        <div className="text-center py-8" style={{ color: "var(--text-muted)" }}>
          <Loader2 className="w-6 h-6 animate-spin mx-auto mb-2" />
          <span className="text-sm">正在搜索...</span>
        </div>
      )}

      {/* AI 会话（多轮）：历史轮次 + 正在流式输出的当前轮 */}
      {(turns.length > 0 || streaming) && (
        <div className="panel p-5 animate-fade-in" style={{ borderColor: "var(--accent-primary)", background: "color-mix(in srgb, var(--accent-primary) 5%, var(--bg-surface))" }}>
          <div className="flex items-center gap-2 mb-3 flex-wrap">
            <Sparkles className="w-5 h-5" style={{ color: "var(--accent-primary)" }} />
            <span
              className="text-sm font-semibold"
              title="追问会带上最近几轮对话作为上下文（默认最近 3 轮，可用环境变量 LLM_HISTORY_MAX_TURNS 调整）"
            >
              AI 智能问答
            </span>
            <span className="badge text-xs" style={{ background: "color-mix(in srgb, var(--accent-primary) 15%, transparent)", color: "var(--accent-primary)", border: "none" }}>DeepSeek</span>
            {turns.length > 1 && (
              <span className="text-xs" style={{ color: "var(--text-muted)" }}>共 {turns.length} 轮</span>
            )}
            {(turns.length > 0 || streaming) && (
              <button
                type="button"
                className="text-xs ml-auto px-2 py-1 rounded-md transition-colors"
                style={{ color: "var(--text-muted)", border: "1px solid var(--border-color)", background: "transparent" }}
                onClick={startNewConversation}
                title="清空会话历史，开始新话题"
              >
                新对话
              </button>
            )}
          </div>

          {/* 会话区：固定最大高度 + 内置滚轮，回答再长也不会把页面一直往下顶 */}
          <div ref={convRef} onScroll={onConvScroll} className="sr-conv space-y-4">
            {turns.map((t, i) => (
              <div key={i} className="sr-turn">
                <div className="text-xs mb-1" style={{ color: "var(--text-muted)" }}>{t.q}</div>
                <MarkdownLite text={t.answer} />
                {t.mode && <div className="mt-2"><ModeChip mode={t.mode} /></div>}
              </div>
            ))}

            {streaming && (
              <div className="sr-turn">
                <div className="text-xs mb-1" style={{ color: "var(--text-muted)" }}>{streamQ}</div>
                {streamText ? (
                  <MarkdownLite text={streamText} cursor={<span className="sr-caret" />} />
                ) : (
                  <div className="space-y-2">
                    <div className="flex items-center gap-2 text-sm" style={{ color: "var(--text-muted)" }}>
                      <Loader2 className="w-4 h-4 animate-spin" />
                      {LLM_STAGES[stage]}
                    </div>
                    <div className="space-y-1.5">
                      {[...Array(2)].map((_, i) => (
                        <div key={i} className="h-3 rounded animate-pulse" style={{ background: "color-mix(in srgb, var(--accent-primary) 10%, transparent)", width: `${80 - i * 20}%` }} />
                      ))}
                    </div>
                  </div>
                )}
              </div>
            )}
          </div>
        </div>
      )}

      {/* AI 链路异常 / 未配置提示 */}
      {llmNote && !streaming && (
        <div className="panel p-3 text-xs" style={{ borderColor: "color-mix(in srgb, var(--accent-warn) 40%, transparent)", color: "var(--text-muted)" }}>
          {llmNote}
        </div>
      )}

      {/* 经营分析工具结果（period-profit 接口） */}
      {analysis.length > 0 && (
        <div>
          <h3 className="text-sm font-semibold mb-3 flex items-center gap-2" style={{ color: "var(--text-primary)" }}>
            <TrendingUp className="w-4 h-4" style={{ color: "var(--accent-green)" }} /> 经营数据
          </h3>
          <div className="space-y-2">
            {analysis.map((item) => (
              <AnalysisCard key={`${item.asin}-${item.period}`} item={item} />
            ))}
          </div>
        </div>
      )}
      {analysisError && !analysis.length && (
        <div className="panel p-3 text-xs" style={{ borderColor: "color-mix(in srgb, var(--accent-warn) 40%, transparent)", color: "var(--text-muted)" }}>
          经营分析未取到数据：{analysisError}
        </div>
      )}

      {/* 自动补货决策系统只读查询结果 */}
      {toolResults.length > 0 && (
        <div>
          <h3 className="text-sm font-semibold mb-3 flex items-center gap-2" style={{ color: "var(--text-primary)" }}>
            <ClipboardList className="w-4 h-4" style={{ color: "var(--accent-secondary)" }} /> 补货决策数据
          </h3>
          <div className="space-y-2">
            {toolResults.map((t, i) => (
              <div key={`${t.tool}-${i}`} className="panel hud p-4">
                <div className="text-sm font-semibold mb-2" style={{ color: "var(--text-primary)" }}>{t.title}</div>
                <div className="space-y-1">
                  {t.lines.map((line, j) => (
                    <div key={j} className="text-xs leading-relaxed" style={{ color: "var(--text-secondary)" }}>{line}</div>
                  ))}
                </div>
              </div>
            ))}
          </div>
        </div>
      )}
      {toolError && !toolResults.length && (
        <div className="panel p-3 text-xs" style={{ borderColor: "color-mix(in srgb, var(--accent-warn) 40%, transparent)", color: "var(--text-muted)" }}>
          补货决策查询未取到数据：{toolError}
        </div>
      )}

      {/* 应用结果 */}
      {results && results.apps.length > 0 && (
        <div>
          <h3 className="text-sm font-semibold mb-3 flex items-center gap-2" style={{ color: "var(--text-primary)" }}>
            <Zap className="w-4 h-4" style={{ color: "var(--accent-green)" }} /> 应用
          </h3>
          <div>
            {results.apps.map((a) => (
              <div key={a.id} className="sr-result-item" onClick={() => router.push(`/apps/${a.id}`)}>
                <div className="sr-icon">{a.icon || "📦"}</div>
                <div className="sr-info">
                  <div className="sr-title">{a.name}</div>
                  <div className="sr-meta">
                    {a.category && <span className="badge text-xs">{a.category}</span>}
                    <span className="text-xs" style={{ color: "var(--text-muted)" }}>{a.url}</span>
                  </div>
                </div>
                <ArrowRight className="w-4 h-4" style={{ color: "var(--text-muted)", flexShrink: 0 }} />
              </div>
            ))}
          </div>
        </div>
      )}

      {/* 虚拟机结果 */}
      {results && results.vms.length > 0 && (
        <div>
          <h3 className="text-sm font-semibold mb-3 flex items-center gap-2" style={{ color: "var(--text-primary)" }}>
            <Monitor className="w-4 h-4" style={{ color: "var(--accent-warn)" }} /> 虚拟机
          </h3>
          <div>
            {results.vms.map((vm) => (
              <div key={vm.id} className="sr-result-item" onClick={() => connectVM(vm)}>
                <div className="sr-icon">
                  <Server className="w-6 h-6" style={{ color: "var(--accent-warn)" }} />
                </div>
                <div className="sr-info">
                  <div className="sr-title">{vm.name}</div>
                  <div className="sr-meta">
                    <span className="font-mono text-xs" style={{ color: "var(--accent-primary)" }}>{vm.ip}:{vm.port}</span>
                    {vm.description && <span className="text-xs" style={{ color: "var(--text-muted)" }}>{vm.description}</span>}
                  </div>
                </div>
                <Monitor className="w-4 h-4" style={{ color: "var(--accent-warn)", flexShrink: 0 }} />
              </div>
            ))}
          </div>
        </div>
      )}

      {/* 外部数据结果 */}
      {results && results.external.length > 0 && (
        <div>
          <h3 className="text-sm font-semibold mb-3 flex items-center gap-2" style={{ color: "var(--text-primary)" }}>
            <ExternalLink className="w-4 h-4" style={{ color: "var(--accent-secondary)" }} /> 外部数据
          </h3>
          <div className="space-y-2">
            {results.external.map((item, i) => (
              <div key={i} className="panel hud p-3 text-sm">
                <div className="flex items-center gap-2 mb-1">
                  <span className="badge primary text-xs">{item.source}</span>
                  {item.fetch_date && <span className="text-xs" style={{ color: "var(--text-muted)" }}>{item.fetch_date}</span>}
                </div>
                {item.data_preview ? (
                  <div className="text-xs font-mono p-2 rounded-lg overflow-auto max-h-32" style={{ background: "var(--bg-surface-2)", color: "var(--text-secondary)" }}>
                    {item.data_preview}
                  </div>
                ) : item.api_url ? (
                  <div className="text-xs truncate" style={{ color: "var(--text-muted)" }}>{item.api_url}</div>
                ) : null}
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );

  return (
    <>
      {/* 进入沉浸：彩色标题左到右逐字浮现 */}
      {immersivePhase === "entering" && (
        <div className="sr-agent-enter" aria-hidden>
          <div className="sr-agent-enter-glow" />
          <div className="sr-agent-enter-title">
            {"小汇智能搜索".split("").map((char, index) => (
              <span
                key={`${char}-${index}`}
                style={{ animationDelay: `${index * 28}ms` }}
              >
                {char}
              </span>
            ))}
          </div>
          <div className="sr-agent-enter-sub">智能体在线问答</div>
        </div>
      )}

      {/* 沉浸式智能体 */}
      {(immersivePhase === "open" || immersivePhase === "exiting") && (
        <section
          className={`sr-agent-stage ${
            agentTurns.length === 0 &&
            !agentLoading &&
            !agentConversationLoading
              ? "is-welcome"
              : ""
          }`}
          data-phase={immersivePhase}
          role="dialog"
          aria-modal="true"
          aria-label="小汇智能体在线问答"
        >
          <div className="sr-agent-ambient" />
          <header className="sr-agent-header">
            <div className="sr-agent-brand">
              <span className="sr-agent-mark">
                <Sparkles className="h-4 w-4" />
              </span>
              <div>
                <div className="sr-agent-name">小汇智能体</div>
                <div className="sr-agent-caption">DeepSeek · 门户工具增强</div>
              </div>
            </div>
            {agentConversationTitle && (
              <div
                className="sr-agent-session-title"
                title={agentConversationTitle}
              >
                {agentConversationTitle}
              </div>
            )}
            <div className="sr-agent-head-actions">
              <button
                type="button"
                className="sr-agent-history-trigger"
                onClick={() => setHistoryOpen(true)}
                title="账号级历史会话"
              >
                <History className="h-4 w-4" />
                历史
              </button>
              {(agentTurns.length > 0 || agentConversationId) && (
                <button type="button" onClick={startNewAgentConversation}>
                  新对话
                </button>
              )}
              <button type="button" onClick={() => openCapabilities()}>
                能力清单
              </button>
              <button
                type="button"
                className="sr-agent-exit"
                onClick={exitImmerse}
                title="退出沉浸模式（Esc）"
              >
                <Minimize2 className="h-4 w-4" />
                退出沉浸
              </button>
            </div>
          </header>

          <main className="sr-agent-main">
            <div ref={agentConvRef} className="sr-agent-conversation">
              {agentConversationLoading && agentTurns.length === 0 && (
                <div className="sr-agent-thinking">
                  <Loader2 className="h-4 w-4 animate-spin" />
                  <span>正在加载历史会话…</span>
                </div>
              )}
              {agentMessagesHasMore && !agentLoading && (
                <button
                  type="button"
                  className="sr-agent-load-older"
                  disabled={agentConversationLoading}
                  onClick={() => void loadOlderMessages()}
                >
                  {agentConversationLoading ? (
                    <Loader2 className="h-3.5 w-3.5 animate-spin" />
                  ) : (
                    <History className="h-3.5 w-3.5" />
                  )}
                  加载更早消息
                </button>
              )}
              {agentTurns.length === 0 &&
                !agentLoading &&
                !agentConversationLoading && (
                <div className="sr-agent-welcome">
                  <div className="sr-agent-welcome-mark">
                    <Sparkles className="h-7 w-7" />
                  </div>
                  <h1>你想了解什么？</h1>
                  <p>我可以查询门户、补货、利润和接口，也可以正常回答通用问题。</p>
                  <div className="sr-agent-suggestions">
                    {[
                      "B0FH2HJBYQ 现在要不要补货？",
                      "查近三天采购计划",
                      "查询区间毛利润和毛利率",
                      "FBA库存列表接口怎么用",
                    ].map((item) => (
                      <button
                        type="button"
                        key={item}
                        onClick={() => void submitAgentMessage(item)}
                      >
                        <ArrowRight className="h-4 w-4" />
                        <span>{item}</span>
                      </button>
                    ))}
                  </div>
                </div>
                )}

              {agentTurns.map((turn, index) => (
                <div className="sr-agent-turn" key={`${turn.q}-${index}`}>
                  <div className="sr-agent-question">{turn.q}</div>
                  <div className="sr-agent-answer">
                    {turn.images && turn.images.length > 0 && (
                      <div className="sr-agent-images">
                        {turn.images.map((image, imageIndex) => (
                          <img
                            key={`${turn.q}-${imageIndex}`}
                            src={image}
                            alt={`用户上传图片 ${imageIndex + 1}`}
                          />
                        ))}
                      </div>
                    )}
                    <MarkdownLite text={turn.answer} />
                    <ToolRecordGroup tools={turn.tools} />
                    <div className="sr-agent-answer-meta">
                      <ModeChip mode={turn.mode} />
                      <button
                        type="button"
                        className="sr-agent-copy-btn"
                        onClick={() => void copyAgentTurn(turn, index)}
                        title="复制本轮问题、回答和工具结果"
                      >
                        {copiedTurn === `turn-${index}` ? (
                          <Check className="h-3.5 w-3.5" />
                        ) : (
                          <Copy className="h-3.5 w-3.5" />
                        )}
                        {copiedTurn === `turn-${index}`
                          ? "已复制"
                          : "复制对话"}
                      </button>
                      {turn.error && <span>提示：{turn.error}</span>}
                    </div>
                  </div>
                </div>
              ))}

              {agentLoading && (
                <div className="sr-agent-turn">
                  <div className="sr-agent-question">{agentStreamQ}</div>
                  {agentStreamText ? (
                    <div className="sr-agent-answer">
                      {agentStreamImages.length > 0 && (
                        <div className="sr-agent-images">
                          {agentStreamImages.map((image, imageIndex) => (
                            <img
                              key={imageIndex}
                              src={image}
                              alt={`用户上传图片 ${imageIndex + 1}`}
                            />
                          ))}
                        </div>
                      )}
                      <MarkdownLite
                        text={agentStreamText}
                        cursor={<span className="sr-caret" />}
                      />
                      <ToolRecordGroup tools={agentTools} />
                    </div>
                  ) : (
                    <div className="sr-agent-thinking">
                      <span className="sr-agent-thinking-dot" />
                      <span>小汇正在理解问题并调用工具…</span>
                    </div>
                  )}
                </div>
              )}
            </div>

            {agentConversationArchived && (
              <div className="sr-agent-archived-bar">
                <Archive className="h-4 w-4" />
                <span>该会话已归档，恢复后可以继续提问。</span>
                <button
                  type="button"
                  onClick={() => void restoreCurrentConversation()}
                >
                  <ArchiveRestore className="h-3.5 w-3.5" />
                  恢复会话
                </button>
              </div>
            )}

            <div className="sr-agent-composer-zone">
              <div
                className={`sr-agent-composer ${
                  agentDragActive ? "is-dragging" : ""
                } ${agentConversationArchived ? "is-archived" : ""}`}
                onDragEnter={(event) => {
                  event.preventDefault();
                  setAgentDragActive(true);
                }}
                onDragOver={(event) => {
                  event.preventDefault();
                  setAgentDragActive(true);
                }}
                onDragLeave={(event) => {
                  if (event.currentTarget === event.target) {
                    setAgentDragActive(false);
                  }
                }}
                onDrop={handleAgentDrop}
              >
                {agentDragActive && (
                  <div className="sr-agent-drop-hint">
                    <Plus className="h-5 w-5" />
                    松开即可添加图片
                  </div>
                )}
                {agentImages.length > 0 && (
                  <div className="sr-agent-attachments">
                    {agentImages.map((image) => (
                      <div className="sr-agent-attachment" key={image.id}>
                        <img src={image.previewUrl} alt={image.name} />
                        {image.uploading && (
                          <span
                            className="sr-agent-uploading"
                            title="正在上传到 OSS"
                          >
                            <Loader2 className="h-4 w-4 animate-spin" />
                          </span>
                        )}
                        <button
                          type="button"
                          onClick={() => {
                            URL.revokeObjectURL(image.previewUrl);
                            setAgentImages((prev) =>
                              prev.filter((item) => item.id !== image.id)
                            );
                          }}
                          aria-label={`移除 ${image.name}`}
                        >
                          <X className="h-3.5 w-3.5" />
                        </button>
                      </div>
                    ))}
                  </div>
                )}
                <input
                  ref={agentFileRef}
                  type="file"
                  accept="image/png,image/jpeg,image/webp,image/gif"
                  multiple
                  hidden
                  onChange={handleAgentFiles}
                />
                <textarea
                  ref={agentInputRef}
                  value={agentInput}
                  rows={1}
                  placeholder="输入问题，支持直接粘贴图片，或使用下方快捷能力…"
                  onChange={(event) => setAgentInput(event.target.value)}
                  onKeyDown={handleAgentKeyDown}
                  onPaste={handleAgentPaste}
                  disabled={agentLoading || agentConversationArchived}
                />
                <div className="sr-agent-composer-bar">
                  <button
                    type="button"
                    className="sr-agent-round-btn"
                    onClick={() => agentFileRef.current?.click()}
                    disabled={agentConversationArchived}
                    title="添加图片"
                  >
                    <Plus className="h-5 w-5" />
                  </button>
                  <button
                    type="button"
                    className="sr-agent-capability-chip"
                    onClick={() => openCapabilities()}
                  >
                    <ListChecks className="h-4 w-4" />
                    能力
                  </button>
                  <span className="sr-agent-model-chip">
                    <Brain className="h-4 w-4" />
                    DeepSeek
                  </span>
                  <button
                    type="button"
                    className="sr-agent-send"
                    onClick={() => void submitAgentMessage()}
                    disabled={
                      (!agentInput.trim() && agentImages.length === 0) ||
                      agentLoading ||
                      agentConversationArchived ||
                      agentImages.some((image) => image.uploading)
                    }
                    title="发送（Enter），换行使用 Shift+Enter"
                  >
                    {agentLoading ? (
                      <Loader2 className="h-5 w-5 animate-spin" />
                    ) : (
                      <ArrowUp className="h-5 w-5" />
                    )}
                  </button>
                </div>
              </div>
              <div className="sr-agent-footnote">
                小汇可能调用门户和业务系统工具，请核对关键数据。
              </div>
            </div>
          </main>
          {historyOpen && (
            <>
              <button
                type="button"
                className="sr-history-backdrop"
                onClick={() => setHistoryOpen(false)}
                aria-label="关闭历史会话"
              />
              <aside className="sr-history-drawer" aria-label="历史会话">
                <div className="sr-history-head">
                  <h3>
                    <History className="h-4 w-4" />
                    历史会话
                  </h3>
                  <button
                    type="button"
                    className="sr-history-close"
                    onClick={() => setHistoryOpen(false)}
                    aria-label="关闭"
                  >
                    <X className="h-4 w-4" />
                  </button>
                </div>
                <button
                  type="button"
                  className="sr-history-new"
                  onClick={startNewAgentConversation}
                >
                  <Plus className="h-4 w-4" />
                  新建对话
                </button>
                <div className="sr-history-tabs">
                  <button
                    type="button"
                    className={historyScope === "active" ? "active" : ""}
                    onClick={() => setHistoryScope("active")}
                  >
                    最近会话
                  </button>
                  <button
                    type="button"
                    className={historyScope === "archived" ? "active" : ""}
                    onClick={() => setHistoryScope("archived")}
                  >
                    已归档
                  </button>
                </div>
                <form
                  className="sr-history-search"
                  onSubmit={(event) => {
                    event.preventDefault();
                    setAppliedHistoryQuery(historyQuery.trim());
                  }}
                >
                  <input
                    value={historyQuery}
                    onChange={(event) => setHistoryQuery(event.target.value)}
                    placeholder="搜索会话标题"
                    aria-label="搜索历史会话"
                  />
                  <button type="submit" aria-label="搜索">
                    <Search className="h-4 w-4" />
                  </button>
                </form>
                <div className="sr-history-list">
                  {historyLoading && (
                    <div className="sr-history-empty">
                      <Loader2 className="h-5 w-5 animate-spin mx-auto mb-2" />
                      正在加载历史会话…
                    </div>
                  )}
                  {!historyLoading && historyError && (
                    <div
                      className="sr-history-empty"
                      style={{ color: "#fca5a5" }}
                    >
                      {historyError}
                    </div>
                  )}
                  {!historyLoading &&
                    !historyError &&
                    historyItems.length === 0 && (
                      <div className="sr-history-empty">
                        <History className="h-7 w-7 mx-auto mb-2 opacity-45" />
                        {historyScope === "archived"
                          ? "暂无已归档会话"
                          : appliedHistoryQuery
                            ? "没有匹配的会话"
                            : "还没有历史会话"}
                      </div>
                    )}
                  {!historyLoading &&
                    !historyError &&
                    historyItems.map((conversation) => (
                      <div
                        key={conversation.id}
                        className={`sr-history-item ${
                          agentConversationId === conversation.id
                            ? "active"
                            : ""
                        }`}
                        role="button"
                        tabIndex={0}
                        onClick={() => void openConversation(conversation)}
                        onKeyDown={(event) => {
                          if (event.target !== event.currentTarget) return;
                          if (event.key === "Enter") {
                            void openConversation(conversation);
                          }
                        }}
                      >
                        <div className="sr-history-item-main">
                          <div className="sr-history-title">
                            {conversation.pinned && "📌 "}
                            {conversation.title}
                          </div>
                          <div className="sr-history-meta">
                            <span>{conversation.message_count} 条消息</span>
                            {conversation.last_message_at && (
                              <span>
                                {new Date(
                                  conversation.last_message_at
                                ).toLocaleString("zh-CN", {
                                  month: "2-digit",
                                  day: "2-digit",
                                  hour: "2-digit",
                                  minute: "2-digit",
                                })}
                              </span>
                            )}
                          </div>
                        </div>
                        <div className="sr-history-actions">
                          {!conversation.archived && (
                            <button
                              type="button"
                              title={
                                conversation.pinned ? "取消置顶" : "置顶"
                              }
                              onClick={(event) => {
                                event.stopPropagation();
                                void patchConversation(conversation, {
                                  pinned: !conversation.pinned,
                                });
                              }}
                            >
                              {conversation.pinned ? (
                                <PinOff className="h-3.5 w-3.5" />
                              ) : (
                                <Pin className="h-3.5 w-3.5" />
                              )}
                            </button>
                          )}
                          <button
                            type="button"
                            title="重命名"
                            onClick={(event) => {
                              event.stopPropagation();
                              void renameConversation(conversation);
                            }}
                          >
                            <Pencil className="h-3.5 w-3.5" />
                          </button>
                          <button
                            type="button"
                            title={
                              conversation.archived ? "恢复会话" : "归档"
                            }
                            onClick={(event) => {
                              event.stopPropagation();
                              void patchConversation(conversation, {
                                archived: !conversation.archived,
                              });
                            }}
                          >
                            {conversation.archived ? (
                              <ArchiveRestore className="h-3.5 w-3.5" />
                            ) : (
                              <Archive className="h-3.5 w-3.5" />
                            )}
                          </button>
                          <button
                            type="button"
                            className="danger"
                            title="删除"
                            onClick={(event) => {
                              event.stopPropagation();
                              void deleteConversation(conversation);
                            }}
                          >
                            <Trash2 className="h-3.5 w-3.5" />
                          </button>
                        </div>
                      </div>
                    ))}
                  {!historyLoading &&
                    !historyError &&
                    historyTotal > historyItems.length && (
                      <div className="sr-history-empty">
                        共 {historyTotal} 条，当前显示最近 {historyItems.length} 条
                      </div>
                    )}
                </div>
              </aside>
            </>
          )}
          {agentError && (
            <div className="sr-agent-error-toast" role="alert" aria-live="polite">
              <span>{agentError}</span>
              <button
                type="button"
                onClick={() => setAgentError(null)}
                aria-label="关闭错误提示"
              >
                <X className="h-3.5 w-3.5" />
              </button>
            </div>
          )}
        </section>
      )}

      {/* 普通内容始终保持挂载，确保页面内联样式不会在沉浸模式中卸载 */}
      <div
        className={`sr-underlying ${
          immersivePhase === "open" ||
          (initialImmersive && immersivePhase !== "closed")
            ? "sr-underlying-hidden"
            : ""
        } ${
          immersivePhase === "exiting" ? "sr-underlying-exiting" : ""
        }`}
        aria-hidden={immersivePhase !== "closed"}
      >
        {content}
      </div>

      {/* 能力清单弹层 */}
      {capsOpen && (
        <div className="sr-caps-overlay" onClick={() => setCapsOpen(false)}>
          <div className="sr-caps-panel" onClick={(e) => e.stopPropagation()}>
            <div className="flex items-start justify-between gap-3 mb-3">
              <div>
                <div className="text-base font-semibold flex items-center gap-2">
                  <ListChecks className="w-5 h-5" style={{ color: "var(--accent-primary)" }} />
                  小汇能力清单
                </div>
                <div className="text-xs mt-1" style={{ color: "var(--text-muted)" }}>
                  点示例可直接提问；说「运营决策类帮助」只会展开该类
                </div>
              </div>
              <button
                type="button"
                onClick={() => setCapsOpen(false)}
                style={{ color: "var(--text-muted)", background: "transparent", border: "none", cursor: "pointer" }}
                aria-label="关闭"
              >
                <X className="w-5 h-5" />
              </button>
            </div>

            {capsLoading && (
              <div className="text-sm py-6 text-center" style={{ color: "var(--text-muted)" }}>
                <Loader2 className="w-4 h-4 animate-spin inline mr-2" /> 正在加载能力清单…
              </div>
            )}

            {caps && (
              <>
                <div className="flex flex-wrap gap-1.5 mb-4">
                  <button
                    type="button"
                    className="text-xs px-3 py-1 rounded-full border"
                    style={!capsCategory
                      ? { borderColor: "var(--accent-primary)", color: "var(--accent-primary)", background: "color-mix(in srgb, var(--accent-primary) 12%, transparent)" }
                      : { borderColor: "var(--border-color)", color: "var(--text-muted)", background: "transparent" }}
                    onClick={() => setCapsCategory(null)}
                  >
                    全部
                  </button>
                  {caps.categories.map((c) => (
                    <button
                      key={c.key}
                      type="button"
                      className="text-xs px-3 py-1 rounded-full border"
                      style={capsCategory === c.key
                        ? { borderColor: "var(--accent-primary)", color: "var(--accent-primary)", background: "color-mix(in srgb, var(--accent-primary) 12%, transparent)" }
                        : { borderColor: "var(--border-color)", color: "var(--text-muted)", background: "transparent" }}
                      onClick={() => setCapsCategory(c.key)}
                    >
                      {c.name}
                    </button>
                  ))}
                </div>

                <div className="space-y-4">
                  {caps.categories
                    .filter((c) => !capsCategory || c.key === capsCategory)
                    .map((c) => (
                      <div key={c.key}>
                        <div className="text-sm font-semibold mb-2" style={{ color: "var(--text-primary)" }}>
                          {c.name}
                        </div>
                        <div className="space-y-2">
                          {c.items.map((it) => (
                            <div key={it.name} className="panel p-3">
                              <div className="text-sm font-medium">{it.name}</div>
                              <div className="text-xs mt-1" style={{ color: "var(--text-muted)" }}>{it.desc}</div>
                              <div className="flex flex-wrap gap-1.5 mt-2">
                                {it.examples.map((ex) => (
                                  <button
                                    key={ex}
                                    type="button"
                                    className="text-xs px-2 py-1 rounded-md border transition-colors"
                                    style={{ borderColor: "var(--border-color)", color: "var(--accent-primary)", background: "transparent" }}
                                    onClick={() => {
                                      setCapsOpen(false);
                                      setQuery(ex);
                                      void doSearch(ex);
                                    }}
                                    title="点击按这个问题搜索"
                                  >
                                    {ex}
                                  </button>
                                ))}
                              </div>
                            </div>
                          ))}
                        </div>
                      </div>
                    ))}
                </div>

                {caps.data_sources.length > 0 && (
                  <div className="mt-5">
                    <div className="text-xs font-semibold mb-2" style={{ color: "var(--text-primary)" }}>数据源状态</div>
                    <div className="flex flex-wrap gap-1.5">
                      {caps.data_sources.map((s) => {
                        const color = s.status === "ok"
                          ? "var(--accent-green)"
                          : s.status === "degraded"
                            ? "var(--accent-warn)"
                            : "var(--accent-danger)";
                        return (
                          <span
                            key={s.name}
                            className="badge text-xs"
                            style={{
                              background: `color-mix(in srgb, ${color} 12%, transparent)`,
                              color,
                              border: "none",
                            }}
                            title={`${s.type} · ${s.detail}`}
                          >
                            {s.name} · {s.detail}
                          </span>
                        );
                      })}
                    </div>
                  </div>
                )}

                <div className="mt-4 space-y-1">
                  {caps.tips.map((t) => (
                    <div key={t} className="text-xs" style={{ color: "var(--text-muted)" }}>· {t}</div>
                  ))}
                </div>
              </>
            )}
          </div>
        </div>
      )}
    </>
  );
}
