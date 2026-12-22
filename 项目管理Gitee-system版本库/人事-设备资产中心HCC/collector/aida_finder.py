# -*- coding: utf-8 -*-
"""定位 aida64.exe：支持员工机把图吧装在任意位置。

查找顺序（命中即返回）：
  1. 环境变量 AIDA64_DIR
  2. exe 同目录 / 当前目录的 aida.txt —— 一行一个路径（可写工具箱根，也可写 AIDA64 目录）
  3. exe 同目录下的 AIDA64\\                    （老的自包含分发包）
  4. profile.json 里记住的「图吧路径」           （上次找到过就直接用）
  5. 常见安装目录浅搜（D:\\常用软件、C:\\图吧工具箱 ……）
  6. exe 内嵌引擎（_MEIPASS\\AIDA64）             —— 谁都没装图吧时的兜底
  7. 全盘轻扫（限时，最后手段）

命中后会写回 profile.json 的「图吧路径」，下次第 4 步直接秒开。
"""
import json
import os
import sys
import time

from . import config

CONF_NAMES = ("aida.txt", "aida64.txt")
SHALLOW_DEPTH = 4          # 常见目录浅搜深度
SCAN_DEPTH = 3             # 全盘浅扫深度
NAME_DEPTH = 5             # 按名字找（图吧/AIDA64）的深度
COMMON_BUDGET = 20.0       # 常见目录浅搜总预算（秒）
SCAN_BUDGET = 15.0         # 全盘扫描总预算（秒）
DRIVES = "CDEFGH"          # 覆盖到 H 盘；真不存在的盘会直接跳过
LAST_SOURCE = ""           # 上次命中哪一级（写日志用）

# 常见安装目录名：给每个盘都铺一遍（图吧可能装在任意盘）
_SUB_DIRS = ("图吧工具箱", "常用软件", "软件", "工具", "Tools", "tools",
             "software", "软件安装", "绿色软件", "我的软件", "常用工具", "装机软件")
_FIXED = (r"C:\Program Files", r"C:\Program Files (x86)", r"D:\Program Files",
          r"D:\Program Files (x86)", r"D:\一般软件安装", r"E:\一般软件安装",
          r"E:\Program Files", r"E:\Program Files (x86)")
_NAME_HINTS = ("图吧", "aida64")      # 目录名带这些字就深入看
SKIP_DIRS = {"windows", "$recycle.bin", "programdata", "system volume information",
             "node_modules", "appdata", ".git", "__pycache__", "windows.old",
             "$windows.~ws", "$windows.~bt"}


def common_roots():
    """C/D/E/F/G/H 盘 × 常见目录名 + 系统目录 + 桌面/下载。"""
    out = ["%s:\\%s" % (L, sub) for L in DRIVES for sub in _SUB_DIRS]
    out.extend(_FIXED)
    home = os.path.expanduser("~")
    out.extend(os.path.join(home, s) for s in ("Desktop", "Downloads", "桌面", "下载"))
    return out


COMMON_ROOTS = common_roots()


# ------------------------------------------------------------------ 基础
def _has_exe(d):
    return bool(d) and os.path.isfile(os.path.join(d, "aida64.exe"))


def _clean(p):
    return (p or "").strip().strip('"').strip("'").strip()


def as_dir(p):
    """把一行配置解释成 AIDA64 目录；认不出返回 None。

    可接受的写法：AIDA64 目录、aida64.exe 全路径、上一级目录（含 AIDA64 子目录）。
    """
    p = _clean(p)
    if not p or p.startswith("#"):
        return None
    expanded = os.path.expandvars(os.path.expanduser(p))
    try:
        expanded = os.path.abspath(expanded)
    except (OSError, ValueError):
        return None
    if os.path.isfile(expanded):
        return os.path.dirname(expanded) if expanded.lower().endswith("aida64.exe") else None
    if _has_exe(expanded):
        return expanded
    for sub in ("AIDA64", "aida64"):
        if _has_exe(os.path.join(expanded, sub)):
            return os.path.join(expanded, sub)
    return None


def walk_for(root, max_depth, deadline=None):
    """在 root 下浅层找 aida64.exe，返回所在目录。"""
    root = _clean(root)
    if not root or not os.path.isdir(root):
        return None
    base = root.rstrip("\\").count("\\")
    try:
        for dirpath, dirnames, filenames in os.walk(root):
            if deadline and time.time() > deadline:
                return None
            if any(f.lower() == "aida64.exe" for f in filenames):
                return dirpath
            if dirpath.count("\\") - base >= max_depth:
                dirnames[:] = []
    except OSError:
        return None
    return None


def scan_by_name(root, max_depth, deadline=None):
    """只在名字像「图吧 / AIDA64」的目录里找，比盲目深搜快得多。"""
    root = _clean(root)
    if not root or not os.path.isdir(root):
        return None
    base = root.rstrip("\\").count("\\")
    try:
        for dirpath, dirnames, _ in os.walk(root):
            if deadline and time.time() > deadline:
                return None
            dirnames[:] = [d for d in dirnames
                           if d.lower() not in SKIP_DIRS and d.lower() != "$recycle.bin"]
            depth = dirpath.count("\\") - base
            if any(h in os.path.basename(dirpath).lower() for h in _NAME_HINTS):
                hit = walk_for(dirpath, 4)
                if hit:
                    return hit
            if depth >= max_depth:
                dirnames[:] = []
    except OSError:
        return None
    return None


# ------------------------------------------------------------------ 配置与记忆
def _meipass():
    """内嵌解包目录；不在打包环境时返回空字符串。

    注意：不能用 os.path.abspath("")—— 它返回当前工作目录，
    会把 cwd 误判成解包目录而从候选里被过滤掉。
    """
    raw = getattr(sys, "_MEIPASS", "") or ""
    if not raw:
        return ""
    return os.path.normcase(os.path.abspath(raw))


def _is_temp(path):
    """临时目录/内嵌解包目录：不能当“机器上的引擎”记下来。"""
    if not path:
        return True
    t = os.path.normcase(os.path.abspath(path))
    mp = _meipass()
    if mp and t.startswith(mp):
        return True
    for env in ("TEMP", "TMP"):
        base = os.environ.get(env)
        if base and t.startswith(os.path.normcase(os.path.abspath(base))):
            return True
    return False


def app_dirs():
    """按优先级给出「exe 可能在的目录」：exe 目录、源码根、cwd。

    必须排掉内嵌解包目录（_MEIPASS）：打包后 __file__ 就在那里面，
    不排掉它就会把内嵌引擎误当成“机器上装的”，永远抢不到常见目录。
    """
    out = []
    if getattr(sys, "frozen", False):
        out.append(os.path.dirname(os.path.abspath(sys.executable)))
    out.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    out.append(os.getcwd())
    mp = _meipass()
    seen, uniq = set(), []
    for d in out:
        if not d:
            continue
        k = os.path.normcase(os.path.abspath(d))
        if mp and (k == mp or k.startswith(mp + os.sep)):
            continue                       # 内嵌解包目录，交给第 6 步
        if k not in seen:
            seen.add(k)
            uniq.append(d)
    return uniq


def conf_lines(dirs=None):
    """读取 aida.txt 的有效行（跳过空行与 # 注释）。"""
    out = []
    for d in (dirs or app_dirs()):
        for nm in CONF_NAMES:
            p = os.path.join(d, nm)
            if not os.path.isfile(p):
                continue
            text = config.read_text(p)
            if text:
                out.extend(x for x in (ln.strip() for ln in text.splitlines())
                           if x and not x.startswith("#"))
            break
    return out


def profile_path():
    base = os.environ.get("APPDATA") or os.path.expanduser("~")
    return os.path.join(base, "HostCollector", "profile.json")


def load_profile():
    try:
        with open(profile_path(), "r", encoding="utf-8") as f:
            return json.load(f) or {}
    except (OSError, ValueError):
        return {}


def remember(found):
    """把命中的目录写进 profile.json 的「图吧路径」（临时目录不记）。"""
    if not found or _is_temp(found):
        return
    p = profile_path()
    if not os.path.isfile(p):
        return
    try:
        with open(p, "r", encoding="utf-8") as f:
            data = json.load(f) or {}
        if data.get("图吧路径") == found:
            return
        data["图吧路径"] = found
        tmp = p + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        os.replace(tmp, p)
    except (OSError, ValueError):
        pass


# ------------------------------------------------------------------ 主入口
def find(_remember=True):
    """返回 aida64.exe 所在目录；找不到返回 None。"""
    global LAST_SOURCE
    dirs = app_dirs()

    # 1) 环境变量
    hit = as_dir(os.environ.get("AIDA64_DIR"))
    if hit:
        return _done(hit, _remember, "环境变量")

    # 2) aida.txt（可写工具箱根目录，浅搜一下）
    for line in conf_lines(dirs):
        hit = as_dir(line) or walk_for(line, SHALLOW_DEPTH)
        if hit:
            return _done(hit, _remember, "aida.txt")

    # 3) exe 同目录（含 AIDA64 子目录、老分发包）
    for d in dirs:
        hit = as_dir(d)
        if hit:
            return _done(hit, _remember, "exe 同目录")

    # 4) profile 记住的路径
    hit = as_dir(load_profile().get("图吧路径"))
    if hit:
        return _done(hit, _remember, "上次记忆")

    # 5) 常见安装目录浅搜（C/D/E/F/G/H 盘都盖）
    deadline = time.time() + COMMON_BUDGET
    for root in COMMON_ROOTS:
        if not os.path.isdir(root):
            continue
        hit = walk_for(root, SHALLOW_DEPTH, deadline)
        if hit:
            return _done(hit, _remember, "常见目录")
        if time.time() > deadline:
            break

    # 6) exe 内嵌引擎
    mp = getattr(sys, "_MEIPASS", "")
    if mp:
        hit = as_dir(os.path.join(mp, "AIDA64"))
        if hit:
            LAST_SOURCE = "内嵌引擎"
            return hit                      # 内嵌不写记忆，免得盖掉机器上的路径

    # 7) 全盘：先按名字（图吧/AIDA64）找，再退深度浅扫
    deadline = time.time() + SCAN_BUDGET
    for letter in DRIVES:
        drive = letter + ":\\"
        if not os.path.isdir(drive):
            continue
        hit = scan_by_name(drive, NAME_DEPTH, deadline)
        if not hit:
            hit = walk_for(drive, SCAN_DEPTH, deadline)
        if hit:
            return _done(hit, _remember, "全盘扫描")
        if time.time() > deadline:
            break
    LAST_SOURCE = "未找到"
    return None


def source():
    """上一次找引擎命中的哪一级（写进日志，漏采时能一眼看出卡在哪）。"""
    return LAST_SOURCE


def _done(path, do_remember, label=""):
    global LAST_SOURCE
    LAST_SOURCE = label
    if do_remember:
        remember(path)
    return path


def describe():
    """给自检/日志用：当前生效的配置有哪些。"""
    return "\n".join([
        "AIDA64_DIR=%s" % (os.environ.get("AIDA64_DIR") or "（未设）"),
        "aida.txt 行=%d" % len(conf_lines()),
        "记忆路径=%s" % (load_profile().get("图吧路径") or "（无）"),
    ])
