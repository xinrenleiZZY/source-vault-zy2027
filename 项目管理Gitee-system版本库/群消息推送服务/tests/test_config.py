"""配置解析的单元测试（TS-1）。"""

from __future__ import annotations

import json
from pathlib import Path

from app.config import parse_at_map, parse_at_map_file, parse_groups, settings


def test_parse_groups_supports_three_writing_styles() -> None:
    compact = parse_groups("运营一组:oc_aaa,运营二组:oc_bbb")
    assert compact == [
        {"name": "运营一组", "chat_id": "oc_aaa"},
        {"name": "运营二组", "chat_id": "oc_bbb"},
    ]

    as_list = parse_groups(json.dumps([{"name": "运营一组", "chat_id": "oc_aaa"}]))
    assert as_list == [{"name": "运营一组", "chat_id": "oc_aaa"}]

    as_object = parse_groups(json.dumps({"运营一组": "oc_aaa"}))
    assert as_object == [{"name": "运营一组", "chat_id": "oc_aaa"}]

    # 只有 chat_id 时，用 chat_id 作为展示名
    bare = parse_groups("oc_only")
    assert bare == [{"name": "oc_only", "chat_id": "oc_only"}]


def test_parse_groups_empty() -> None:
    assert parse_groups("") == []


def test_parse_at_map_supports_json_and_inline() -> None:
    assert parse_at_map('{"运营A":"ou_1"}') == {"运营A": "ou_1"}
    assert parse_at_map("运营A:ou_1,运营B:ou_2") == {"运营A": "ou_1", "运营B": "ou_2"}
    assert parse_at_map("") == {}


def test_parse_at_map_file_ignores_non_person_entries(tmp_path: Path) -> None:
    path = tmp_path / "at_map.json"
    path.write_text(
        json.dumps(
            {
                "FEISHU_APP_ID": "cli_x",
                "某个应用": "cli_app",
                "运营A": "ou_1",
            }
        ),
        encoding="utf-8",
    )
    assert parse_at_map_file(path) == {"运营A": "ou_1"}


def test_parse_at_map_file_keeps_union_id_and_user_id(tmp_path: Path) -> None:
    """@ 名单可以填 union_id（on_）/ user_id（u_），不能只放行 open_id（TS-1）"""
    path = tmp_path / "at_map.json"
    path.write_text(
        json.dumps(
            {
                "FEISHU_APP_ID": "cli_x",
                "运营A": "on_union_1",
                "运营B": "ou_open_2",
                "运营C": "u_user_3",
            }
        ),
        encoding="utf-8",
    )
    assert parse_at_map_file(path) == {
        "运营A": "on_union_1",
        "运营B": "ou_open_2",
        "运营C": "u_user_3",
    }


def test_default_mode_is_post_md() -> None:
    """默认消息形态为富文本表格：卡片的 <at id=> 不支持 union_id（见 CHANGELOG）"""
    assert settings.default_mode == "post_md"


def test_parse_at_map_file_missing_or_broken(tmp_path: Path) -> None:
    assert parse_at_map_file(tmp_path / "nope.json") == {}
    broken = tmp_path / "broken.json"
    broken.write_text("{ not json", encoding="utf-8")
    assert parse_at_map_file(broken) == {}
