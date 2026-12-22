"""
经营利润分析接口客户端（yy021 自动补货决策系统）

接口：GET {BASE}/api/v1/analysis/period-profit?asin=&start_date=&end_date=
     （查询版 API 文档只允许 GET；如需兼容旧部署可用 ANALYSIS_HTTP_METHOD=POST）
     body  {"asin","start_date","end_date"}   日期 YYYY-MM-DD（仅 POST 模式）
     head  X-API-Token: <共享令牌>
     返回  {"ASIN","品名","时间段","毛利润","毛利率","销量"}  字段可能为 null
     毛利率是小数口径：0.2721 = 27.21%

用途：小汇智能搜索的「工具」——用户问某个 ASIN 某段时间的毛利/销量时，
直接查指定区间的经营利润报表，而不是拿 LIKE 去业务库里碰运气。

设计要点：
1. 纯本地解析 ASIN 与日期区间，不额外消耗 LLM 调用
2. 多个 ASIN 并发查询（上限 3 个）
3. 结果做 120s Redis 缓存，重复提问不重复打上游
4. 失败不抛到外层：返回结构化错误，由回答环节告知用户
"""
from __future__ import annotations

import asyncio
import calendar
import json
import os
import re
import urllib.error
import urllib.request
from datetime import date, timedelta
from typing import Iterable, Optional
from urllib.parse import urlencode

from app.services.request_context import get_portal_authorization
from app.services.cache import get_json, set_json

ANALYSIS_API_BASE = os.getenv(
    "ANALYSIS_API_BASE", "http://192.168.40.34:9101"
).rstrip("/")
ANALYSIS_API_TOKEN = (
    os.getenv("API_AUTH_TOKEN")
    or os.getenv("ANALYSIS_API_TOKEN", "")
)
ANALYSIS_API_TIMEOUT = float(os.getenv("ANALYSIS_API_TIMEOUT", "60"))
ANALYSIS_CACHE_TTL = float(os.getenv("ANALYSIS_CACHE_TTL", "120"))
# 查询版文档要求 AI 只调用 GET；保留 POST 开关兼容旧部署
ANALYSIS_HTTP_METHOD = os.getenv("ANALYSIS_HTTP_METHOD", "GET").upper()
ANALYSIS_AUTH_MODE = os.getenv(
    "YY021_AUTH_MODE",
    "gateway" if ":9100" in ANALYSIS_API_BASE else "dual",
).lower()

MAX_ASINS_PER_QUERY = int(os.getenv("ANALYSIS_MAX_ASINS", "100"))
ANALYSIS_ENDPOINT = "/api/v1/analysis/period-profit"

# 经营指标关键词：命中时才把「时间词」当成查询区间（避免把普通搜索日期当区间）
_KPI_WORDS = (
    "毛利", "利润", "利润率", "盈利", "亏损", "销量", "卖了多少", "卖了几",
    "经营", "表现", "业绩",
)

# ASIN：10 位大写字母数字，常见以 B0 开头；也兼容非 B0 的含字母 ASIN
_ASIN_RE = re.compile(r"(?<![A-Za-z0-9])([A-Za-z0-9]{10})(?![A-Za-z0-9])")

# 完整日期：2026-01-01 / 2026/1/1 / 2026.1.1 / 2026年1月1日
_DATE_RE = re.compile(
    r"(?<!\d)(\d{4})\s*[-/.年]\s*(\d{1,2})\s*[-/.月]\s*(\d{1,2})\s*日?(?!\d)"
)
# 年月：2026年1月 / 2026-01
_MONTH_RE = re.compile(r"(?<!\d)(\d{4})\s*[-/.年]\s*(\d{1,2})\s*月?(?![\d日])")
# 跨年同月范围：2026年1月到4月
_YEAR_MONTH_SPAN_RE = re.compile(
    r"(?<!\d)(\d{4})\s*年\s*(\d{1,2})\s*月\s*(?:到|至|-|~|—)\s*(\d{1,2})\s*月"
)
# 同年日期范围：2026年1月1日至4月25日
_YEAR_DATE_SPAN_RE = re.compile(
    r"(?<!\d)(\d{4})\s*[-/.年]\s*(\d{1,2})\s*[-/.月]\s*(\d{1,2})\s*日?\s*"
    r"(?:到|至|-|~|—)\s*(\d{1,2})\s*[-/.月]\s*(\d{1,2})\s*日?"
)
# 无年份月份范围：1月到4月
_MONTH_SPAN_RE = re.compile(r"(\d{1,2})\s*月\s*(?:到|至|-|~|—)\s*(\d{1,2})\s*月")

_CN_NUM = {"一": 1, "二": 2, "三": 3, "四": 4}


class AnalysisAPIError(RuntimeError):
    """经营分析接口调用失败（鉴权 / 网络 / 上游报错等）。"""


def is_configured() -> bool:
    """是否配置了接口地址与令牌（未配置则整个工具静默跳过）。"""
    return bool(ANALYSIS_API_BASE and ANALYSIS_API_TOKEN)


# ---------------------------------------------------------------------------
# 查询解析：ASIN + 日期区间
# ---------------------------------------------------------------------------
def extract_asins(text: str) -> list[str]:
    """从文本里提取 ASIN（去重、保持出现顺序）。"""
    found: list[str] = []
    for m in _ASIN_RE.finditer(text or ""):
        cand = m.group(1).upper()
        # 纯数字的 10 位串多半是订单号/时间戳，不是 ASIN
        if not any(ch.isalpha() for ch in cand):
            continue
        if cand not in found:
            found.append(cand)
    return found


_PERIOD_WORDS = ("毛利", "利润", "利润率", "营收", "销售额", "收入", "卖了多少钱")
_PERIOD_TIME_WORDS = ("今年", "去年", "本月", "上个月", "上月", "近", "最近", "季度")


def wants_period_profit(text: str) -> bool:
    """是否需要查「指定区间经营利润」。

    避免问「现在要不要补货」这类问题时也顺手查默认区间的利润：
    - 明确问利润/营收 → 查
    - 问销量且带日期/时间范围 → 查
    - 其它（补货、库存、成本、日报）→ 不查
    """
    q = text or ""
    if any(w in q for w in _PERIOD_WORDS):
        return True
    if "销量" in q:
        return bool(re.search(r"\d{4}\s*[-/.年]", q)) or any(
            w in q for w in _PERIOD_TIME_WORDS
        )
    return False


def _month_end(year: int, month: int) -> date:
    return date(year, month, calendar.monthrange(year, month)[1])


def _clamp(value: date, today: date) -> date:
    """不允许查询未来日期。"""
    return min(value, today)


def _fmt(d: date) -> str:
    return d.isoformat()


def parse_period(text: str, today: Optional[date] = None) -> tuple[date, date, bool]:
    """解析查询区间，返回 (start, end, 是否用了默认区间)。

    支持的写法（按优先级）：
      2026-01-01 至 2026-04-25 / 2026年1月1日-4月25日 / 2026年1月到4月
      2026年1月（整月）/ 1月到4月（今年）
      今年 / 去年 / 本月 / 上个月 / 第一季度 / Q1 / 近30天 / 近3个月
      没写时间 → 今年年初到今天（默认区间，回答里会注明）
    """
    today = today or date.today()
    text = (text or "").strip()

    # 1) 同年日期范围（第二个日期省略年份）
    m = _YEAR_DATE_SPAN_RE.search(text)
    if m:
        y, m1, d1, m2, d2 = (int(x) for x in m.groups())
        try:
            return date(y, m1, d1), _clamp(date(y, m2, d2), today), False
        except ValueError:
            pass

    # 2) 两个完整日期
    dates: list[date] = []
    for dm in _DATE_RE.finditer(text):
        try:
            dates.append(date(int(dm.group(1)), int(dm.group(2)), int(dm.group(3))))
        except ValueError:
            continue
    if len(dates) >= 2:
        start, end = sorted(dates[:2])
        return start, _clamp(end, today), False

    # 3) 年份内的月份范围：2026年1月到4月
    m = _YEAR_MONTH_SPAN_RE.search(text)
    if m:
        y, m1, m2 = (int(x) for x in m.groups())
        if 1 <= m1 <= 12 and 1 <= m2 <= 12:
            return date(y, m1, 1), _clamp(_month_end(y, m2), today), False

    # 4) 单个完整日期 → 当天
    if len(dates) == 1:
        return dates[0], _clamp(dates[0], today), False

    # 5) 无年份的月份范围：1月到4月（取今年）
    m = _MONTH_SPAN_RE.search(text)
    if m:
        m1, m2 = int(m.group(1)), int(m.group(2))
        if 1 <= m1 <= 12 and 1 <= m2 <= 12:
            return date(today.year, m1, 1), _clamp(_month_end(today.year, m2), today), False

    # 6) 单个年月 → 整月
    m = _MONTH_RE.search(text)
    if m:
        y, mo = int(m.group(1)), int(m.group(2))
        if 1 <= mo <= 12:
            return date(y, mo, 1), _clamp(_month_end(y, mo), today), False

    # 7) 相对时间
    if "今年" in text or "本年" in text or "ytd" in text.lower():
        return date(today.year, 1, 1), today, False
    if "去年" in text:
        y = today.year - 1
        return date(y, 1, 1), date(y, 12, 31), False
    if "本月" in text or "这个月" in text:
        return date(today.year, today.month, 1), today, False
    if "上个月" in text or "上月" in text:
        first = date(today.year, today.month, 1)
        last_month_end = first - timedelta(days=1)
        return date(last_month_end.year, last_month_end.month, 1), last_month_end, False

    m = re.search(r"(?:最近|近)\s*(\d{1,3})\s*(?:天|日)", text)
    if m:
        days = max(1, min(int(m.group(1)), 3660))
        return max(date(today.year - 10, 1, 1), today - timedelta(days=days - 1)), today, False

    m = re.search(r"(?:最近|近)\s*(\d{1,2})\s*个?月", text)
    if m:
        months = max(1, min(int(m.group(1)), 120))
        y, mo = today.year, today.month - (months - 1)
        while mo <= 0:
            mo += 12
            y -= 1
        return date(y, mo, 1), today, False

    m = re.search(r"第?\s*([1-4一二三四])\s*季度", text) or re.search(
        r"\bq\s*([1-4])\b", text, re.IGNORECASE
    )
    if m:
        raw = m.group(1)
        q = _CN_NUM.get(raw, int(raw) if raw.isdigit() else 1)
        start_month = (q - 1) * 3 + 1
        start = date(today.year, start_month, 1)
        end = _clamp(_month_end(today.year, start_month + 2), today)
        return start, end, False

    # 8) 默认：今年年初到今天
    return date(today.year, 1, 1), today, True


def extract_analysis_requests(
    text: str, today: Optional[date] = None
) -> dict:
    """把自然语言转成经营分析查询。

    返回 {"requests":[{asin,start_date,end_date,period_label,default_period}],
          "reason": None|"no_asin"}
    """
    asins = extract_asins(text)[:MAX_ASINS_PER_QUERY]
    if not asins:
        return {"requests": [], "reason": "no_asin"}

    start, end, is_default = parse_period(text, today)
    if start > end:
        start, end = end, start
    label = f"{_fmt(start)} 至 {_fmt(end)}"
    return {
        "requests": [
            {
                "asin": asin,
                "start_date": _fmt(start),
                "end_date": _fmt(end),
                "period_label": label,
                "default_period": is_default,
            }
            for asin in asins
        ],
        "reason": None,
    }


# ---------------------------------------------------------------------------
# 调用与归一化
# ---------------------------------------------------------------------------
def _cache_key(
    tenant_id: int, asin: str, start_date: str, end_date: str
) -> str:
    return (
        f"portal:analysis-period-profit:v2:{int(tenant_id)}:"
        f"{asin.upper()}:{start_date}:{end_date}"
    )


async def _cache_get(key: str) -> Optional[dict]:
    value = await get_json(key)
    return value if isinstance(value, dict) else None


async def _cache_put(key: str, payload: dict) -> None:
    await set_json(key, payload, max(1, int(ANALYSIS_CACHE_TTL)))


def _num(value) -> Optional[float]:
    if value is None or value == "":
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def normalize_result(data: dict, query_asin: str) -> dict:
    """把上游返回归一化，并做 ASIN 精确校验。"""
    returned = str(data.get("ASIN") or "").strip().upper()
    if returned and returned != query_asin.upper():
        raise AnalysisAPIError(f"返回 ASIN 与查询不一致：{returned} != {query_asin}")

    gross = _num(data.get("毛利润"))
    margin = _num(data.get("毛利率"))
    units = _num(data.get("销量"))
    return {
        "asin": query_asin.upper(),
        "product_name": str(data.get("品名") or "").strip(),
        "period": str(data.get("时间段") or "").strip(),
        "gross_profit": gross,
        "gross_margin": margin,                              # 小数口径
        "gross_margin_pct": round(margin * 100, 2) if margin is not None else None,
        "units": int(units) if units is not None else None,
        "currency": "USD",  # yy021 period-profit 返回的是领星报表原始币种
        "source": "经营利润分析（领星经营利润报表）",
    }


def _fetch_sync(
    asin: str, start_date: str, end_date: str, timeout: float
) -> dict:
    if not ANALYSIS_API_TOKEN:
        raise AnalysisAPIError("未配置 ANALYSIS_API_TOKEN")

    params = {"asin": asin, "start_date": start_date, "end_date": end_date}
    if ANALYSIS_HTTP_METHOD == "POST":
        url = f"{ANALYSIS_API_BASE}{ANALYSIS_ENDPOINT}"
        payload = json.dumps(params).encode("utf-8")
    else:
        url = f"{ANALYSIS_API_BASE}{ANALYSIS_ENDPOINT}?{urlencode(params)}"
        payload = None
    headers = {"Content-Type": "application/json"}
    portal_auth = get_portal_authorization()
    if portal_auth:
        headers["Authorization"] = portal_auth
    if ANALYSIS_AUTH_MODE != "gateway":
        headers["X-API-Token"] = ANALYSIS_API_TOKEN
    elif not portal_auth:
        raise AnalysisAPIError("缺少门户 JWT，无法通过 9100 网关鉴权")
    req = urllib.request.Request(
        url,
        data=payload,
        headers=headers,
        method=ANALYSIS_HTTP_METHOD,
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = resp.read().decode("utf-8")
    except urllib.error.HTTPError as e:
        detail = ""
        try:
            detail = e.read().decode("utf-8", "ignore")[:200]
        except Exception:
            pass
        if e.code in (401, 403):
            low = detail.lower()
            if "未登录" in detail or "登录已过期" in detail or "jwt" in low:
                raise AnalysisAPIError(
                    "门户 JWT 缺失或已过期，请重新登录后重试"
                ) from e
            if "x-api-token" in low or "api token" in low:
                raise AnalysisAPIError("X-API-Token 无效或缺失") from e
            raise AnalysisAPIError(
                f"经营分析接口鉴权失败：{detail or e.code}"
            ) from e
        raise AnalysisAPIError(f"经营分析接口返回 HTTP {e.code} {detail}".strip()) from e
    except Exception as e:
        raise AnalysisAPIError(f"经营分析接口不可达：{type(e).__name__}: {e}") from e

    try:
        return json.loads(body)
    except Exception as e:
        raise AnalysisAPIError(f"经营分析接口返回非 JSON：{body[:120]}") from e


async def fetch_period_profit(
    tenant_id: int,
    asin: str,
    start_date: str,
    end_date: str,
    timeout: Optional[float] = None,
) -> dict:
    """查单个 ASIN 的区间经营指标（带缓存）。"""
    key = _cache_key(int(tenant_id), asin, start_date, end_date)
    cached = await _cache_get(key)
    if cached is not None:
        return cached
    raw = await asyncio.to_thread(
        _fetch_sync, asin, start_date, end_date, timeout or ANALYSIS_API_TIMEOUT
    )
    normalized = normalize_result(raw, asin)
    await _cache_put(key, normalized)
    return normalized


async def fetch_many(
    tenant_id: int,
    requests: Iterable[dict],
    timeout: Optional[float] = None,
) -> tuple[list[dict], list[str]]:
    """并发查询多个 ASIN，返回 (成功列表, 错误描述列表)。单条失败不影响其它条。"""
    reqs = list(requests)
    if not reqs:
        return [], []

    results = await asyncio.gather(
        *[
            fetch_period_profit(
                tenant_id,
                r["asin"],
                r["start_date"],
                r["end_date"],
                timeout=timeout,
            )
            for r in reqs
        ],
        return_exceptions=True,
    )

    items: list[dict] = []
    errors: list[str] = []
    for req, res in zip(reqs, results):
        if isinstance(res, BaseException):
            errors.append(f"{req['asin']}（{req['period_label']}）：{res}")
            continue
        # 补上口语化的区间标签，便于生成回答时说明区间来源
        res["period_label"] = req["period_label"]
        res["default_period"] = req.get("default_period", False)
        items.append(res)
    return items, errors


def format_summary(items: list[dict], errors: list[str]) -> str:
    """把经营分析结果整理成 LLM 可读的事实摘要。"""
    lines: list[str] = []
    if items:
        lines.append("【经营利润分析（来源：领星经营利润报表，按指定区间直接查询）】")
        for it in items:
            parts = [f"ASIN {it['asin']}"]
            if it.get("product_name"):
                parts.append(f"《{it['product_name']}》")
            parts.append(f"{it['period'] or it.get('period_label', '')}")
            gp = it.get("gross_profit")
            gm = it.get("gross_margin")
            units = it.get("units")
            currency = str(it.get("currency") or "USD").upper()
            unit = {"CNY": "元", "USD": "美元"}.get(currency, currency)
            parts.append(
                f"毛利润 {gp:.2f} {unit}" if gp is not None else "毛利润：无数据"
            )
            amount = it.get("sales_amount")
            if amount is not None:
                parts.append(f"销售额 {amount:.2f} {unit}")
            if gm is not None:
                parts.append(f"毛利率 {gm * 100:.2f}%（小数 {gm:.4f}）")
            else:
                parts.append("毛利率：无数据")
            parts.append(f"销量 {units}" if units is not None else "销量：无数据")
            if it.get("default_period"):
                parts.append("（用户未指定区间，默认取今年年初至今）")
            lines.append("  - " + "；".join(parts))
    if errors:
        lines.append("【经营利润分析查询失败】")
        for err in errors:
            lines.append(f"  - {err}")
    return "\n".join(lines)
