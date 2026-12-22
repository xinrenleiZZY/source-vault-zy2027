# -*- coding: utf-8 -*-
"""所有群消息文案，集中一处便于核对口径。"""
from __future__ import annotations

from datetime import date

from .notify import OutboundMessage
from .timeutil import fmt_date, fmt_md


def first_remind(names: list[str]) -> OutboundMessage:
    listing = "\n".join(f"- {n}" for n in names)
    text = ("【AI 实操跟踪表】17:30 提醒\n"
            "请今天完成填报（产品、任务、耗时、成果链接都要写）：\n"
            f"{listing}\n"
            "填写前先看《新人填写规则》，表链接见群置顶。")
    return OutboundMessage(text=text, mentions=list(names), kind="fill_remind_1")


def second_remind(names: list[str]) -> OutboundMessage:
    listing = "\n".join(f"- {n}" for n in names)
    text = ("【二次提醒】以下同学今天还没填 AI 实操跟踪表：\n"
            f"{listing}\n"
            "17:50 了，请尽快补上；18:00 仍未填会汇总给主管。")
    return OutboundMessage(text=text, mentions=list(names), kind="fill_remind_2")


def assign_check(mentor: str, names: list[str], day: date) -> OutboundMessage:
    listing = "、".join(names)
    text = (f"【任务分配核对】{fmt_md(day)}\n"
            f"今天还没读到这些新人的任务标注：{listing}\n"
            "如需要填报，请先补上任务数；如今天无需填报，可忽略本条。")
    return OutboundMessage(text=text, mentions=[mentor], kind="assign_check")


def fill_escalate(report, supervisor: str) -> OutboundMessage:
    required = [s for s in report.statuses.values() if s.required]
    lines = [f"【未填汇总】{fmt_date(report.date)} 18:00",
             f"应填 {len(required)} 人 / 已填 {len(report.filled)} 人 / 未填 {len(report.missing)} 人",
             "未填：" + ("、".join(report.missing) or "无"),
             "已填：" + ("、".join(report.filled) or "无")]
    issues = [x for x in report.issues if "带教未标注任务数" not in x]
    if issues:
        lines.append("基础信息校验：")
        lines.extend(f"- {x}" for x in issues)
    lines.append("请跟进提醒。")
    mentions = [supervisor] if supervisor else []
    return OutboundMessage(text="\n".join(lines), mentions=mentions, kind="fill_escalate")


def mentor_ask(mentor: str, asks: list[dict], day: date) -> OutboundMessage:
    items = "\n".join(f"- {a['newcomer']}（{a['rows']} 行）" for a in asks)
    text = (f"【待复核】{fmt_md(day)} 的实操跟踪表：\n"
            f"{items}\n"
            "请查看表中信息，确认无误请回复 1 或「1 新人姓名」进行确认；有问题请直接在群里指出。")
    return OutboundMessage(text=text, mentions=[mentor], kind="mentor_ask",
                           meta={"asks": [a["id"] for a in asks]})


def mentor_remind(mentor: str, asks: list[dict], day: date, slot: str) -> OutboundMessage:
    items = "\n".join(f"- {a['newcomer']}（{a['rows']} 行）" for a in asks)
    which = "第一次" if slot == "09:00" else "第二次"
    text = (f"【复核提醒·{which}】{fmt_md(day)} 的跟踪表还没收到你的确认：\n"
            f"{items}\n"
            "请回复 1 确认；有问题的请直接说明。")
    return OutboundMessage(text=text, mentions=[mentor],
                           kind=f"mentor_remind_{slot.replace(':', '')}")


def mentor_escalate(grouped: dict, day: date, now, supervisor: str) -> OutboundMessage:
    lines = [f"【带教复核超时】{fmt_date(day)} 的跟踪表，两次提醒后仍未确认："]
    for mentor, asks in grouped.items():
        lines.append(f"- {mentor}：" + "、".join(a["newcomer"] for a in asks))
    lines.append("请跟进提醒。")
    mentions = [supervisor] if supervisor else []
    return OutboundMessage(text="\n".join(lines), mentions=mentions, kind="mentor_escalate",
                           meta={"at": now.isoformat(timespec="seconds")})


def ack(sender: str, day_iso: str, names: list[str], notes: list[str],
        older: int = 0, late: bool = False) -> OutboundMessage:
    day = date.fromisoformat(day_iso)
    text = f"已记录：{sender} 确认 {fmt_md(day)} {'、'.join(names)} 的跟踪表无问题。"
    if late:
        text += "（超时通报已发出，本次确认仍已登记）"
    for n in notes:
        text += f"\n- {n}"
    if older:
        text += f"\n另有 {older} 条更早的待确认单未处理，请回复「1 新人姓名」逐条确认。"
    return OutboundMessage(text=text, mentions=[sender], kind="ack")


def need_code(sender: str, day_iso: str, notes: list[str]) -> OutboundMessage:
    day = date.fromisoformat(day_iso)
    lines = [f"{sender} 的回复没有对上 {fmt_md(day)} 的待确认名单："]
    lines.extend(f"- {n}" for n in notes)
    lines.append("请回复「1」或「1 新人姓名」重新确认。")
    return OutboundMessage(text="\n".join(lines), mentions=[sender], kind="need_code")
