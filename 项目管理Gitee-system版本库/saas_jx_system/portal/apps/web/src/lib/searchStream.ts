// 小汇智能搜索 - 流式问答客户端（NDJSON over fetch）
//
// 为什么不用 EventSource：EventSource 不能带 Authorization 头，而本项目的
// 认证靠 Bearer token；所以用 fetch + ReadableStream 手动按行解析。
//
// 后端事件（POST /api/search/llm/stream）：
//   intent  意图 / 关键词 / 改写后的独立问题
//   results 检索结果（先渲染出来，不用等模型）
//   delta   回答文本增量（逐字）
//   done    整段回答 + answer_mode + 错误信息
//   error   前置阶段失败
import { API_BASE_URL } from "./api";
import { ensureAccessToken, refreshAccessToken, removeToken } from "./auth";

export interface SearchLLMHistoryItem {
  role: "user" | "assistant";
  content: string;
}

export interface SearchLLMStreamEvent {
  type: string;
  // 各事件字段（宽松类型，按 type 取用）
  text?: string;
  answer?: string;
  answer_mode?: string;
  intent?: string;
  intent_source?: string;
  keywords?: string[];
  rewritten?: string;
  strength?: string;
  data_hit?: boolean;
  total?: number;
  results?: unknown;
  // 经营利润分析工具结果（period-profit 接口）
  analysis?: AnalysisItem[];
  analysis_error?: string | null;
  // 自动补货决策系统的只读查询结果（已整理成展示行）
  tool_results?: ToolResultDisplay[];
  tool_error?: string | null;
  llm_available?: boolean;
  llm_error?: string | null;
  message?: string;
  streamed?: boolean;
}

/** 经营分析工具（yy021 period-profit）返回的单条结果 */
export interface AnalysisItem {
  asin: string;
  product_name: string;
  period: string;
  gross_profit: number | null;
  gross_margin: number | null;      // 小数口径，0.2721 = 27.21%
  gross_margin_pct: number | null;  // 已换算的百分数
  sales_amount?: number | null;
  currency?: string;                // CNY / USD
  month?: string;                   // 按月查询时的月份，如 2026-10
  units: number | null;
  source: string;
  period_label?: string;
  default_period?: boolean;
}

/** 补货决策查询结果的展示结构（后端已整理，前端只负责渲染） */
export interface ToolResultDisplay {
  tool: string;
  title: string;
  lines: string[];
}

export interface SearchLLMStreamHandlers {
  onIntent?: (e: SearchLLMStreamEvent) => void;
  onResults?: (e: SearchLLMStreamEvent) => void;
  onDelta?: (text: string) => void;
  onDone?: (e: SearchLLMStreamEvent) => void;
}

export interface SearchLLMStreamBody {
  q: string;
  mode?: "auto" | "portal" | "general";
  history?: SearchLLMHistoryItem[];
  images?: string[];
  conversation_id?: number | null;
  client_message_id?: string;
  client?: {
    source: "web" | "feishu" | "api";
    actor_open_id?: string;
    actor_name?: string;
    chat_id?: string;
    bot_name?: string;
    bot_app_id?: string;
    message_id?: string;
  };
}

export interface AgentStreamHandlers {
  onConversation?: (event: {
    conversation: {
      id: number;
      title: string;
      pinned: boolean;
      archived: boolean;
      message_count: number;
      last_message_at: string | null;
    };
    client_message_id?: string;
  }) => void;
  onResults?: (event: {
    tool_results?: ToolResultDisplay[];
    trace?: unknown[];
  }) => void;
  onDelta?: (text: string) => void;
  onDone?: (event: {
    answer?: string;
    answer_mode?: string;
    tool_results?: ToolResultDisplay[];
  }) => void;
}

/**
 * 发起流式问答。函数在流读取完毕（收到 done/error 或连接关闭）后返回。
 * 网络 / HTTP 异常会抛出，调用方负责降级。
 */
export async function streamSearchLLM(
  body: SearchLLMStreamBody,
  handlers: SearchLLMStreamHandlers,
  signal?: AbortSignal
): Promise<void> {
  let token = await ensureAccessToken();

  const send = (authorization: string | null) => fetch(`${API_BASE_URL}/api/search/llm/stream`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Accept: "application/x-ndjson",
      ...(authorization ? { Authorization: `Bearer ${authorization}` } : {}),
    },
    body: JSON.stringify(body),
    signal,
    credentials: "include",
  });

  let resp = await send(token);
  if (resp.status === 401) {
    token = await refreshAccessToken(true);
    if (token) resp = await send(token);
  }

  if (resp.status === 401) {
    removeToken();
    if (typeof window !== "undefined" && !window.location.pathname.startsWith("/login")) {
      window.location.href = "/login";
    }
    throw new Error("登录已过期，请重新登录");
  }
  if (!resp.ok) {
    throw new Error(`请求失败（HTTP ${resp.status}）`);
  }
  if (!resp.body) {
    throw new Error("当前浏览器不支持流式响应");
  }

  const reader = resp.body.getReader();
  const decoder = new TextDecoder("utf-8");
  let buffer = "";
  let streamError: string | null = null;

  for (;;) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });

    let idx = buffer.indexOf("\n");
    while (idx >= 0) {
      const line = buffer.slice(0, idx).trim();
      buffer = buffer.slice(idx + 1);
      if (line) {
        const err = dispatchLine(line, handlers);
        if (err) {
          streamError = err;
          break;
        }
      }
      idx = buffer.indexOf("\n");
    }
    if (streamError) {
      try {
        await reader.cancel();
      } catch {
        // 取消失败不影响已收到的内容
      }
      break;
    }
  }

  if (streamError) throw new Error(streamError);
}

/** 智能体工具调用 + 最终回答流（POST /api/search/agent/stream）。 */
export async function streamSearchAgent(
  body: SearchLLMStreamBody,
  handlers: AgentStreamHandlers,
  signal?: AbortSignal
): Promise<void> {
  let token = await ensureAccessToken();
  const send = (authorization: string | null) =>
    fetch(`${API_BASE_URL}/api/search/agent/stream`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Accept: "application/x-ndjson",
        ...(authorization ? { Authorization: `Bearer ${authorization}` } : {}),
      },
      body: JSON.stringify(body),
      signal,
      credentials: "include",
    });

  let resp = await send(token);
  if (resp.status === 401) {
    token = await refreshAccessToken(true);
    if (token) resp = await send(token);
  }
  if (resp.status === 401) {
    removeToken();
    throw new Error("登录已过期，请重新登录");
  }
  if (!resp.ok) throw new Error(`请求失败（HTTP ${resp.status}）`);
  if (!resp.body) throw new Error("当前浏览器不支持流式响应");

  const reader = resp.body.getReader();
  const decoder = new TextDecoder("utf-8");
  let buffer = "";
  let streamError: string | null = null;
  for (;;) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    let index = buffer.indexOf("\n");
    while (index >= 0) {
      const line = buffer.slice(0, index).trim();
      buffer = buffer.slice(index + 1);
      if (line) {
        try {
          const event = JSON.parse(line) as {
            type?: string;
            text?: string;
            answer?: string;
            answer_mode?: string;
            tool_results?: ToolResultDisplay[];
            trace?: unknown[];
            message?: string;
            conversation?: {
              id: number;
              title: string;
              pinned: boolean;
              archived: boolean;
              message_count: number;
              last_message_at: string | null;
            };
            client_message_id?: string;
          };
          if (event.type === "conversation" && event.conversation) {
            handlers.onConversation?.({
              conversation: event.conversation,
              client_message_id: event.client_message_id,
            });
          } else if (event.type === "results") {
            handlers.onResults?.(event);
          } else if (event.type === "delta") {
            if (event.text) handlers.onDelta?.(event.text);
          } else if (event.type === "done") {
            handlers.onDone?.(event);
          } else if (event.type === "error") {
            streamError = event.message || "智能体流式回答失败";
          }
        } catch {
          // 忽略不完整的脏行
        }
      }
      index = buffer.indexOf("\n");
    }
    if (streamError) {
      try {
        await reader.cancel();
      } catch {
        // 已收到的内容仍然有效
      }
      break;
    }
  }
  if (streamError) throw new Error(streamError);
}

/** 解析一行 NDJSON 并分派；返回错误信息（若有）。 */
function dispatchLine(
  line: string,
  handlers: SearchLLMStreamHandlers
): string | null {
  let evt: SearchLLMStreamEvent;
  try {
    evt = JSON.parse(line) as SearchLLMStreamEvent;
  } catch {
    return null; // 脏行直接跳过，不中断整条流
  }
  switch (evt?.type) {
    case "intent":
      handlers.onIntent?.(evt);
      return null;
    case "results":
      handlers.onResults?.(evt);
      return null;
    case "delta":
      if (typeof evt.text === "string") handlers.onDelta?.(evt.text);
      return null;
    case "done":
      handlers.onDone?.(evt);
      return null;
    case "error":
      return evt.message || "AI 链路异常";
    default:
      return null;
  }
}
