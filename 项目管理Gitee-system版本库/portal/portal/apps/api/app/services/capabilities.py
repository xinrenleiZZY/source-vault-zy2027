"""
小汇能力清单（分类 + 示例问题 + 数据源状态）

目的：让用户知道"我能问什么"，而不是靠猜提示词。
同一份目录同时供网页「能力清单」和飞书「帮助」卡片使用。
"""
from __future__ import annotations

import os
import socket
import sqlite3
from urllib.parse import urlparse


CATEGORIES: list[dict] = [
    {
        "key": "decision",
        "name": "运营决策",
        "icon": "clipboard",
        "items": [
            {
                "name": "补货建议",
                "desc": "最新计算结论、建议采购量、库存天数、评分和触发原因",
                "examples": [
                    "B076CD95WM 现在要不要补货，补多少",
                    "B076CD95WM 为什么判定为暂停",
                ],
                "tool": "calc_detail",
            },
            {
                "name": "采购日报",
                "desc": "今日立即采购/观察/暂停数量、断货积压与重点提醒",
                "examples": ["今天采购日报", "今天哪些产品需要立即采购"],
                "tool": "daily_report",
            },
            {
                "name": "库存健康",
                "desc": "库存危险/偏低/健康/过量分层与阈值",
                "examples": ["库存危险的产品有哪些", "王五负责的库存偏低产品"],
                "tool": "inventory_health",
            },
            {
                "name": "采购风险",
                "desc": "断货、积压、负利润风险清单",
                "examples": ["有哪些断货和积压风险", "当前负利润风险产品"],
                "tool": "risks",
            },
            {
                "name": "采购概览",
                "desc": "按负责人、等级、生命周期、采购结论筛选",
                "examples": ["A 等级产品里哪些需要立即采购", "王五负责的产品采购结论"],
                "tool": "calc_overview",
            },
            {
                "name": "任务大厅",
                "desc": "多 ASIN/单 ASIN/成本导入任务的数量、状态、完成与失败情况",
                "examples": ["任务大厅现在有多少任务", "今天的任务完成了多少"],
                "tool": "task_hall_jobs",
            },
            {
                "name": "计算漏斗",
                "desc": "当日到期、实际计算数量、各闸门跳过原因",
                "examples": ["今天为什么只计算了部分产品", "今天的计算漏斗"],
                "tool": "run_summary",
            },
        ],
    },
    {
        "key": "product",
        "name": "产品与销售",
        "icon": "box",
        "items": [
            {
                "name": "产品档案",
                "desc": "品名、负责人、等级、生命周期、售价、7/14/30 天销量、FBA 库存",
                "examples": ["B076CD95WM 的产品资料", "王五负责哪些产品"],
                "tool": "product_detail",
            },
            {
                "name": "每日销量",
                "desc": "某 ASIN 逐日销量与销售额，可按日期区间",
                "examples": ["B076CD95WM 2026-09-01 到 2026-09-30 每天卖多少"],
                "tool": "sales",
            },
            {
                "name": "历史补货结论",
                "desc": "历史评分、建议采购量、库存天数变化",
                "examples": ["B076CD95WM 补货建议的历史变化"],
                "tool": "calc_history",
            },
            {
                "name": "AI 采购评估",
                "desc": "最近一次 AI 采购建议与理由",
                "examples": ["B076CD95WM 最近的 AI 采购评估"],
                "tool": "ai_latest",
            },
        ],
    },
    {
        "key": "profit",
        "name": "成本与利润",
        "icon": "trending",
        "items": [
            {
                "name": "区间毛利润/毛利率/销量",
                "desc": "默认 CNY（可说“美元”切换），支持按月；按区间直查领星经营利润报表",
                "examples": [
                    "B076CD95WM 2026-01-01 到 2026-04-25 的毛利润、毛利率和销量",
                    "B0FH2HJBYQ 2026-09-01 到 2026-10-29 按月，单位CNY",
                ],
                "tool": "period_profit",
            },
            {
                "name": "三渠道成本表",
                "desc": "海运/空派/快递单件模拟利润、毛利率与是否盈利",
                "examples": ["B076CD95WM 海运和空派的成本利润", "B076CD95WM 哪个渠道盈利"],
                "tool": "cost_table",
            },
        ],
    },
    {
        "key": "quality",
        "name": "数据质量",
        "icon": "database",
        "items": [
            {
                "name": "数据新鲜度",
                "desc": "关键表最新日期、滞后天数、异常同步",
                "examples": ["数据是不是最新的", "哪些同步任务失败了"],
                "tool": "sync_freshness",
            },
            {
                "name": "数据门禁",
                "desc": "当前是否允许生成可靠的采购建议",
                "examples": ["现在数据门禁正常吗", "今天能不能出采购建议"],
                "tool": "data_gate",
            },
        ],
    },
    {
        "key": "basic",
        "name": "基础资料",
        "icon": "calendar",
        "items": [
            {
                "name": "分类标准工期",
                "desc": "一级/二级分类的标准工期范围",
                "examples": ["纸灯笼类目的标准工期是多少"],
                "tool": "category_leadtimes",
            },
            {
                "name": "节日日历",
                "desc": "节日、上架期、成长/成熟/下降阶段与热卖期",
                "examples": ["万圣节的上架和热卖期是什么时候"],
                "tool": "festival_calendar",
            },
        ],
    },
    {
        "key": "monitor",
        "name": "系统监控",
        "icon": "activity",
        "items": [
            {
                "name": "图片上传状态",
                "desc": "ASIN 图片上传进度、失败原因、轮询批次与飞书通知",
                "examples": [
                    "B0HLDBF21G 图片上传到哪一步了",
                    "图片上传今天成功多少，失败了多少",
                ],
                "tool": "image_records",
            },
            {
                "name": "物流到货",
                "desc": "按 ASIN 查到货时间、运单与推送概览",
                "examples": [
                    "B0HLDBF21G 预计什么时候到货",
                    "物流追踪实时库最新概览",
                ],
                "tool": "logistics_arrival",
            },
        ],
    },
    {
        "key": "portal",
        "name": "门户检索",
        "icon": "search",
        "items": [
            {
                "name": "应用与虚拟机",
                "desc": "按名称、描述、分类、IP 查门户应用和虚拟机",
                "examples": ["自动询价系统", "虚拟机 192.168.40.32"],
                "tool": "portal_search",
            },
            {
                "name": "业务数据库检索",
                "desc": "领星智库、领星API服务站等外部数据的词面检索",
                "examples": ["领星 ASIN", "模型健康监控"],
                "tool": "external_search",
            },
        ],
    },
    {
        "key": "lingxing",
        "name": "领星接口",
        "icon": "plug",
        "items": [
            {
                "name": "接口目录与参数帮助",
                "desc": "领星API服务站的 36 个 web/MCP 接口，覆盖商品、广告、销售利润、库存、采购订单；可查接口名、参数和调用方式",
                "examples": [
                    "领星有哪些库存接口",
                    "FBA库存接口怎么传参",
                    "领星接口支持哪些广告报表",
                ],
                "tool": "lingxing_catalog",
            },
            {
                "name": "通用接口调用",
                "desc": "按接口名透传参数调用领星接口，服务站自动合并默认参数和鉴权头",
                "examples": [
                    "用领星接口查 B0FH2HJBYQ 的FBA库存",
                    "用领星接口查店铺列表",
                ],
                "tool": "lingxing_call",
            },
        ],
    },
    {
        "key": "knowledge",
        "name": "飞书知识库",
        "icon": "book",
        "items": [
            {
                "name": "虾掌柜知识库检索",
                "desc": "从已授权的虾掌柜、二号虾掌柜、三号虾掌柜、四号虾掌柜和 OpenClaw 飞书知识库中检索文档",
                "examples": [
                    "飞书知识库里虾掌柜的采购规则是什么",
                    "查二号虾掌柜知识库的物流说明",
                    "同时查虾掌柜和四号虾掌柜的广告规范",
                ],
                "tool": "search_feishu_knowledge",
            },
        ],
    },
    {
        "key": "general",
        "name": "通用问答",
        "icon": "sparkles",
        "items": [
            {
                "name": "DeepSeek 通用回答",
                "desc": "与内部数据无关的常识、写作、翻译、编程等问题",
                "examples": ["长城在哪里", "帮我写一封请假邮件"],
                "tool": "general",
            },
        ],
    },
]

HELP_PATTERNS = (
    "帮助", "你会什么", "能做什么", "有什么功能", "能力清单", "支持哪些",
    "怎么用", "使用说明", "数据源", "数据库有哪些",
)


def match_help(text: str) -> bool:
    q = (text or "").strip().lower()
    if not q or len(q) > 40:
        return False
    return any(p in q for p in HELP_PATTERNS) or q in ("help", "/help")


def _sqlite_status(path: str, table: str) -> tuple[bool, str]:
    if not os.path.exists(path):
        return False, "文件不存在"
    try:
        conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
        rows = conn.execute(f"SELECT COUNT(*) FROM [{table}]").fetchone()[0]
        conn.close()
        return True, f"{rows} 条"
    except Exception as e:
        return False, f"读取失败：{type(e).__name__}"


def _tcp_ok(host: str, port: int, timeout: float = 0.5) -> bool:
    s = socket.socket()
    s.settimeout(timeout)
    try:
        s.connect((host, port))
        return True
    except Exception:
        return False
    finally:
        s.close()


def data_sources_status() -> list[dict]:
    """当前数据源可用性（同步检查，调用方放线程里执行）。"""
    # 延迟导入避免与 search 路由循环依赖，同时保证路径配置只有一份
    from app.routers.search import EXTERNAL_DBS, PG_DBS

    sources: list[dict] = [
        {"name": "门户自身库", "type": "PostgreSQL", "status": "ok", "detail": "apps / vms"},
    ]
    for ext in EXTERNAL_DBS:
        ok, detail = _sqlite_status(ext["path"], ext["table"])
        sources.append({
            "name": ext["name"],
            "type": "SQLite",
            "status": "ok" if ok else "down",
            "detail": detail,
        })
    for pg in PG_DBS:
        parsed = urlparse(pg["dsn"])
        host = parsed.hostname or "host.docker.internal"
        port = parsed.port or 5432
        ok = _tcp_ok(host, port)
        sources.append({
            "name": pg["name"],
            "type": "PostgreSQL",
            "status": "ok" if ok else "down",
            "detail": f"{host}:{port}" + ("" if ok else "（不可达）"),
        })

    # 系统监控（图片上传 / 物流）走 HTTP API，不是数据库直连
    from app.services import monitor_apis

    for name, base, token, need_token in (
        ("图片上传监控 API", monitor_apis.IMAGE_BASE, "", False),
        ("物流追踪 API", monitor_apis.LOGISTICS_BASE, monitor_apis.LOGISTICS_TOKEN, True),
    ):
        parsed = urlparse(base)
        host = parsed.hostname or ""
        port = parsed.port or (443 if parsed.scheme == "https" else 80)
        ok = bool(host) and _tcp_ok(host, port)
        if ok and need_token and not token:
            detail = f"{host}:{port} 可达，未配置访问令牌"
            status = "degraded"
        else:
            detail = f"{host}:{port}" + ("" if ok else "（不可达）")
            status = "ok" if ok else "down"
        sources.append({
            "name": name,
            "type": "HTTP API",
            "status": status,
            "detail": detail,
        })
    return sources


def build_catalog(category: str | None = None) -> list[dict]:
    if not category:
        return CATEGORIES
    key = category.strip().lower()
    return [c for c in CATEGORIES if c["key"] == key or c["name"] in category]


def find_category(text: str) -> str | None:
    """从「运营决策类帮助」这类话里识别分类。"""
    q = text or ""
    for c in CATEGORIES:
        if c["name"] in q or c["key"] in q.lower():
            return c["key"]
    return None
