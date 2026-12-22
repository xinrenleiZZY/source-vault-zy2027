"""全局运行配置（Pydantic Settings）。

约定：
- 所有外部标识（应用 / 表格 / 群）与时间口径集中在此，业务代码禁止硬编码。
- 密钥只从 `.env` 读，用 ``SecretStr`` 包裹，禁止写进代码或日志。
"""

from __future__ import annotations

import os
import sys
from datetime import date
from pathlib import Path
from typing import Final

from pydantic import Field, SecretStr, ValidationError
from pydantic_settings import BaseSettings, SettingsConfigDict

import jxspace_storage

# 冻结成 exe 后 `__file__` 指向打包内部目录，必须改用 exe 所在目录，
# 否则 `_work` 与 `.env` 会落在临时目录里。
PROJECT_ROOT: Final[Path] = (
    Path(sys.executable).resolve().parent
    if getattr(sys, "frozen", False)
    else Path(__file__).resolve().parent
)
WORK_ROOT: Final[Path] = Path(
    os.getenv("KFW_WORK_DIR") or PROJECT_ROOT / "_work"
).expanduser()
WORK_DIR = jxspace_storage.path("kfw", ".", local_root=WORK_ROOT)
LOG_DIR = jxspace_storage.path("kfw", "logs", local_root=WORK_ROOT)
EVIDENCE_DIR = jxspace_storage.path("kfw", "evidence", local_root=WORK_ROOT)
ROSTER_CACHE = jxspace_storage.path("kfw", "roster.json", local_root=WORK_ROOT)

FEISHU_OPEN_API: Final[str] = "https://open.feishu.cn/open-apis"

# ── 消息里表格链接的前缀（与 token 类型必须匹配，否则页面 404）──
# token 是 `/sheets/<token>` 直链 → 用 `.../sheets`；
# token 是 `/wiki/<node>` 知识库节点 → 改用 `https://<域名>/wiki`。
SHEET_URL_PREFIX_DEFAULT: Final[str] = "https://feishu.cn/sheets"

# ── 表格结构契约（顺序即列顺序，不得随意调整）──
ROLE_ORDER: Final[tuple[str, ...]] = ("开发", "设计", "转正助理", "新人助理")
# ⚠️ 这是**业务枚举**（汇总表的人员类型行），不是人员映射。
# 源表出现枚举外的角色 → 报错中断（与“模块值不在表头”同策略），避免静默归类错。
# ── 汇总表列契约（位置以线上表头为准，此处只作兑底默认）──
# 运行时：用文本定位 `年份/月份/周期/人员类型/合计/问题明细`；
# 模块列 = `人员类型` 与 `合计` 之间的**全部**列（上游加列不需改代码）。
SUMMARY_PREFIX_COLS: Final[tuple[str, ...]] = ("年份", "月份", "周期", "人员类型")
SUMMARY_TOTAL_NAME: Final[str] = "合计"
SUMMARY_DETAIL_NAME: Final[str] = "问题明细"
SUMMARY_TAIL_COLS: Final[tuple[str, ...]] = (SUMMARY_TOTAL_NAME, SUMMARY_DETAIL_NAME)
SUMMARY_SCAN_COLS: Final[str] = "AZ"  # 读取范围右边界，留足余量给上游加列

# 8 个模块列（2026-10-16 定稿：新增“产品相关”）；实际仍以表头为准。
MODULE_ORDER: Final[tuple[str, ...]] = (
    "产品相关",
    "沟通协作",
    "流程执行",
    "HS编码",
    "采购/下单",
    "设计相关",
    "资料/文档",
    "其他",
)
SUMMARY_HEADER: Final[tuple[str, ...]] = (*SUMMARY_PREFIX_COLS, *MODULE_ORDER, *SUMMARY_TAIL_COLS)

# 源表列位（表头第 1 行，数据自第 2 行起）
COL_DATE: Final[int] = 0
COL_PERSON: Final[int] = 1
COL_ROLE: Final[int] = 2
COL_MODULE: Final[int] = 3
COL_BRIEF: Final[int] = 4
COL_SOURCE: Final[int] = 5
COL_HANDLING: Final[int] = 6
COL_NEED_WEEKLY: Final[int] = 7

# ── 时间口径 ──
SUNDAY_INDEX: Final[int] = 6
# 两个「周跨度」是**故意分开**的，别合并：
# - MONTH_OWNER_SPAN：判归属月用的天数（周一~周六，**口径不变**）。动了它会让汇总表的周序号整段位移，
#   已有的「第一周（5-10）」这类行就会对不上 → 变成重复追加新行。
# - WEEK_SPAN_DAYS：周汇总的**取值窗口**（周一~周日，含周日）。目的是调休上班的周日也能进汇总。
MONTH_OWNER_SPAN: Final[int] = 6
WEEK_SPAN_DAYS: Final[int] = 7
WEEKLY_FLAG_YES: Final[str] = "是"
WEEKLY_FLAG_NO: Final[str] = "否"
"""`是否需周汇总` 的「否」。`当天问题简述=无` 的行会由 `Normalizer` 自动补上它（只补空白）。"""
BRIEF_NONE_TEXT: Final[str] = "无"

# ── 周期口径（跳月周：先定归属月，再在月内连续编号、不跳号）──
# 归属月 = 该周**周一~周六**（MONTH_OWNER_SPAN）内天数更多的月；平手归上月（等价于取周一所在月）。
# 编号 = 归属该月的周按月内先后连续编号，第一个即“第一周”。
# 单元格文本里的区间 = 该周的**取值窗口**（周一~周日，WEEK_SPAN_DAYS）：
#   同月周 = `第二周（5-11）`（纯「日」）；跳月周 = `第一周（11/30-12/6）`（展开月份）。
PERIOD_TEXT_TEMPLATE: Final[str] = "{week}（{start_day}-{end_day}）"
PERIOD_TEXT_CROSS_TEMPLATE: Final[str] = (
    "{week}（{start_month}/{start_day}-{end_month}/{end_day}）"
)
# 匹配表内已有的周期文本（**线上写的是中文数字**：第一周 / 第二周 …），
# 括号里的日期范围不参与匹配。
PERIOD_RE_PATTERN: Final[str] = r"第\s*([一二三四五六七八九十\d]+)\s*周"

# 填表名单**不写死**：运行时实时拉「开发部群」成员，自动适配入职/离职。
# 人员类型**也不映射**：一律读源表 `C 列`（转正后填表人自己改，历史记录保持原样）。
# 代码内零人名；只需在 `.env` 维护两个例外名单 RUN_NON_FILLERS / RUN_REPORTERS。
# 群昵称带班组前缀（如“开发助理A班-黎如诗”），匹配时按“去前缀后相等”。
NAME_ALIASES: Final[dict[str, str]] = {}


def _split_names(raw: str) -> frozenset[str]:
    """把逗号分隔的姓名串拆成集合（容忍全角逗号、空格）。

    Args:
        raw: 形如 `孙玥,刘欢` 的原文。

    Returns:
        去空白后的姓名集合；空串得到空集。
    """
    text = (raw or "").replace("，", ",")
    return frozenset(part.strip() for part in text.split(",") if part.strip())


# ── 消息文案（业务口径，禁止散落在代码里）──
MESSAGE_AT_TOKEN: Final[str] = "{at}"
"""`@` 占位符：出现时原位替换，否则由客户端拼在最前面。"""

MESSAGE_STYLE_CARD: Final[str] = "card"
"""消息样式：**卡片**（`msg_type=interactive`，排版与链接更好；见 `设计方案.md` §13）。"""
MESSAGE_STYLE_TEXT: Final[str] = "text"
"""消息样式：**纯文本**（历史形态）。作为默认值，保证不改 `.env` 时线上行为一字不变。"""

MSG_SUBJECT: Final[str] = "开发部日常问题记录表"
MSG_REMIND: Final[str] = (
    "请开发部人员填写《开发部日常问题记录表》，记录今日工作中遇到的问题及处理情况。"
)
REMIND_AT_ALL: Final[bool] = True
"""17:00 提醒是否 @ 全体成员。

飞书文本消息的 `@所有人` 写法是 `<at user_id="all"></at>`；
⚠️ 前置条件：**所在群必须开启了「@所有人」功能**，否则不生效（消息本身仍会正常发出）。
"""
# `check` 三条是**短句**：卡片里逐行 `@某人 短句`，表名与「请及时补充」不再每行重复
MSG_CHECK_NOT_RECORDED: Final[str] = "未填写"
MSG_CHECK_INCOMPLETE: Final[str] = "「{fields}」未填完整"
MSG_CHECK_BAD_DATE: Final[str] = "日期无法识别（原文 {raw}），请改为 {example} 格式"
MSG_CHECK_TAIL: Final[str] = "请以上人员及时补充。"
"""共性尾巴：只在有人属于「还需去填」类（未填写 / 未填完整）时出现，正文末尾单独一行。"""
MSG_MISSING: Final[str] = "今日{subject}{names}未填写{at}。"
MSG_MISSING_DETAILED: Final[str] = "今日{subject}{names}未填写（{details}）{at}。"
MSG_MISSING_INCOMPLETE_ONLY: Final[str] = "今日{subject}{names}未填写完整（{details}）{at}。"
DETAIL_SEPARATOR: Final[str] = "、"

# ── 周汇总通知（写入成功/失败都通知通报接收人）──
MSG_WEEKLY_DONE: Final[str] = "{subject} {period}汇总完成：共 {total} 条记录（{breakdown}）{at}。"
MSG_WEEKLY_FAILED: Final[str] = "{subject} {period}汇总失败：{reason}{at}。"
WEEKLY_RETRY_ATTEMPTS: Final[int] = 2
"""周汇总的整体尝试次数（含首次）。

只对 `FeishuError`（读表/写表瞬时故障）重试；`DataError`（数据脏）**不重试**——数据没变，重试必然同样失败。
重试是安全的：同周重复执行是**覆盖**，不会脏数据。
"""
WEEKLY_RETRY_WAIT: Final[float] = 5.0
"""两次尝试之间的等待秒数。"""
NOTIFY_ATTEMPTS: Final[int] = 2
"""通知消息的发送尝试次数（含首次）。仍失败只记 warning，**不改任务成败**。"""


class Settings(BaseSettings):
    """运行期配置，可用环境变量或 `.env` 覆盖。

    Attributes:
        feishu_app_id: 飞书应用 ID（非机密，可留默认）。
        feishu_app_secret: 飞书应用密钥，**只从 `.env` 读**。
        feishu_chat_id: 开发部群 `oc_...`；侦查后用 `_probe.py` 回填。
        feishu_spreadsheet_token: 含源表与问题汇总表的表格 token。
        feishu_sheet_id_daily: 源表《日常问题记录》页签 ID。
        feishu_sheet_id_summary: 问题汇总表页签 ID。
        feishu_sheet_url_prefix: 消息里表格链接的前缀（`/sheets` 或 `/wiki`）。
        run_group_hint: 群名关键词，用于从机器人所在群中自动锁定目标群。
        run_non_fillers: 群成员中不参与点名的人（逗号分隔，如 `孙玥`）。
        run_reporters: 通报接收人（逗号分隔），`missing` 要 @ 他们。
        run_dry_run: 安全阀；True 时只读并记录计划，不发消息、不写表。
        run_message_style: 消息样式（`card` 卡片 / `text` 纯文本）；默认 `text`。
        run_log_level: 日志级别。
        http_timeout: 单次请求超时（秒）。
        http_retry_attempts: 网络类失败的最大尝试次数。
        http_retry_wait_min: 重试退避下界（秒）。
        http_retry_wait_max: 重试退避上界（秒）。
        token_refresh_margin: token 提前重取的余量（秒）。
        daily_scan_rows: 源表读取行数上限（防整表过大）。
        summary_scan_rows: 汇总表读取行数上限（定位已有行用）。
        record_name: 消息文案里的表格名。
    """

    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / ".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    feishu_app_id: str = "cli_a9241a0c41799cd1"
    feishu_app_secret: SecretStr = Field(default=SecretStr(""))
    feishu_chat_id: str = ""
    feishu_spreadsheet_token: str = "NxLusK5MthutlBt7D5PcMGjcnXs"
    feishu_sheet_id_daily: str = "0QiyKI"
    feishu_sheet_id_summary: str = "PTLscI"
    feishu_sheet_url_prefix: str = SHEET_URL_PREFIX_DEFAULT

    run_group_hint: str = "开发部"
    run_non_fillers: str = ""
    run_reporters: str = ""
    run_dry_run: bool = False
    run_message_style: str = MESSAGE_STYLE_TEXT
    run_log_level: str = "INFO"

    http_timeout: float = 15.0
    http_retry_attempts: int = 3
    http_retry_wait_min: float = 1.0
    http_retry_wait_max: float = 8.0
    token_refresh_margin: int = 300

    daily_scan_rows: int = 2000
    summary_scan_rows: int = 200
    record_name: str = "开发部日常问题记录表"

    def secret_value(self) -> str:
        """返回明文密钥（仅限 clients 层取用，禁止打印或落日志）。

        Returns:
            应用密钥明文；未配置时为空串。
        """
        return self.feishu_app_secret.get_secret_value()

    @property
    def non_fillers(self) -> frozenset[str]:
        """不参与点名的群成员（来源 `RUN_NON_FILLERS`）。

        Returns:
            姓名集合；未配置时为空集。
        """
        return _split_names(self.run_non_fillers)

    @property
    def reporters(self) -> frozenset[str]:
        """通报接收人（来源 `RUN_REPORTERS`）。

        Returns:
            姓名集合；未配置时为空集。
        """
        return _split_names(self.run_reporters)

    def require_secret(self) -> str:
        """取密钥，缺失即报配置错误。

        Returns:
            应用密钥明文。

        Raises:
            RuntimeError: `.env` 里没有 `FEISHU_APP_SECRET`。
        """
        secret = self.secret_value()
        if not secret:
            raise RuntimeError(
                f"缺少 FEISHU_APP_SECRET：请在 {PROJECT_ROOT / '.env'} 中填写。"
            )
        return secret


def load_settings() -> Settings:
    """加载配置，把校验失败转成一句人话。

    Returns:
        已校验的运行配置。

    Raises:
        RuntimeError: 环境变量 / `.env` 取值非法。
    """
    try:
        return Settings()  # type: ignore[call-arg]
    except ValidationError as exc:
        raise RuntimeError(f"配置校验失败：{exc}") from exc


def is_workday(day: date) -> bool:
    """判定是否填写日（口径：周一~周六，周日休息）。

    Args:
        day: 待判定日期。

    Returns:
        是工作日返回 True。

    Note:
        暂不含法定节假日；若要含，在此扩展并复用同一闸门。
    """
    return day.weekday() != SUNDAY_INDEX
