# -*- coding: utf-8 -*-
"""纯逻辑单测：姓名归一、消息渲染。不联网。"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.reminder.match import Resolver, normalize  # noqa: E402
from app.reminder.message import render  # noqa: E402

NOISE = ["桓荣", "久昇", "IT部", "IT助理", "A班", "B班"]


def test_normalize_variants():
    assert normalize("IT部A班-张莺弋", NOISE) == "张莺弋"
    assert normalize("张莺弋", NOISE) == "张莺弋"
    assert normalize("张莺弋-IT部A班-桓荣", NOISE) == "张莺弋"
    assert normalize("IT助理B班-廖喻婷", NOISE) == "廖喻婷"
    assert normalize("余文俊-IT部A班", NOISE) == "余文俊"
    assert normalize("视觉助理A班-植瑞清", NOISE) == "植瑞清"


def _members():
    return [
        {"member_id": "ou_1", "name": "IT部A班-张莺弋"},
        {"member_id": "ou_2", "name": "IT部B班-何敏"},
        {"member_id": "ou_3", "name": "余文俊-IT部A班-桓荣"},
        {"member_id": "ou_4", "name": "IT部A班-邱毅"},
        {"member_id": "ou_5", "name": "张莺弋"},
    ]


def test_resolver_ok_and_ambiguous():
    r = Resolver(_members(), NOISE)
    assert r.resolve("张莺弋")[0] is None  # 两个张莺弋 -> 歧义，不乱 @
    assert r.resolve("IT部B班-何敏") == ("ou_2", "ok")
    assert r.resolve("余文俊") == ("ou_3", "ok")
    assert r.resolve("查无此人") == (None, "missing")


def test_render_groups_and_marks():
    targets = [
        {"name": "何敏", "open_id": "ou_2", "status": "ok", "tasks": [
            {"task_name": "新版产品分类表第三版", "department": "产品开发部", "priority": "P1", "due": "2026-12-10"},
            {"task_name": "新品产品分类表第二版", "department": "产品开发部", "priority": "P1", "due": ""},
        ]},
        {"name": "某人", "open_id": None, "status": "missing", "tasks": [
            {"task_name": "单一窗口报关单数据提取", "department": "财务部", "priority": "P0", "due": ""},
        ]},
    ]
    text = render(targets, "2026-12-08")
    assert "未开始 3 项" in text
    assert '<at user_id="ou_2">何敏</at>' in text
    assert "群内未匹配到该成员" in text
    assert text.index("[P0]") < 10 ** 9
