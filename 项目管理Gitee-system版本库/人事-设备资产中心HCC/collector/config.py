# -*- coding: utf-8 -*-
"""采集端公共配置：目录、采集窗口、日志、文件名清理。"""
import datetime
import os
import subprocess
import sys

APP_NAME = "HostCollector"
SHARE_DEFAULT = ""    # 故意留空：没配 share.txt 就不上传，避免测试数据误写生产目录
COLLECT_DAY_FROM, COLLECT_DAY_TO = 1, 5      # 每月采集窗口


def app_dir():
    base = os.environ.get("APPDATA") or os.path.expanduser("~")
    d = os.path.join(base, APP_NAME)
    os.makedirs(d, exist_ok=True)
    return d


def profile_path():
    return os.path.join(app_dir(), "profile.json")


def outbox_dir():
    d = os.path.join(app_dir(), "outbox")
    os.makedirs(d, exist_ok=True)
    return d


def log_path():
    return os.path.join(app_dir(), "collector.log")


def log(msg):
    line = "%s  %s" % (datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"), msg)
    try:
        with open(log_path(), "a", encoding="utf-8") as f:
            f.write(line + "\n")
    except OSError:
        pass
    return line


def exe_dir():
    """程序所在目录：打包后是 exe 目录，源码下是项目根。"""
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


SHARE_NAMES = ("share.txt", "share.txt.txt", "共享路径.txt")


def _share_file(base):
    """在 base 里找 share 配置。兼容记事本存成 share.txt.txt、中文名、从下载目录多次下载的副本。"""
    for name in SHARE_NAMES:
        p = os.path.join(base, name)
        if os.path.isfile(p):
            return p
    try:
        for fn in sorted(os.listdir(base)):
            low = fn.lower()
            if low.startswith("~$") or not low.endswith(".txt"):
                continue
            if low.startswith("share") or low.startswith("共享路径"):
                return os.path.join(base, fn)
    except OSError:
        pass
    return ""


def sidecar_share():
    """读 exe 旁边的 share.txt（一行 UNC）。没有就返回空。"""
    seen = set()
    for base in (exe_dir(), os.getcwd()):
        if base in seen:
            continue
        seen.add(base)
        p = _share_file(base)
        try:
            if p:
                with open(p, "r", encoding="utf-8-sig") as f:
                    v = f.readline().strip()
                if v and not v.startswith("#"):
                    return v
        except OSError:
            continue
    return ""


def read_text(path):
    """读文本文件：UTF-8(带/不带 BOM) 优先，退回 GBK（员工用记事本存的 txt 常是 ANSI）。"""
    try:
        with open(path, "rb") as f:
            raw = f.read()
    except OSError:
        return ""
    for enc in ("utf-8-sig", "gbk"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", "replace")


def _share_text():
    """找到的 share.txt 全文（含账号行）；找不到返回空。"""
    seen = set()
    for base in (exe_dir(), os.getcwd()):
        if base in seen:
            continue
        seen.add(base)
        p = _share_file(base)
        if p:
            return read_text(p)
    return ""


def _is_auth_line(ln):
    """share.txt 里的共享账号行（user=/pass=，也认中文冒号和「账号=/密码=」）。"""
    low = ln.strip().replace("：", "=").lower()
    return low.startswith(("user=", "pass=", "账号=", "密码="))


def share_auth():
    """共享账号：share.txt 写 user=/pass= 两行。没写返回 ("", "")，口令不进代码。"""
    user = pwd = ""
    for ln in _share_text().splitlines():
        s = ln.strip().replace("：", "=")
        if not s or s.startswith("#"):
            continue
        low = s.lower()
        key, _, val = s.partition("=")
        val = val.strip()
        if low.startswith("user=") or key == "账号":
            user = val
        elif low.startswith("pass=") or key == "密码":
            pwd = val
    return user, pwd


def read_share_lines():
    """share.txt 里所有非空行（含 `+` 镜像行，未过滤；账号行已排除）。"""
    lines = [ln.strip() for ln in _share_text().splitlines()]
    return [ln for ln in lines
            if ln and not ln.startswith("#") and not _is_auth_line(ln)]


def split_share_lines():
    """把 share.txt 拆成 (主地址, 镜像地址)；行首 `+` 的是镜像。"""
    main, mirror = [], []
    for ln in read_share_lines():
        if ln.startswith("+"):
            v = ln[1:].strip()
            if v:
                mirror.append(v)
        else:
            main.append(ln)
    return main, mirror


def mirror_candidates(profile=None):
    """镜像地址：主地址写成功后，再额外复制一份过去（测试期两边都能看到）。"""
    out = []
    env = (os.environ.get("HS_MIRROR") or "").strip()
    if env:
        out.append(env)
    out.extend(split_share_lines()[1])
    seen, uniq = set(), []
    for c in out:
        k = c.rstrip("\\").lower()
        if k not in seen:
            seen.add(k)
            uniq.append(c)
    return uniq


def share_candidates(profile=None):
    """候选共享地址（去重保序）：环境变量 > share.txt 主地址行 > 本地资料。

    重要：只要给了环境变量或 share.txt，就只认它们，**不再回落内置默认**，
    避免测试期把数据传到生产机。行首 `+` 的镜像行不参与 fallback。
    """
    out = []
    env = (os.environ.get("HS_SHARE") or "").strip()
    if env:
        out.append(env)
    out.extend(split_share_lines()[0])
    if profile:
        p = (profile.get("共享路径") or "").strip()
        if p:
            out.append(p)
    if not out:
        return []                       # 什么都没配：不上传，交给调用方提示
    seen, uniq = set(), []
    for c in out:
        k = c.rstrip("\\").lower()
        if k not in seen:
            seen.add(k)
            uniq.append(c)
    return uniq


def diagnostics():
    """配置自检：程序到底在哪个目录找 share.txt、找到了什么。贴日志用。"""
    lines = ["程序目录=%s" % exe_dir(), "当前目录=%s" % os.getcwd()]
    seen = set()
    for base in (exe_dir(), os.getcwd()):
        if base in seen:
            continue
        seen.add(base)
        p = _share_file(base)
        if p:
            lines.append("配置文件=%s" % p)
        else:
            try:
                txts = [f for f in sorted(os.listdir(base)) if f.lower().endswith(".txt")]
            except OSError:
                txts = []
            lines.append("配置文件=%s 下没有 share.txt；该目录的 txt：%s"
                         % (base, "、".join(txts[:6]) or "无"))
    main, mirror = split_share_lines()
    lines.append("主地址=%s" % ("、".join(main) or "（未配置）"))
    if mirror:
        lines.append("镜像地址=%s" % "、".join(mirror))
    return lines


def share_path(profile=None):
    """主用共享路径；未配置时返回空字符串。"""
    cands = share_candidates(profile)
    return cands[0] if cands else ""


def _net_use(share, user, pwd):
    try:
        r = subprocess.run(["net", "use", share, "/user:%s" % user, pwd],
                           capture_output=True, timeout=40, creationflags=0x08000000)
        return (r.stdout or b"").decode("gbk", "replace").strip()
    except (OSError, subprocess.SubprocessError) as e:
        return "建连异常：%s" % e


def ensure_share(share):
    """确保能访问共享；不行就用 share.txt 里的账号 net use 一次。返回 (ok, 说明)。

    口令只从 share.txt 的 user=/pass= 读，代码里不留；缺了就报给员工，不瞎试。
    """
    if os.path.isdir(share):
        return True, "已连通"
    user, pwd = share_auth()
    if not user:
        return False, ("无法访问 %s：share.txt 里没写共享账号（user=/pass= 两行），"
                       "照说明补上，或找 IT 确认权限" % share)
    msg = _net_use(share, user, pwd)
    if os.path.isdir(share):
        return True, "已建立共享连接"
    # 常见 1219：本机已用别的账号连过同一台机，删掉旧连接再试一次
    try:
        subprocess.run(["net", "use", share, "/delete", "/y"],
                       capture_output=True, timeout=20, creationflags=0x08000000)
    except (OSError, subprocess.SubprocessError):
        pass
    if _net_use(share, user, pwd) or os.path.isdir(share):
        return True, "已建立共享连接（清了旧连接）"
    return False, "建连失败：%s" % (msg or "无法访问 %s" % share)


def in_collect_window(now=None):
    now = now or datetime.datetime.now()
    return COLLECT_DAY_FROM <= now.day <= COLLECT_DAY_TO


def may_upload(profile=None):
    """现在能不能直接上传：采集期内 / 首次采集 / HS_FORCE 强制。返回 (ok, 原因)。"""
    if (os.environ.get("HS_FORCE") or "").strip().lower() in ("1", "true", "yes", "on"):
        return True, ""
    if in_collect_window():
        return True, ""
    if profile is not None and not profile.get("最后上传时间"):
        return True, ""          # 首次采集（新同事中途入职）不受窗口限制
    return False, "当前不在采集期（%d-%d 日）" % (COLLECT_DAY_FROM, COLLECT_DAY_TO)


def sanitize(text, fallback="未知"):
    s = "".join(c for c in (text or "").strip() if c not in '\\/:*?"<>|')
    return s or fallback


def record_filename(rec, profile):
    stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    dept = sanitize(profile.get("部门", ""))
    name = sanitize(profile.get("姓名", ""))
    fp = sanitize(rec.get("机器指纹", ""))[:8] or "nofp"
    return "%s-%s_%s_%s.json" % (dept, name, fp, stamp)
