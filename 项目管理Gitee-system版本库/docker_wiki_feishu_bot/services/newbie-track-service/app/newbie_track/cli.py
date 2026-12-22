# -*- coding: utf-8 -*-
"""命令行入口：跑某个时间点、处理回复、看校验结果。"""
from __future__ import annotations

import argparse
import json
import sys

from .config import Config, Person
from .engine import Engine
from .factory import build_notifier, build_sources
from .replies import ReplyWatcher
from .state import StateStore
from .timeutil import now_local, parse_date
from .validation import validate


def _load_roster(cfg, table) -> None:
    """飞书源的名单不在配置文件里，从表格读回内存。"""
    if not cfg.newcomers and hasattr(table, "roster"):
        cfg.newcomers = [Person(name=n, mentor=m) for n, m in table.roster()]


def build_engine(args, dry_run: bool) -> Engine:
    cfg = Config.load(args.config)
    table, plans = build_sources(cfg, args.secret_file)
    _load_roster(cfg, table)
    store = StateStore(cfg.path(cfg.state_path), persist=not dry_run)
    notifier = build_notifier(cfg, dry_run=dry_run, out=args.out,
                              secret_file=args.secret_file)
    engine = Engine(cfg, store, table, plans, notifier)
    if not dry_run and getattr(notifier, "chat_id", ""):
        engine.reply_reader = ReplyWatcher(engine, notifier, cfg.open_ids)
    return engine


def cmd_run(args) -> int:
    engine = build_engine(args, args.dry_run)
    msgs = engine.run_slot(args.slot, args.at)
    if not msgs:
        print(f"{args.slot}：无需发送（已发过 / 非工作日 / 无人需提醒）")
    return 0


def cmd_reply(args) -> int:
    engine = build_engine(args, args.dry_run)
    msgs = engine.handle_reply(args.sender, args.text, msg_id=args.msg_id, at=args.at)
    if not msgs:
        print("未匹配到待确认单（或消息已处理），未改动。")
    return 0


def cmd_watch(args) -> int:
    """常驻监听：每 interval 秒拉一次群消息，消费带教回执。"""
    import time
    engine = build_engine(args, dry_run=False)
    if not getattr(engine, "reply_reader", None):
        print("未配置飞书群，无法监听")
        return 1
    print(f"监听中，间隔 {args.interval}s；Ctrl+C 退出", flush=True)
    while True:
        n = engine.reply_reader.poll()
        if n:
            print(f"[{now_local():%H:%M:%S}] 处理回执 {n} 条", flush=True)
        if args.once:
            return 0
        time.sleep(max(5, args.interval))


def cmd_validate(args) -> int:
    cfg = Config.load(args.config)
    table, plans = build_sources(cfg, args.secret_file)
    _load_roster(cfg, table)
    day = parse_date(args.date or now_local().date())
    report = validate(table.rows_on(day), cfg, plans.on(day), day)
    print(f"{report.date}  {report.summary_line()}")
    for st in report.statuses.values():
        flag = "OK" if st.ok else "!"
        print(f"  [{flag}] {st.name}  行数={st.rows} 应={st.expected}  {('；'.join(st.notes))}")
    for issue in report.issues:
        print(f"  - {issue}")
    return 0


def cmd_check(args) -> int:
    cfg = Config.load(args.config)
    table, _ = build_sources(cfg, args.secret_file)
    _load_roster(cfg, table)
    print("名单:", getattr(table, "roster", lambda: [])())
    day = parse_date(args.date or now_local().date())
    print("任务标注:", table.plans_on(day))
    print("填报行数:", len(table.rows_on(day)))
    return 0


def cmd_pending(args) -> int:
    cfg = Config.load(args.config)
    store = StateStore(cfg.path(cfg.state_path), persist=False)
    pending = [a for a in store.asks.values() if not a.get("confirmed_at")]
    print(json.dumps(pending, ensure_ascii=False, indent=1))
    return 0


def main(argv=None) -> int:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--config", default=argparse.SUPPRESS)
    common.add_argument("--out", default=argparse.SUPPRESS, help="消息写 JSONL（给调度器发群）")
    common.add_argument("--secret-file", default=argparse.SUPPRESS, help="飞书 App Secret 文件（不回显）")

    parser = argparse.ArgumentParser(prog="newbie_track", parents=[common])
    parser.set_defaults(config="config.json", out="", secret_file="")
    sub = parser.add_subparsers(dest="cmd", required=True)

    slots = ["17:30", "17:50", "18:00", "09:00", "09:30", "10:00"]
    p_run = sub.add_parser("run", help="跑某个时间点", parents=[common])
    p_run.add_argument("--slot", required=True, choices=slots)
    p_run.add_argument("--at", default="")
    p_run.add_argument("--dry-run", action="store_true")
    p_run.set_defaults(func=cmd_run)

    p_reply = sub.add_parser("reply", help="模拟/接入带教回 1", parents=[common])
    p_reply.add_argument("--from", dest="sender", required=True)
    p_reply.add_argument("--text", required=True)
    p_reply.add_argument("--msg-id", default="")
    p_reply.add_argument("--at", default="")
    p_reply.add_argument("--dry-run", action="store_true")
    p_reply.set_defaults(func=cmd_reply)

    p_val = sub.add_parser("validate", help="看某天校验结果", parents=[common])
    p_val.add_argument("--date", default="")
    p_val.set_defaults(func=cmd_validate)

    p_chk = sub.add_parser("check", help="检查表格连通与数据量", parents=[common])
    p_chk.add_argument("--date", default="")
    p_chk.set_defaults(func=cmd_check)

    p_pend = sub.add_parser("pending", help="看未确认的带教单", parents=[common])
    p_pend.set_defaults(func=cmd_pending)

    p_watch = sub.add_parser("watch", help="常驻监听群消息，消费带教回执", parents=[common])
    p_watch.add_argument("--interval", type=int, default=30)
    p_watch.add_argument("--once", action="store_true", help="只跑一轮")
    p_watch.set_defaults(func=cmd_watch)

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
