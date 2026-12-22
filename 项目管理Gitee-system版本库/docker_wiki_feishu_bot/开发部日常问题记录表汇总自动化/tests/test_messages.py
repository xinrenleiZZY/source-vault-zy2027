"""文案逐字比对（脱网）。

需求里的 `xxx（人员类型）` 写法已废止；这里把最终文案钉死，防止回归。
"""

from __future__ import annotations

import datetime as dt
import logging

from clients.feishu.message import MessageClient
from models import FillIssue, IssueKind
from services.check_service import render_issue, render_tail
from services.missing_service import render_text

SUBJECT = "开发部日常问题记录表"


def test_check_bad_date_text() -> None:
    issue = FillIssue(name="张三", kind=IssueKind.BAD_DATE, raw_day="10/16")
    assert render_issue(issue, "2026-10-16") == "日期无法识别（原文 10/16），请改为 2026-10-16 格式"


def test_check_incomplete_text_uses_ideographic_comma() -> None:
    issue = FillIssue(
        name="李四", kind=IssueKind.INCOMPLETE, missing=("问题模块", "是否需周汇总")
    )
    assert render_issue(issue, "2026-10-16") == "「问题模块、是否需周汇总」未填完整"


def test_check_not_recorded_text() -> None:
    issue = FillIssue(name="王五", kind=IssueKind.NOT_RECORDED)
    assert render_issue(issue, "2026-10-16") == "未填写"


def test_check_tail_only_when_someone_still_needs_to_fill() -> None:
    """尾巴只照顾“还需去填”的人；只有日期错误时不加，避免误导。"""
    bad_date = FillIssue(name="张三", kind=IssueKind.BAD_DATE, raw_day="10/16")
    not_recorded = FillIssue(name="李四", kind=IssueKind.NOT_RECORDED)
    incomplete = FillIssue(name="王五", kind=IssueKind.INCOMPLETE, missing=("问题模块",))

    assert render_tail([not_recorded]) == "请以上人员及时补充。"
    assert render_tail([incomplete, bad_date]) == "请以上人员及时补充。"
    assert render_tail([bad_date]) == ""


def test_missing_text_only_not_recorded() -> None:
    issues = [
        FillIssue(name="张三", kind=IssueKind.NOT_RECORDED),
        FillIssue(name="李四", kind=IssueKind.NOT_RECORDED),
    ]
    assert render_text(issues) == f"今日{SUBJECT}张三、李四未填写{{at}}。"


def test_missing_text_with_details() -> None:
    issues = [
        FillIssue(name="张三", kind=IssueKind.NOT_RECORDED),
        FillIssue(name="李四", kind=IssueKind.NOT_RECORDED),
        FillIssue(name="王五", kind=IssueKind.INCOMPLETE, missing=("问题模块",)),
    ]
    assert render_text(issues) == f"今日{SUBJECT}张三、李四未填写（王五缺少：问题模块）{{at}}。"


def test_missing_text_only_incomplete() -> None:
    issues = [
        FillIssue(name="李四", kind=IssueKind.INCOMPLETE, missing=("问题模块",)),
        FillIssue(name="王五", kind=IssueKind.BAD_DATE, raw_day="10/16"),
    ]
    assert render_text(issues) == (
        f"今日{SUBJECT}李四、王五未填写完整（李四缺少：问题模块、王五日期无法识别）{{at}}。"
    )


# ── 发送层：@ 的位置与分隔符 ──
class _FakeBase:
    """替身：只记录发出去的内容，不碰网络。"""

    def __init__(self) -> None:
        self.payloads: list[dict] = []

    def post(self, path: str, payload: dict | None = None, params: dict | None = None) -> dict:
        self.payloads.append(payload or {})
        return {"message_id": "m1"}


def _client() -> tuple[MessageClient, _FakeBase]:
    base = _FakeBase()
    return MessageClient(base, logging.getLogger("test")), base


def _content(payload: dict) -> str:
    import json

    return json.loads(payload["content"])["text"]


def test_send_text_prefixes_mention_with_space() -> None:
    """`check`：@ 在最前面，且与正文之间有一个空格。"""
    client, base = _client()
    client.send_text("oc_x", "今日开发部日常问题记录表未填写，请及时补充。", ["ou_a"])
    assert _content(base.payloads[0]) == (
        '<at user_id="ou_a"></at> 今日开发部日常问题记录表未填写，请及时补充。'
    )


def test_send_text_replaces_at_token_in_place() -> None:
    """`missing`：@ 在句末，用 `{at}` 占位原位替换。"""
    client, base = _client()
    client.send_text("oc_x", "今日开发部日常问题记录表张三未填写{at}。", ["ou_r"])
    assert _content(base.payloads[0]) == (
        '今日开发部日常问题记录表张三未填写<at user_id="ou_r"></at>。'
    )


def test_send_blocks_lines_with_different_mentions() -> None:
    """`check` 的逐行 @：每行一个 mention，行间换行。"""
    client, base = _client()
    client.send_blocks(
        "oc_x",
        [("ou_a", "今日开发部日常问题记录表未填写，请及时补充。"), ("ou_b", "今日开发部日常问题记录表「问题模块」未填写，请及时补充完善。")],
    )
    assert _content(base.payloads[0]) == (
        '<at user_id="ou_a"></at> 今日开发部日常问题记录表未填写，请及时补充。\n'
        '<at user_id="ou_b"></at> 今日开发部日常问题记录表「问题模块」未填写，请及时补充完善。'
    )


def test_message_starts_with_at_and_no_timestamp_leak() -> None:
    """`remind`：没有 @ 时不产生多余空格。"""
    client, base = _client()
    client.send_text("oc_x", "请开发部人员填写《开发部日常问题记录表》。")
    assert _content(base.payloads[0]) == "请开发部人员填写《开发部日常问题记录表》。"


def test_send_text_at_all_prefix() -> None:
    """`remind` 的 @全体成员：官方写法 `<at user_id="all"></at>`，拼在最前。"""
    client, base = _client()
    client.send_text("oc_x", "请开发部人员填写《开发部日常问题记录表》。", at_all=True)
    assert _content(base.payloads[0]) == (
        '<at user_id="all"></at> 请开发部人员填写《开发部日常问题记录表》。'
    )


def test_send_text_at_all_comes_before_people() -> None:
    """同时 @全体 与 @个人时，全体在前。"""
    client, base = _client()
    client.send_text("oc_x", "正文", ["ou_a"], at_all=True)
    assert _content(base.payloads[0]) == (
        '<at user_id="all"></at><at user_id="ou_a"></at> 正文'
    )


def test_send_blocks_never_at_all() -> None:
    """`check` 的逐行 @ 不应带上 @全体（那个能力只在 remind 用）。"""
    client, base = _client()
    client.send_blocks("oc_x", [("ou_a", "今日未填写")])
    assert "all" not in _content(base.payloads[0])


class _FakeNotifier:
    """只记录调用的 notifier 替身。"""

    def __init__(self) -> None:
        self.calls: list[dict] = []

    def send(self, text, at_open_ids=(), at_all=False):  # noqa: ANN001, ANN201
        self.calls.append({"text": text, "at": list(at_open_ids), "at_all": at_all})
        return True


def test_remind_mentions_everyone() -> None:
    """回归：17:00 提醒必须 @ 全体成员（2026-10-16 新要求）。"""
    from services.remind_service import RemindService

    notifier = _FakeNotifier()
    service = RemindService(notifier, None, logging.getLogger("test"))  # type: ignore[arg-type]
    response = service.run(dt.date(2026, 10, 16))  # 周五

    assert len(notifier.calls) == 1
    assert notifier.calls[0]["at_all"] is True
    assert notifier.calls[0]["at"] == []  # 只 @ 全体，不逐个 @
    assert response.data["at_all"] is True


def test_remind_skips_sunday_without_sending() -> None:
    """定时提醒排班不变：周日仍静默跳过，且不 @全体。"""
    from services.remind_service import RemindService

    notifier = _FakeNotifier()
    service = RemindService(notifier, None, logging.getLogger("test"))  # type: ignore[arg-type]
    response = service.run(dt.date(2026, 10, 18))  # 周日

    assert notifier.calls == []
    assert response.status.value == "skipped"


def test_period_text_is_not_reformatted() -> None:
    """防回归：周期文本必须原样出现在上报内容里。"""
    from models import PeriodKey

    period = PeriodKey(
        year=2026, month=12, week_no=1, start=dt.date(2026, 11, 30), end=dt.date(2026, 12, 6)
    )
    assert period.text() == "第一周（11/30-12/6）"
