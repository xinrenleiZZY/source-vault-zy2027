"""群昵称归一化与名单（纯函数 / 值对象，脱网）。

Bug 背景（2026-10-26）：昵称带状态 `人事部A班-吴香珠（休息）` 时，
`short_name` 没剥掉 `（休息）` → 免填名单 `RUN_NON_FILLERS=吴香珠` 匹配不上 → **误 @ 她**。
口径：只剥**尾部括号**，不加状态词表（`名称-状态` 无括号的写法不处理）；
括号**没写配对**时兜底截断到第一个左括号之前（`吴香珠（休假）11.3-11.4）` → `吴香珠`）。
支持的括号：`（）` `()` `【】` `[]` `「」` `〖〗` `『』` `〔〕`。
"""

from __future__ import annotations

import pytest
from models import Member, Roster, short_name_of


@pytest.mark.parametrize(
    ("nickname", "expected"),
    [
        ("吴香珠", "吴香珠"),
        ("人事部A班-吴香珠（休息）", "吴香珠"),  # ← 2026-10-26 的 bug 本身
        ("何敏(请假)", "何敏"),
        ("张丹婷【外勤】", "张丹婷"),
        ("李四[备注]", "李四"),
        ("赵六「休假」", "赵六"),  # 日式引号
        ("孙七〖外勤〗", "孙七"),  # 空心方头括号
        ("周八『调休』", "周八"),  # 双引号
        ("吴九〔培训〕", "吴九"),  # 六角括号
        ("人事部A班-吴香珠【11.3-11.4休假】", "吴香珠"),  # 2026-11-04 真实昵称
        ("王五（休息）（请假）", "王五"),  # 多层括号
        ("人事部A班-吴香珠（11.3-11.4休假）", "吴香珠"),  # 2026-11-03 真实昵称
        ("人事部A班-吴香珠(11.3-11.4休假)", "吴香珠"),  # 英文括号同理
        ("人事部A班-吴香珠（休假）（11.3-11.4）", "吴香珠"),  # 括号里带日期 + 多层
        ("吴香珠（休假）11.3-11.4）", "吴香珠"),  # 括号手误不配对 → 兜底截断
        (" IT部B班-何敏 ", "何敏"),  # 首尾空格 + 班组前缀
        ("开发助理A班-黎如诗", "黎如诗"),  # 只有班组前缀
        ("", ""),
        ("   ", ""),
    ],
)
def test_short_name_of(nickname: str, expected: str) -> None:
    assert short_name_of(nickname) == expected


def test_whole_name_in_brackets_is_not_stripped_to_empty() -> None:
    """整名就是括号内容时不能剥成空（否则会出现"无名氏"成员）。"""
    assert short_name_of("（休息）") == "（休息）"


def test_status_without_brackets_is_known_limitation() -> None:
    """已知限制：`名称-状态`（无括号）会被当成班组前缀，取到最后一段。

    2026-10-26 定：只处理尾部括号、不加状态词表 —— 这种写法仍会误判，
    遇到时把昵称写成 `名称（状态）` 即可。
    """
    assert short_name_of("吴香珠-休息") == "休息"


def _member(nickname: str) -> Member:
    """按真实链路（`short_name_of`）造一个成员。"""
    return Member(nickname=nickname, short_name=short_name_of(nickname), open_id="ou_" + nickname)


def test_bracketed_nickname_still_respects_non_fillers() -> None:
    """带状态的人若在免填名单里，必须**仍然**被排除（否则就会误 @）。"""
    roster = Roster(
        members=[_member("人事部A班-吴香珠（休息）"), _member("陈东峻")],
        non_fillers=frozenset({"吴香珠"}),
    )
    assert [member.short_name for member in roster.fillers] == ["陈东峻"]


def test_bracketed_reporter_is_still_reachable() -> None:
    """通报接收人改了带状态的昵称，也要能 @ 到（否则通报会降级成不带 @）。"""
    roster = Roster(members=[_member("孙玥（请假）")], reporters=frozenset({"孙玥"}))
    assert [member.open_id for member in roster.reporter_members] == ["ou_孙玥（请假）"]


def test_find_normalizes_both_sides() -> None:
    roster = Roster(members=[_member("吴香珠（休息）")])
    assert roster.find("吴香珠") is not None
    assert roster.find("吴香珠（休息）") is not None


def test_missing_in_group_normalizes_source_side() -> None:
    """源表侧写「吴香珠（休息）」也算同一个人，不该报"群里没有"。"""
    roster = Roster(members=[_member("吴香珠")])
    assert roster.missing_in_group(["吴香珠（休息）", "张三"]) == ["张三"]


# ── 昵称顺序不统一（2026-11-10：公司改成「姓名-部门」，与旧「部门-姓名」混用）──
@pytest.mark.parametrize(
    ("nickname", "expected"),
    [
        ("徐鑫玲-开发助理B班", "徐鑫玲"),  # 新写法：姓名在前
        ("开发助理B班-徐鑫玲", "徐鑫玲"),  # 旧写法：部门在前
        ("徐鑫玲-开发助理B班（休假）", "徐鑫玲"),  # 新写法 + 尾部状态
        ("吕铭辉-开发A班", "吕铭辉"),
    ],
)
def test_short_name_of_with_known_pool(nickname: str, expected: str) -> None:
    """给了源表人名池，两种书写顺序都能取到真人名。"""
    known = {"徐鑫玲", "吕铭辉", "陈东峻"}
    assert short_name_of(nickname, known) == expected


def test_short_name_of_without_pool_keeps_old_behaviour() -> None:
    """没有锚时保持旧行为（末段），说明调用方**必须**传源表人名池。"""
    assert short_name_of("徐鑫玲-开发助理B班") == "开发助理B班"


def test_unknown_pool_falls_back_to_old_behaviour() -> None:
    """池里没人命中时不能瞎猜，仍走旧的末段逻辑。"""
    assert short_name_of("徐鑫玲-开发助理B班", {"张三"}) == "开发助理B班"


def test_roster_resolve_fixes_both_orders() -> None:
    """`Roster.resolve` 用源表人名池把成员短名校正成真人名。"""
    roster = Roster(
        members=[_member("徐鑫玲-开发助理B班"), _member("开发助理A班-许雪玲")],
    )
    fixed = roster.resolve(["徐鑫玲", "许雪玲"])
    assert [member.short_name for member in fixed.members] == ["徐鑫玲", "许雪玲"]


def test_roster_resolve_with_empty_pool_is_noop() -> None:
    roster = Roster(members=[_member("开发助理B班-徐鑫玲")])
    assert roster.resolve([]) is roster


def test_non_fillers_accepts_open_id() -> None:
    """免填名单写 open_id：同名的两个人也能只排除其中一个。"""
    first = Member(nickname="IT部B班-何敏", short_name="何敏", open_id="ou_first")
    second = Member(nickname="IT部B班-何敏", short_name="何敏", open_id="ou_second")
    roster = Roster(members=[first, second], non_fillers=frozenset({"ou_first"}))
    assert [member.open_id for member in roster.fillers] == ["ou_second"]


def test_reporters_accept_open_id() -> None:
    """通报接收人写 open_id 直接命中，不依赖昵称。"""
    roster = Roster(
        members=[_member("孙玥"), _member("陈东峻")],
        reporters=frozenset({"ou_孙玥"}),
    )
    assert [member.short_name for member in roster.reporter_members] == ["孙玥"]
