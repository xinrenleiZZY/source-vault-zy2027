# -*- coding: utf-8 -*-
"""计划任务入口：每月 5 号 16:00 汇总出表，主目录 + 镜像目录各落一份。

注册（管理员 PowerShell）：
  schtasks /Create /TN "主机信息月度汇总" /TR "\"<pythonw.exe>\" \"<本文件>\" --quiet --auto" ^
           /SC DAILY /ST 16:00 /RL HIGHEST /F

--auto：5 号之前直接跳过；本月报表已在主目录就不再重复跑。
        （机器 5 号没开机，6 号开机会自动补一次。）
"""
import argparse
import datetime
import json
import os
import shutil
import sys
import tempfile
import traceback

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)

from server import build as B          # noqa: E402
from server import config as C         # noqa: E402
from server import feishu as FS        # noqa: E402
from server import settings as S       # noqa: E402


def log_path():
    return os.path.join(C.server_dir(), "monthly.log")


def log(msg):
    line = "%s  %s" % (datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"), msg)
    try:
        with open(log_path(), "a", encoding="utf-8") as f:
            f.write(line + "\n")
    except OSError:
        pass
    return line


def target_dirs(args, cfg):
    """报表目录：--out 优先；否则 settings 的输出目录 + 报表目录；都没有用内置两个。"""
    raw = []
    if args.out:
        raw = [args.out]
    else:
        if cfg.get("输出目录"):
            raw.append(cfg["输出目录"])
        raw.extend(cfg.get("报表目录") or [])
        if not raw:
            raw = list(C.REPORT_DIRS_DEFAULT)
    dirs = []
    for p in raw:
        d = os.path.dirname(p) if p.lower().endswith(".xlsx") else p
        if d and d not in dirs:
            dirs.append(d)
    return dirs


def deliver(files, dirs):
    """把生成好的表复制到每个目录；返回 (成功 [(目录, [文件])], 失败 [说明])。"""
    ok, bad = [], []
    for d in dirs:
        try:
            os.makedirs(d, exist_ok=True)
        except OSError as e:
            bad.append("%s：%s" % (d, e))
            continue
        got = []
        for src in files:
            dst = os.path.join(d, os.path.basename(src))
            try:
                shutil.copy2(src, dst)
                if os.path.getsize(dst) > 0:
                    got.append(dst)
                else:
                    bad.append("%s：文件为空" % dst)
            except OSError as e:
                bad.append("%s：%s" % (dst, e))
        if got:
            ok.append((d, got))
    return ok, bad


def due(cfg, month):
    """自动模式判据：5 号前不跑；本月报表已在主目录就不重复跑。"""
    now = datetime.date.today()
    if now.day < 5:
        return False, "今天 %d 号，未到 5 号" % now.day
    primary = target_dirs(argparse.Namespace(out=None), cfg)[0]
    exist = os.path.join(primary, "主机详情_%s.xlsx" % month)
    if os.path.exists(exist):
        return False, "本月报表已存在：%s" % exist
    return True, ""


def _find_root(want):
    """配置的本机目录不存在时，按盘符换个盘找同名目录（D:\主机采集 -> E:\主机采集）。"""
    if not want:
        return want, None
    if os.path.isdir(want) or want.startswith("\\\\"):
        return want, None
    if len(want) < 3 or want[1] != ":":
        return want, None
    name = os.path.basename(want.rstrip("\\/"))
    for drv in "DEFGHC":
        cand = "%s:\\%s" % (drv, name)
        if drv.upper() != want[0].upper() and os.path.isdir(cand):
            return cand, (want, cand)
    return want, None


def _remap(paths, swap):
    """把旧根路径整体换成实际根，台账/报表目录跟着走。"""
    if not swap:
        return paths
    old, new = swap
    return [p.replace(old, new) if p and p.lower().startswith(old.lower()) else p
            for p in paths]


def resolve(args, cfg):
    """命令行 > settings.json。共享路径必填。"""
    share = args.share or cfg.get("共享路径") or ""
    if not share:
        raise SystemExit("未配置共享路径：请编辑 %s 里的「共享路径」" % S.settings_path())
    share, swap = _find_root(share)
    ledger = args.ledger or cfg.get("台账路径") or None
    if ledger and not os.path.exists(ledger):
        cand = os.path.join(share, os.path.basename(ledger))
        if os.path.exists(cand):
            ledger = cand
    elif ledger:
        ledger = _remap([ledger], swap)[0]
    return {
        "share": share,
        "month": args.month or C.month_name(),
        "dirs": _remap(target_dirs(args, cfg), swap),
        "ledger_path": ledger,
        "excluded_path": cfg.get("排除名单") or None,
        "include_probation": bool(cfg.get("试用期计入未采集")),
        "local_dir": _remap([cfg.get("本地共享目录") or ""], swap)[0] or None,
        "swap": swap,
    }


def main(argv=None):
    ap = argparse.ArgumentParser(description="主机信息月度汇总（计划任务入口）")
    ap.add_argument("--month")
    ap.add_argument("--share")
    ap.add_argument("--out")
    ap.add_argument("--ledger")
    ap.add_argument("--auto", action="store_true",
                    help="计划任务模式：到点才跑，跑过不重复")
    ap.add_argument("--quiet", action="store_true")
    ap.add_argument("--no-push", action="store_true",
                    help="只出表，不发飞书")
    args = ap.parse_args(argv)

    S.ensure()
    cfg = S.load()
    if args.auto:
        ok, why = due(cfg, args.month or C.month_name())
        if not ok:
            log("跳过：%s" % why)
            if not args.quiet:
                print("跳过：%s" % why)
            return 0

    opts = resolve(args, cfg)
    if opts.get("swap"):
        log("目录自动重定位：%s -> %s" % opts["swap"])
    log("开始汇总 month=%s share=%s dirs=%s"
        % (opts["month"], opts["share"], " | ".join(opts["dirs"])))
    stage = tempfile.mkdtemp(prefix="hsreport_")
    try:
        res = B.build(opts["share"], opts["month"],
                      os.path.join(stage, "主机详情_%s.xlsx" % opts["month"]),
                      opts["ledger_path"], opts["excluded_path"],
                      include_probation=opts["include_probation"],
                      local_dir=opts["local_dir"])
        files = [res["report"]] + [v for v in (res.get("side") or {}).values() if v]
        ok, bad = deliver(files, opts["dirs"])
        if not ok:
            raise RuntimeError("没有任何目录写入成功：%s" % "；".join(bad[:3]))
    except Exception as e:                       # noqa: BLE001
        log("失败：%s\n%s" % (e, traceback.format_exc()))
        raise
    finally:
        shutil.rmtree(stage, ignore_errors=True)

    for d, got in ok:
        log("落盘 %s -> %s" % (d, "、".join(os.path.basename(x) for x in got)))
    for b in bad:
        log("落盘失败 %s" % b)

    summary = {
        "month": res["month"],
        "台数": res["people_count"],
        "部门数": res["dept_count"],
        "原始记录": res["raw_count"],
        "去重": res["dup_count"],
        "未采集": res["missing_count"],
        "台账外": res["extra_count"],
        "台账人数": res["ledger_count"],
        "异常": res["abnormal_count"],
        "坏文件": res["bad_count"],
        "落盘目录": [d for d, _ in ok],
        "落盘失败": bad,
    }
    log("完成 %s" % json.dumps(summary, ensure_ascii=False))
    if not args.no_push:
        try:
            log(FS.notify(cfg, summary, [d for d, _ in ok], opts["month"]))
        except Exception as e:                  # noqa: BLE001
            log("推送异常：%s" % e)
    if not args.quiet:
        print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
