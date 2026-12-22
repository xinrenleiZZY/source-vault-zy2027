"""@ 名单匹配的单元测试（TS-1）：改名、调岗后仍能 @ 到同一个人。"""

from __future__ import annotations

import json
import logging

from app.config import settings
from app.mentions import BY_NAME, EXACT, NONE, match_user, personal_name, resolve_mentions
from app.schemas import SendRequest
from app.services import build_payload

ROSTER = {
    "运营A班-李柳娟": "on_liu",
    "运营B班-李永琪": "on_li",
}


def test_exact_match_wins() -> None:
    assert match_user("运营B班-李永琪", ROSTER) == ("on_li", EXACT)
    assert match_user(" 运营B班-李永琪 ", ROSTER) == ("on_li", EXACT)


def test_falls_back_to_personal_name_after_rename() -> None:
    """请求写「运营助理B班-李永琪」、名单写「运营B班-李永琪」时仍能命中"""
    assert personal_name("运营助理B班-李永琪") == "李永琪"
    assert match_user("运营助理B班-李永琪", ROSTER) == ("on_li", BY_NAME)
    assert match_user("运营-李永琪", ROSTER) == ("on_li", BY_NAME)
    assert match_user("运营A班-李永琪", ROSTER) == ("on_li", BY_NAME)


def test_normalizes_fullwidth_and_spaces() -> None:
    assert match_user("运营Ｂ班－李永琪", {"运营B班-李永琪": "on_li"}) == ("on_li", EXACT)
    assert match_user("运营 B 班 - 李 永 琪", {"运营B班-李永琪": "on_li"}) == ("on_li", EXACT)


def test_duplicate_personal_name_is_ambiguous_and_skipped() -> None:
    roster = {"运营A班-李永琪": "on_a", "运营B班-李永琪": "on_b"}
    assert match_user("运营助理B班-李永琪", roster) == (None, NONE)


def test_aliases_pointing_to_same_user_are_not_ambiguous() -> None:
    roster = {"运营A班-李永琪": "on_li", "运营助理B班-李永琪": "on_li"}
    assert match_user("运营-李永琪", roster) == ("on_li", BY_NAME)


def test_unknown_operator_is_unmatched() -> None:
    assert match_user("运营Z班-陌生人", ROSTER) == (None, NONE)
    assert match_user("", ROSTER) == (None, NONE)
    assert match_user("运营B班-李永琪", {}) == (None, NONE)


def test_resolve_mentions_dedupes_and_reports() -> None:
    resolved, unmatched, by_name = resolve_mentions(
        ["运营B班-李永琪", "运营助理B班-李永琪", "运营B班-李永琪", "运营Z班-陌生人", ""],
        ROSTER,
    )
    assert resolved == {
        "运营B班-李永琪": "on_li",
        "运营助理B班-李永琪": "on_li",
    }
    assert unmatched == ["运营Z班-陌生人"]
    assert by_name == ["运营助理B班-李永琪"]


def test_build_payload_mentions_renamed_operator_and_reports_unmatched(
    monkeypatch, caplog
) -> None:
    monkeypatch.setattr(settings, "feishu_at_map", json.dumps({"运营助理B班-李永琪": "on_li"}))
    request = SendRequest(
        rows=[
            ["店铺A", "运营B班-李永琪", "指标1", "1.28%", "APR 6.83%", "6 Outstanding defects", ""],
            ["店铺B", "运营Z班-陌生人", "指标1", "1.28%", "APR 6.83%", "6 Outstanding defects", ""],
        ]
    )

    with caplog.at_level(logging.WARNING, logger="app.services"):
        payload = build_payload(request)

    assert payload["at_unmatched"] == ["运营Z班-陌生人"]
    content = json.loads(payload["content"])
    ats = [
        element["user_id"]
        for row in content["zh_cn"]["content"]
        for element in row
        if element.get("tag") == "at"
    ]
    assert ats == ["on_li"]
    assert "运营Z班-陌生人" in caplog.text
