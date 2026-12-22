"""阶段 0 只读侦查：把未知变成事实。

只做 GET，不写表、不发消息。产物：
- `_work/evidence/probe_*.json`：原始响应与解析结论（含第二批：人员对照、日期体检、`H=是` 聚合、汇总表非空行、其余页签表头）
- `_work/roster_draft.json`：按人员类型分组的 ROSTER 草稿 + 群昵称↔源表简称对照
- `_work/logs/probe_*.log`：全过程日志

用法：
    python _probe.py
    python _probe.py --chat-id oc_xxx        # 跳过群列表，直接指定目标群
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
import time
from collections import Counter
from datetime import date, datetime, timedelta
from typing import Any, Final

import requests
from config import (
    COL_BRIEF,
    COL_DATE,
    COL_MODULE,
    COL_NEED_WEEKLY,
    COL_PERSON,
    COL_ROLE,
    EVIDENCE_DIR,
    FEISHU_OPEN_API,
    LOG_DIR,
    ROLE_ORDER,
    SUMMARY_HEADER,
    SUMMARY_SCAN_COLS,
    WEEKLY_FLAG_YES,
    load_settings,
)
from tenacity import (
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)
from utils.logger import setup_logger

TOKEN_PATH: Final[str] = "/auth/v3/tenant_access_token/internal"
PAGE_SIZE: Final[int] = 100
SUMMARY_TOTAL_COL: Final[int] = SUMMARY_HEADER.index("合计")
EXTRA_SHEET_TITLES: Final[tuple[str, ...]] = ("周问题汇总", "使用规则", "漏填补填记录")
_DATE_FORMATS: Final[tuple[str, ...]] = (
    "%Y-%m-%d",
    "%Y/%m/%d",
    "%Y.%m.%d",
    "%Y-%m-%d %H:%M:%S",
    "%Y/%m/%d %H:%M:%S",
)


class ProbeError(RuntimeError):
    """侦查期间的可预期失败（鉴权 / 权限 / 参数）。"""


def _setup_console() -> None:
    """把控制台切到 UTF-8，避免中文 Windows 下 GBK 编码炸流程。"""
    for stream in (sys.stdout, sys.stderr):
        if stream is None or not hasattr(stream, "reconfigure"):
            continue
        stream.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[union-attr]


def _setup_logging(level: str) -> logging.Logger:
    """日志同时写文件与 stderr（无控制台时只写文件）。

    Args:
        level: 日志级别名。

    Returns:
        已配置的 logger。
    """
    return setup_logger("probe", LOG_DIR, "probe", level)


class FeishuClient:
    """最小可用的只读飞书客户端：token 缓存 + 重试 + 错误码转异常。"""

    def __init__(self, app_id: str, app_secret: str, logger: logging.Logger,
                 attempts: int, wait_min: float, wait_max: float, timeout: float) -> None:
        self._app_id = app_id
        self._secret = app_secret
        self._log = logger
        self._attempts = attempts
        self._wait_min = wait_min
        self._wait_max = wait_max
        self._timeout = timeout
        self._session = requests.Session()
        self._token = ""
        self._expire_at = 0.0

    def token(self) -> str:
        """取 tenant_access_token（进程内缓存，提前 5 分钟续期）。

        Returns:
            有效 token。

        Raises:
            ProbeError: 应用凭证无效或飞书返回非 0。
        """
        if self._token and time.monotonic() < self._expire_at:
            return self._token
        payload = {"app_id": self._app_id, "app_secret": self._secret}
        resp = self._post_json(FEISHU_OPEN_API + TOKEN_PATH, payload)
        if resp.get("code") != 0:
            raise ProbeError(f"获取 token 失败：code={resp.get('code')} msg={resp.get('msg')}")
        self._token = resp["tenant_access_token"]
        self._expire_at = time.monotonic() + max(int(resp.get("expire", 7200)) - 300, 60)
        self._log.info("已获取 tenant_access_token（%s 秒后过期）", resp.get("expire"))
        return self._token

    @retry(
        retry=retry_if_exception_type(requests.RequestException),
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=1, max=8),
        reraise=True,
    )
    def _post_json(self, url: str, payload: dict[str, Any]) -> dict[str, Any]:
        resp = self._session.post(url, json=payload, timeout=self._timeout)
        resp.raise_for_status()
        return resp.json()

    @retry(
        retry=retry_if_exception_type(requests.RequestException),
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=1, max=8),
        reraise=True,
    )
    def _get_json(self, path: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        headers = {"Authorization": f"Bearer {self.token()}"}
        resp = self._session.get(
            FEISHU_OPEN_API + path, params=params, headers=headers, timeout=self._timeout
        )
        resp.raise_for_status()
        return resp.json()

    def get(self, path: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        """发起只读请求并断言业务码为 0。

        Args:
            path: 以 `/` 开头的接口路径。
            params: 查询参数。

        Returns:
            响应体中的 `data` 段。

        Raises:
            ProbeError: 飞书业务码非 0（权限不足等）。
        """
        body = self._get_json(path, params)
        if body.get("code") != 0:
            raise ProbeError(
                f"GET {path} 失败：code={body.get('code')} msg={body.get('msg')}"
            )
        return body.get("data") or {}

    def page(self, path: str, params: dict[str, Any] | None = None) -> list[dict[str, Any]]:
        """翻页拉全量列表接口。

        Args:
            path: 接口路径。
            params: 附加查询参数（会自动补 `page_size`）。

        Returns:
            所有分页的 items 拼接结果。
        """
        items: list[dict[str, Any]] = []
        query = dict(params or {})
        query["page_size"] = PAGE_SIZE
        while True:
            data = self.get(path, query)
            items.extend(data.get("items") or [])
            if not data.get("has_more") or not data.get("page_token"):
                return items
            query["page_token"] = data["page_token"]


def probe_chats(client: FeishuClient, hint: str, logger: logging.Logger) -> dict[str, Any]:
    """列出机器人所在群，按关键词锁定目标群。

    Args:
        client: 只读客户端。
        hint: 群名关键词（如「开发部」）。
        logger: 日志器。

    Returns:
        含 `chats` 与 `picked_chat_id` 的结论字典。
    """
    chats = client.page("/im/v1/chats", {"user_id_type": "open_id"})
    brief = [
        {"chat_id": c.get("chat_id"), "name": (c.get("name") or "").strip()}
        for c in chats
    ]
    picked = next((c for c in brief if hint and hint in (c["name"] or "")), None)
    logger.info("机器人所在群 %d 个，关键词「%s」命中：%s", len(brief), hint,
                picked["name"] if picked else "无")
    return {"chats": brief, "picked_chat_id": (picked or {}).get("chat_id", "")}


def probe_members(client: FeishuClient, chat_id: str, logger: logging.Logger) -> list[dict[str, str]]:
    """拉群成员（姓名 + open_id），作为名单草稿。

    Args:
        client: 只读客户端。
        chat_id: 目标群 ID。
        logger: 日志器。

    Returns:
        形如 `[{"name": ..., "open_id": ...}]` 的列表。
    """
    if not chat_id:
        logger.warning("未指定群，跳过成员侦查")
        return []
    members = client.page(f"/im/v1/chats/{chat_id}/members", {"member_id_type": "open_id"})
    rows = [
        {"name": (m.get("name") or "").strip(), "open_id": m.get("member_id", "")}
        for m in members
        if m.get("member_id")
    ]
    logger.info("群成员 %d 人", len(rows))
    return rows


def probe_sheets(client: FeishuClient, token: str, logger: logging.Logger) -> list[dict[str, Any]]:
    """列出表格的所有页签，用于确认 `PTLscI` 的真实名称。

    Args:
        client: 只读客户端。
        token: spreadsheet token。
        logger: 日志器。

    Returns:
        页签列表（含 sheet_id / title / 行列数）。
    """
    data = client.get(f"/sheets/v3/spreadsheets/{token}/sheets/query")
    sheets = []
    for item in data.get("sheets") or []:
        grid = item.get("grid_properties") or {}
        sheets.append({
            "sheet_id": item.get("sheet_id"),
            "title": item.get("title"),
            "index": item.get("index"),
            "row_count": grid.get("row_count"),
            "column_count": grid.get("column_count"),
        })
    logger.info("页签 %d 个：%s", len(sheets), [s["title"] for s in sheets])
    return sheets


def read_range(client: FeishuClient, token: str, sheet_id: str, a1: str) -> list[list[Any]]:
    """读一段区域的文本值。

    Args:
        client: 只读客户端。
        token: spreadsheet token。
        sheet_id: 页签 ID。
        a1: A1 记法区域（如 `A1:M20`）。

    Returns:
        二维字符串数组；空区域返回空列表。
    """
    data = client.get(
        f"/sheets/v2/spreadsheets/{token}/values/{sheet_id}!{a1}",
        {"valueRenderOption": "ToString", "dateTimeRenderOption": "FormattedString"},
    )
    return (data.get("valueRange") or {}).get("values") or []


def analyse_records(rows: list[list[Any]]) -> dict[str, Any]:
    """对源表做结构体检：表头、空行、日期格式、关键列取值分布。

    Args:
        rows: 源表二维数组（自行保证跳过表头行）。

    Returns:
        体检结论字典。
    """

    # 飞书空单元格返回 null，不能直接用 str() 判空（None 会变成 "None"）
    data_rows = [r for r in rows if any(c is not None and str(c).strip() for c in r)]
    person_rows = [r for r in data_rows if cell(r, COL_PERSON)]
    dates = [cell(r, COL_DATE) for r in person_rows if cell(r, COL_DATE)]
    return {
        "total_rows_read": len(rows),
        "non_empty_rows": len(data_rows),
        "rows_with_person": len(person_rows),
        "blank_row_count": len(data_rows) - len(person_rows),
        "row_numbers_with_person": [
            i + 2 for i, r in enumerate(rows) if cell(r, COL_PERSON)
        ][:40],
        "date_samples": dates[:15],
        "date_length_counter": dict(Counter(len(d) for d in dates)),
        "role_counter": dict(Counter(cell(r, COL_ROLE) for r in person_rows)),
        "module_counter": dict(Counter(cell(r, COL_MODULE) for r in person_rows)),
        "need_weekly_counter": dict(Counter(cell(r, COL_NEED_WEEKLY) for r in person_rows)),
        "brief_has_newline": sum(1 for r in person_rows if "\n" in cell(r, COL_BRIEF)),
    }


def _dump(name: str, payload: Any) -> str:
    """把侦查原始数据落盘，便于事后核对。

    Args:
        name: 文件名片段。
        payload: 可 JSON 序列化的内容。

    Returns:
        落盘文件的绝对路径字符串。
    """
    EVIDENCE_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    path = EVIDENCE_DIR / f"probe_{stamp}_{name}.json"
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return str(path)


def parse_day(text: str) -> date | None:
    """解析源表日期（容忍 `-` / `/` / `.`、带时间、无前导零）。

    Args:
        text: 单元格原文。

    Returns:
        解析出的日期；无法识别返回 None。
    """
    raw = (text or "").strip()
    for fmt in _DATE_FORMATS:
        try:
            return datetime.strptime(raw, fmt).date()
        except ValueError:
            continue
    return None


def cell(row: list[Any], idx: int) -> str:
    """取单元格文本（飞书空单元格返回 null）。

    Args:
        row: 一行的单元格数组。
        idx: 0 基列号。

    Returns:
        去空白后的文本；越界或 null 返回空串。
    """
    value = row[idx] if idx < len(row) else ""
    if value is None:
        return ""
    return str(value).strip()


def probe_roster(daily_rows: list[list[Any]], members: list[dict[str, str]]) -> dict[str, Any]:
    """源表人员 vs 群成员对照（含带班组前缀的简称推导）。

    Args:
        daily_rows: 源表数据行（不含表头）。
        members: 群成员（name / open_id）。

    Returns:
        人员统计、昵称↔简称配对、两侧的落单名单。
    """
    people: dict[str, dict[str, Any]] = {}
    for row in daily_rows:
        person = cell(row, COL_PERSON)
        if not person:
            continue
        entry = people.setdefault(person, {"count": 0, "roles": Counter()})
        entry["count"] += 1
        entry["roles"][cell(row, COL_ROLE)] += 1

    pairs: list[dict[str, str]] = []
    group_only: list[dict[str, str]] = []
    matched: set[str] = set()
    for member in members:
        nickname = member["name"]
        short = nickname.split("-")[-1].strip() if "-" in nickname else nickname
        if short in people:
            pairs.append({"nickname": nickname, "sheet_name": short, "open_id": member["open_id"]})
            matched.add(short)
        else:
            group_only.append({"nickname": nickname, "short_guess": short, "open_id": member["open_id"]})

    return {
        "sheet_people": [
            {"name": name, "count": data["count"], "roles": dict(data["roles"])}
            for name, data in sorted(people.items())
        ],
        "group_to_sheet": pairs,
        "group_only": group_only,
        "sheet_only": sorted(set(people) - matched),
    }


def build_roster_draft(roster: dict[str, Any]) -> dict[str, Any]:
    """把源表人员按人员类型归组，产出可直接粘贴的 ROSTER 草稿。

    Args:
        roster: `probe_roster` 的返回值。

    Returns:
        按角色分组的名单草稿 + 角色冲突清单。
    """
    draft: dict[str, list[str]] = {role: [] for role in ROLE_ORDER}
    conflicts: list[dict[str, Any]] = []
    for item in roster["sheet_people"]:
        roles = [role for role in item["roles"] if role in draft]
        if len(roles) == 1:
            draft[roles[0]].append(item["name"])
        else:
            conflicts.append({"name": item["name"], "roles": item["roles"], "count": item["count"]})
    return {"roles": draft, "conflicts": conflicts}


def probe_dates(daily_rows: list[list[Any]]) -> dict[str, Any]:
    """日期列体检：原始写法分布 + 可解析边界。

    Args:
        daily_rows: 源表数据行。

    Returns:
        原始格式计数、无法解析的样本、最小/最大日期。
    """
    raw = Counter(cell(row, COL_DATE) for row in daily_rows if cell(row, COL_PERSON))
    parsed = {text: parse_day(text) for text in raw}
    days = [day for day in parsed.values() if day is not None]
    return {
        "raw_formats": dict(raw.most_common(40)),
        "unparsable": sorted([text for text, day in parsed.items() if day is None and text]),
        "min_date": min(days).isoformat() if days else "",
        "max_date": max(days).isoformat() if days else "",
    }


def probe_weekly_yes(daily_rows: list[list[Any]]) -> dict[str, Any]:
    """`H 列 = 是` 的行按日期聚合，用于试算周汇总范围。

    Args:
        daily_rows: 源表数据行。

    Returns:
        总条数与逐日明细（含所属周的周一）。
    """
    buckets: Counter = Counter()
    for row in daily_rows:
        if cell(row, COL_NEED_WEEKLY) != WEEKLY_FLAG_YES:
            continue
        day = parse_day(cell(row, COL_DATE))
        if day is not None:
            buckets[day] += 1
    return {
        "total": sum(buckets.values()),
        "by_day": [
            {
                "date": day.isoformat(),
                "count": count,
                "week_monday": (day - timedelta(days=day.weekday())).isoformat(),
            }
            for day, count in sorted(buckets.items())
        ],
    }


def probe_summary_rows(summary_rows: list[list[Any]]) -> dict[str, Any]:
    """汇总表体检：所有非空行 + 最后一个可用行号。

    Args:
        summary_rows: 汇总表二维数组（含表头）。

    Returns:
        非空行清单与末尾行号。
    """
    filled: list[dict[str, Any]] = []
    for offset, row in enumerate(summary_rows[1:], start=2):
        if not any(cell(row, i) for i in range(4)):
            continue
        filled.append({
            "row": offset,
            "year": cell(row, 0),
            "month": cell(row, 1),
            "period": cell(row, 2),
            "role": cell(row, 3),
            "total": cell(row, SUMMARY_TOTAL_COL),
        })
    return {"filled_rows": filled, "last_filled_row": filled[-1]["row"] if filled else 1}


def probe_extra_sheets(
    client: FeishuClient, token: str, sheets: list[dict[str, Any]]
) -> dict[str, Any]:
    """读其余页签的表头，弄清用途（不参与汇总）。

    Args:
        client: 只读客户端。
        token: spreadsheet token。
        sheets: 页签元信息列表。

    Returns:
        页签名 → 前几行内容。
    """
    out: dict[str, Any] = {}
    for sheet in sheets:
        title = sheet.get("title") or ""
        if title not in EXTRA_SHEET_TITLES:
            continue
        rows = read_range(client, token, sheet["sheet_id"], "A1:H6")
        out[title] = {"sheet_id": sheet["sheet_id"], "head": rows[:6]}
    return out


def run(args: argparse.Namespace, logger: logging.Logger) -> dict[str, Any]:
    """执行全部只读侦查步骤。

    Args:
        args: 命令行参数。
        logger: 日志器。

    Returns:
        结构化侦查结论。

    Raises:
        ProbeError: 鉴权或权限类失败。
    """
    settings = load_settings()
    client = FeishuClient(
        settings.feishu_app_id,
        settings.require_secret(),
        logger,
        settings.http_retry_attempts,
        settings.http_retry_wait_min,
        settings.http_retry_wait_max,
        settings.http_timeout,
    )
    chats = probe_chats(client, settings.run_group_hint, logger)
    chat_id = args.chat_id or chats["picked_chat_id"]
    members = probe_members(client, chat_id, logger)
    sheets = probe_sheets(client, settings.feishu_spreadsheet_token, logger)

    token = settings.feishu_spreadsheet_token
    summary_rows = read_range(
        client,
        token,
        settings.feishu_sheet_id_summary,
        f"A1:{SUMMARY_SCAN_COLS}{settings.summary_scan_rows}",
    )
    daily_rows = read_range(
        client, token, settings.feishu_sheet_id_daily, f"A1:H{settings.daily_scan_rows}"
    )
    logger.info("读出 汇总表 %d 行 / 源表 %d 行", len(summary_rows), len(daily_rows))

    records = daily_rows[1:]
    roster = probe_roster(records, members)
    report = {
        "chat": chats,
        "selected_chat_id": chat_id,
        "member_count": len(members),
        "sheets": sheets,
        "summary_header_row": summary_rows[0] if summary_rows else [],
        "summary_header_expected": list(SUMMARY_HEADER),
        "summary_first_rows": summary_rows[1:16],
        "daily_header_row": daily_rows[0] if daily_rows else [],
        "records": analyse_records(records),
        "roster": roster,
        "roster_draft": build_roster_draft(roster),
        "dates": probe_dates(records),
        "weekly_yes": probe_weekly_yes(records),
        "summary_scan": probe_summary_rows(summary_rows),
        "other_sheets": probe_extra_sheets(client, token, sheets),
    }
    evidence = {
        "report": report,
        "summary_values": summary_rows,
        "daily_values_head": daily_rows[:60],
        "probe_path": _dump("report", report),
    }
    draft = {
        "chat_id": chat_id,
        "note": "roles 可直接粘贴进 config.ROSTER；group_to_sheet 为群昵称→源表简称",
        "roles": report["roster_draft"]["roles"],
        "conflicts": report["roster_draft"]["conflicts"],
        "non_fillers": sorted(settings.non_fillers),
        "reporters": sorted(settings.reporters),
        "group_to_sheet": roster["group_to_sheet"],
        "group_only": roster["group_only"],
        "sheet_only": roster["sheet_only"],
        "members": members,
    }
    draft_path = EVIDENCE_DIR.parent / "roster_draft.json"
    draft_path.write_text(json.dumps(draft, ensure_ascii=False, indent=2), encoding="utf-8")
    evidence["roster_draft"] = str(draft_path)
    logger.info("侦查产物：%s", evidence["probe_path"])
    return evidence


def main() -> int:
    """入口：返回进程退出码（0 成功 / 1 业务失败 / 2 配置或鉴权失败）。

    Returns:
        进程退出码。
    """
    _setup_console()
    parser = argparse.ArgumentParser(description="开发部问题记录表只读侦查")
    parser.add_argument("--chat-id", default="", help="直接指定开发部群 oc_...")
    args = parser.parse_args()

    settings = None
    try:
        settings = load_settings()
    except RuntimeError as exc:
        sys.stderr.write(f"{exc}\n" if sys.stderr is not None else "")
        return 2
    logger = _setup_logging(settings.run_log_level)

    try:
        result = run(args, logger)
    except RuntimeError as exc:
        logger.error("侦查失败：%s", exc)
        sys.stdout.write(json.dumps(
            {"status": "failed", "task": "probe", "message": str(exc)}, ensure_ascii=False
        ) + "\n")
        return 2
    sys.stdout.write(json.dumps(
        {"status": "success", "task": "probe", "data": result}, ensure_ascii=False, indent=2
    ) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
