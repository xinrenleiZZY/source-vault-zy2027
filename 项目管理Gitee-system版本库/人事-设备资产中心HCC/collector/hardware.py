# -*- coding: utf-8 -*-
"""AIDA64 采集核心：探测图吧自带的 AIDA64 -> 静默出 /HW 文本报告 -> 解析成字段。

已实测（2026-10-29，本机 C:\\图吧工具箱\\图吧工具箱202507）：
  aida64.exe /R out.txt /TEXT /HW  /SILENT -> 30s，518KB，系统概述 + SPD + 显示器 + 磁盘全量
  aida64.exe /R out.txt /TEXT /SUM /SILENT -> 7s，7KB，仅摘要（内存只有总量，不够）
坑：不带 /SUM /HW /ALL /AUDIT 任一 profile 时，AIDA64 会弹隐藏的「报告 - AIDA64」窗口卡死。
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time

if __package__ in (None, ""):                      # 允许 python hardware.py 直接跑
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    from collector.normalize import (norm_board, norm_cpu, norm_disk, norm_gpu, norm_memory,
                                     norm_monitor, norm_monitor_block, norm_os)
else:
    from .normalize import (norm_board, norm_cpu, norm_disk, norm_gpu, norm_memory,
                            norm_monitor, norm_monitor_block, norm_os)

SEC_RE = re.compile(r"^-{2,}\[\s*(.+?)\s*\]-+$")
PAIR_RE = re.compile(r"^\s{4,}(\S(?:.*?\S)?)\s{2,}(\S.*?)\s*$")

# ---------------------------------------------------------------- 定位 AIDA64
# 具体查找策略在 aida_finder：aida.txt > 记忆 > buggy常见目录 > 内嵌 > 全盘轻扫
if __package__ in (None, ""):
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    from collector.aida_finder import describe as describe_aida
    from collector.aida_finder import find as find_aida64
    from collector.aida_finder import source as engine_source
else:
    from .aida_finder import describe as describe_aida
    from .aida_finder import find as find_aida64
    from .aida_finder import source as engine_source


# ---------------------------------------------------------------- 出报告
def run_report(aida_dir, profile="/HW", timeout=240, keep_dir=None):
    """静默生成并返回 (文本, 元信息)。profile 必须是 /SUM /HW /ALL /AUDIT 之一。"""
    if profile not in ("/SUM", "/HW", "/ALL", "/AUDIT"):
        raise ValueError("必须指定 report profile（/SUM /HW /ALL /AUDIT），否则 AIDA64 会弹窗卡死")
    work = keep_dir or tempfile.mkdtemp(prefix="aida_run_")
    os.makedirs(work, exist_ok=True)
    try:
        src = os.path.join(aida_dir, "aida64.exe")
        dst_exe = os.path.join(work, "aida64.exe")
        if os.path.abspath(src) != os.path.abspath(dst_exe):
            for name in os.listdir(aida_dir):
                s, d = os.path.join(aida_dir, name), os.path.join(work, name)
                if os.path.isdir(s):
                    shutil.copytree(s, d, dirs_exist_ok=True)
                else:
                    shutil.copy2(s, d)
        out = os.path.join(work, "report.txt")
        if os.path.exists(out):
            os.remove(out)
        t0 = time.time()
        p = subprocess.run([dst_exe, "/R", out, "/TEXT", profile, "/SILENT"],
                           cwd=work, timeout=timeout, creationflags=0x08000000)
        cost = time.time() - t0
        if not os.path.exists(out):
            raise RuntimeError("AIDA64 未生成报告（exit=%s, %.1fs）" % (p.returncode, cost))
        raw = open(out, "rb").read()
        text = decode_report(raw)
        return text, {"profile": profile, "seconds": round(cost, 1), "bytes": len(raw)}
    finally:
        if not keep_dir:
            shutil.rmtree(work, ignore_errors=True)


def decode_report(raw):
    """AIDA64 报告的编码不固定：新版(cn) 出 UTF-16LE，老版/不同语言出 GBK 或 UTF-8。

    只看 BOM 不够（有些版本没 BOM 直接写 UTF-16LE），所以再看 NUL 字节占比。
    实测：AIDA64 v8.20.8100/cn 就是无 BOM 的 UTF-16LE，按 GBK 解全是 \\x00。
    """
    if raw.startswith(b"\xff\xfe") or raw.startswith(b"\xfe\xff"):
        return raw.decode("utf-16", errors="replace")
    if raw.startswith(b"\xef\xbb\xbf"):
        return raw.decode("utf-8-sig", errors="replace")
    sample = raw[:4000]
    if sample and sample.count(b"\x00") > len(sample) * 0.2:
        for enc in ("utf-16-le", "utf-16-be"):
            try:
                t = raw.decode(enc)
            except UnicodeDecodeError:
                continue
            if t.count("\ufffd") < 20:
                return t
        return raw.decode("utf-16-le", errors="replace")
    for enc in ("utf-8", "gbk"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("gbk", errors="replace")


# ---------------------------------------------------------------- 解析
def split_sections(text):
    out, cur, buf = {}, None, []
    for line in text.splitlines():
        m = SEC_RE.match(line.strip())
        if m:
            if cur:
                out[cur] = buf
            cur, buf = m.group(1), []
        elif cur:
            buf.append(line)
    if cur:
        out[cur] = buf
    return out


def parse_groups(lines):
    """把一节拆成 {组名: [(键, 值), ...]}；无组的归到 ''。"""
    groups, cur = {}, ""
    for line in lines:
        s = line.strip()
        if not s or set(s) <= {"-"}:
            continue
        if s.endswith(":") and not PAIR_RE.match(line):
            cur = s[:-1].strip()
            groups.setdefault(cur, [])
            continue
        m = PAIR_RE.match(line)
        if m:
            groups.setdefault(cur, []).append((m.group(1).strip(), m.group(2).strip()))
    return groups


def parse_blocks(lines, head_re):
    """解析 '  [ 名称 ]' 形式的块，返回 [{'_name':..., '键': 值}]。"""
    blocks, cur = [], None
    for line in lines:
        s = line.strip()
        if re.match(head_re, s):
            cur = {"_name": s.strip("[] ").strip()}
            blocks.append(cur)
            continue
        if cur is None:
            continue
        m = PAIR_RE.match(line)
        if m:
            cur[m.group(1).strip()] = m.group(2).strip()
    return blocks


def is_laptop(sec, comp=None):
    if re.search(r"(?i)notebook|portable|laptop", (comp or {}).get("计算机类型", "")):
        return True
    body = "\n".join(sec.get("便携式计算机", []))
    return bool(re.search(r"电池\s*#?\d|已安装电池|设计容量", body)) and not re.search(r"未安装电池|无电池", body)


# ---------------------------------------------------------------- 组装
def build_record(text, meta=None):
    sec = split_sections(text)
    summary = parse_groups(sec.get("系统概述", []))
    comp = dict(summary.get("计算机", []))
    board = dict(summary.get("主板", []))
    disp = dict(summary.get("显示设备", []))
    storage = summary.get("存储设备", [])

    spd_blocks = parse_blocks(sec.get("SPD", []), r"^\[\s*DIMM\d*:.*\]$")
    mon_blocks = parse_blocks(sec.get("显示器", []), r"^\[\s*.+\s*\]$")
    cpu_pairs = dict(parse_groups(sec.get("中央处理器(CPU)", [])).get("中央处理器(CPU)", []))
    mhz = re.search(r"([\d.]+)\s*MHz", cpu_pairs.get("原始频率", "") or "")
    gpus = [v for k, v in summary.get("显示设备", []) if k == "显示适配器"]
    disks = [v for k, v in storage if k == "硬盘驱动器"]
    smart = dict(storage).get("硬盘 SMART 状态", "")

    rec = {
        "schema": 1,
        "采集时间": time.strftime("%Y-%m-%d %H:%M:%S"),
        "计算机名": comp.get("计算机名称", ""),
        "当前用户": comp.get("用户名称", ""),
        "操作系统": norm_os(comp.get("操作系统", "")),
        "处理器": norm_cpu(board.get("处理器名称", ""), float(mhz.group(1)) if mhz else None),
        "主板": norm_board(board.get("主板名称", ""), board.get("主板芯片组", "")),
        "内存": norm_memory(board.get("系统内存", ""), spd_blocks),
        "核显": "", "独显": "",
        "显示器": norm_monitor_block(mon_blocks[0]) if mon_blocks else norm_monitor(disp.get("显示器", "")),
        "磁盘1": "", "磁盘2": "", "磁盘3": "",
        "设备类型": "笔记本" if is_laptop(sec, comp) else "台式",
        "采集源": "AIDA64 %s" % ((meta or {}).get("profile", "")),
        "耗时秒": (meta or {}).get("seconds", 0),
    }
    for g in gpus:
        if re.search(r"Microsoft|Basic|Oray|向日葵|Virtual|虚拟", g):
            continue
        if re.search(r"Intel\(R\)|UHD|Iris|Vega|Radeon\(TM\) Graphics|Graphics \d", g) and not rec["核显"]:
            rec["核显"] = norm_gpu(g)
        elif not rec["独显"]:
            rec["独显"] = norm_gpu(g)
    for i, d in enumerate(disks[:3]):
        rec["磁盘%d" % (i + 1)] = norm_disk(d)

    flags = []
    if smart and smart.upper() != "OK":
        flags.append("硬盘SMART:" + smart)
    if any(re.search(r"Microsoft 基本显示|Standard VGA", g) for g in gpus):
        flags.append("显卡驱动异常")
    for k in ("处理器", "主板", "内存", "磁盘1"):
        if not rec.get(k):
            flags.append("缺%s" % k)
    rec["数据状态"] = "异常" if flags else "正常"
    rec["异常说明"] = "；".join(flags)

    dmi = dict(summary.get("DMI", []))
    rec["机器UUID"] = dmi.get("DMI 系统 UUID", "")
    rec["主板序列号"] = dmi.get("DMI 主板序列号", "")
    rec["机器指纹"] = (rec["机器UUID"][-12:].replace("-", "") if rec["机器UUID"] else "") + \
                     (rec["主板序列号"][-6:] if rec["主板序列号"] else "")
    rec["原始摘要"] = text[:4000]
    return rec


def collect(aida_dir=None, profile="/HW", timeout=240):
    d = aida_dir or find_aida64()
    if not d:
        raise RuntimeError("未找到 aida64.exe（查找结果：%s）。程序已找过：自身目录、内嵌引擎、"
                           "C~H 盘的图吧工具箱与常用软件目录。请把图吧工具箱装到 "
                           "D:\\常用软件 或 C:\\图吧工具箱，或用 AIDA64_DIR 环境变量指定目录"
                           % engine_source())
    text, meta = run_report(d, profile=profile, timeout=timeout)
    meta["引擎"] = "%s（%s）" % (engine_source(), d)
    return build_record(text, meta), meta


if __name__ == "__main__":
    import json
    sys.stdout.reconfigure(encoding="utf-8")
    rec, meta = collect(sys.argv[1] if len(sys.argv) > 1 else None)
    print(json.dumps(rec, ensure_ascii=False, indent=2))
