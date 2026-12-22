# -*- coding: utf-8 -*-
"""把 AIDA64 的原始文字归一化成旧表口径（英特尔 酷睿i5-9400F @ 2.90GHz 六核 这类写法）。"""
import re

CORE_WORDS = {
    "SingleCore": "单核", "DualCore": "双核", "QuadCore": "四核", "HexaCore": "六核",
    "OctaCore": "八核", "DecaCore": "十核", "DodecaCore": "十二核",
}
BRAND_MAP = {
    "Asus": "华硕", "ASUSTeK": "华硕", "Gigabyte": "技嘉", "MSI": "微星", "ASRock": "华擎",
    "Biostar": "映泰", "Colorful": "七彩虹", "Maxsun": "铭瑄", "Onda": "昂达",
    "AOC": "冠捷", "Samsung": "三星", "Dell": "戴尔", "HP": "惠普", "Philips": "飞利浦",
    "Kingston": "金士顿", "Kingbank": "金百达", "KingBank": "金百达", "0B92": "金百达",
    "ADATA": "威刚", "Micron": "美光", "Crucial": "英睿达", "Hynix": "海力士",
    "Teclast": "台电", "ZHITAI": "致态", "KIOXIA": "铠侠", "WDC": "西部数据",
    "Seagate": "希捷", "KingSpec": "金胜维",
}
NOMINAL_DISK = (120, 128, 160, 240, 256, 320, 480, 500, 512, 1000, 2000, 4000)


def _brand(s):
    for k, v in BRAND_MAP.items():
        s = re.sub(r"(?<![A-Za-z])%s(?![A-Za-z])" % re.escape(k), v, s, flags=re.I)
    return s


def norm_cpu(summary_line, base_mhz=None):
    """'HexaCore Intel Core i5-9400F, 3900 MHz (39 x 100)' -> '英特尔 酷睿i5-9400F @ 2.90GHz 六核'"""
    s = summary_line or ""
    cores = ""
    m = re.match(r"^(%s)\s+(.*)$" % "|".join(CORE_WORDS), s)
    if m:
        cores, s = CORE_WORDS[m.group(1)], m.group(2)
    s = re.sub(r",\s*[\d.]+\s*MHz.*$", "", s).strip()
    s = re.sub(r"\s*@\s*[\d.]+\s*GHz.*$", "", s, flags=re.I).strip()
    s = s.replace("(R)", "").replace("(TM)", "")
    s = re.sub(r"\bCPU\b", "", s, flags=re.I)
    s = s.replace("Intel Core Ultra", "英特尔 酷睿Ultra").replace("Intel Core", "英特尔 酷睿")
    s = s.replace("Intel Pentium", "英特尔 奔腾").replace("Intel Celeron", "英特尔 赛扬")
    s = s.replace("AMD Ryzen", "AMD 锐龙").replace("AMD Athlon", "AMD 速龙")
    s = re.sub(r"^Intel\s+", "英特尔 ", s)
    s = re.sub(r"\s*@\s*", " @ ", s)
    s = re.sub(r"(酷睿|锐龙|奔腾|赛扬)\s+(?=[iI]\d|Ultra|\d)", r"\1", s)
    s = re.sub(r"\s+", " ", s).strip()
    mhz = base_mhz
    if mhz is None:
        mm = re.search(r"([\d.]+)\s*MHz", summary_line or "")
        mhz = float(mm.group(1)) if mm else None
    ghz = (" @ %.2fGHz" % (mhz / 1000.0)) if mhz else ""
    return (s + ghz + (" " + cores if cores else "")).strip()


def norm_board(name_line, chipset_line=""):
    """'Asus Prime B360M-A  (2 PCI-E ...)' -> '华硕 PRIME B360M-A（英特尔 B360 芯片组）'"""
    name = re.sub(r"\(.*$", "", name_line or "").strip()
    name = re.sub(r"\b(COMPUTER|INC\.?|CORPORATION|CORP\.?|CO\.,?\s*LTD\.?)\b",
                  " ", name, flags=re.I)
    name = re.sub(r"\s*[.,;:]\s*", " ", name)
    name = re.sub(r"\s+", " ", name).strip()
    if not name:
        return ""
    parts = name.split()
    if parts:
        b = _brand(parts[0])
        parts = [b] + [p.upper() if p.lower() in ("prime", "pro", "tuf", "rog") else p for p in parts[1:]]
    name = " ".join(parts)
    chip = ""
    cs = chipset_line or ""
    m = re.search(r"\b([ABHZX]\d{3})\b", cs)
    if m:
        brand = "英特尔" if "Intel" in cs else ("AMD" if "AMD" in cs else "")
        chip = "%s %s" % (brand, m.group(1))
    elif cs:
        chip = cs.split(",")[0].strip()
    return "%s（%s 芯片组）" % (name, chip) if chip else name


def norm_memory(total_line, spd_blocks):
    """SPD 页块 + '32683 MB (DDR4 SDRAM)' -> '金百达 32GB DDR4 2666MHz（16GB×2）'"""
    sticks = []
    for b in spd_blocks:
        m = re.search(r"([\d.]+)\s*GB", b.get("模块容量", "") or "")
        if not m:
            continue
        sp = re.search(r"DDR\d-(\d+)", b.get("存取速度", "") or "")
        ty = (b.get("存取类型", "") or "").split()
        sticks.append({"size": int(float(m.group(1))),
                       "speed": sp.group(1) if sp else "",
                       "type": ty[0] if ty else "",
                       "brand": (b.get("模块名称", "") or "").strip()})
    if sticks:
        total = sum(s["size"] for s in sticks)
        speed = sticks[0]["speed"]
        mtype = sticks[0]["type"]
        mk = _brand(sticks[0]["brand"]) if sticks[0]["brand"] else ""
        sizes = [s["size"] for s in sticks]
        if len(set(sizes)) == 1:
            pair = "（%dGB×%d）" % (sizes[0], len(sizes))
        else:
            pair = "（%s）" % "+".join("%dGB" % s for s in sizes)
        head = " ".join(x for x in [mk, "%dGB" % total, mtype, (speed + "MHz") if speed else ""] if x)
        return (head + pair).strip()
    m = re.search(r"([\d.]+)\s*MB", total_line or "")
    if not m:
        return ""
    mm = re.search(r"\((DDR\d[^)]*)\)", total_line or "")
    ddr = mm.group(1).replace(" SDRAM", "") if mm else ""
    return ("%dGB %s" % (int(round(float(m.group(1)) / 1024.0)), ddr)).strip()


def norm_gpu(line):
    s = (line or "").strip()
    if not s:
        return ""
    m = re.match(r"^(.*?)\s*\(([\d.]+)\s*GB\)\s*$", s)
    name, vram = (m.group(1).strip(), m.group(2)) if m else (s, "")
    if re.match(r"^(GeForce|TITAN)", name):
        name = "NVIDIA " + name
    elif re.match(r"^(Radeon RX|Radeon Pro)", name):
        name = "AMD " + name
    return "%s（%sGB）" % (name, vram) if vram else name


def norm_monitor_block(b):
    """显示器页块 -> '27B30H [冠捷 AOC2703]（27 英寸）'"""
    model = b.get("型号") or b.get("显示器名称", "")
    dev = b.get("显示器 ID", "")
    name = b.get("显示器名称", "")
    brand = name.split()[0] if name else ""
    bcn = _brand(brand)
    size = re.search(r"([\d.]+)\"", b.get("显示器类型", "") or "")
    tag = "%s %s" % (bcn, dev) if (bcn and dev) else (dev or bcn)
    left = "%s [%s]" % (model, tag) if tag else model
    return left + ("（%s 英寸）" % size.group(1) if size else "")


def norm_monitor(line):
    """摘要行兜底：'AOC 27B30H  [27\" LCD]  (XZ...)' -> '27B30H [冠捷 AOC]（27 英寸）'"""
    s = (line or "").strip()
    if not s:
        return ""
    m = re.match(r"^(\S+)\s+(\S+)", s)
    brand, model = (m.group(1), m.group(2)) if m else ("", s)
    bcn = _brand(brand)
    size = re.search(r"\[(\d+(?:\.\d+)?)\"", s)
    tag = ("%s %s" % (bcn, brand)).strip() if brand else ""
    left = "%s [%s]" % (model, tag) if tag else model
    return left + ("（%s 英寸）" % size.group(1) if size else "")


def norm_disk(model_line):
    """'Teclast 256GB A850  (238 GB)' -> 'Teclast 256GB A850（256GB）'"""
    line = (model_line or "").strip()
    if not line:
        return ""
    m = re.match(r"^(.*?)\s+\(([\d.]+)\s*GB\)\s*$", line)
    model, actual = (m.group(1).strip(), float(m.group(2))) if m else (line, None)
    nom = None
    mm = re.search(r"(\d+)\s*(TB|GB)\b", model, re.I)
    if mm:
        nom = int(float(mm.group(1)) * 1000) if mm.group(2).upper() == "TB" else int(mm.group(1))
    elif actual:
        nom = next((x for x in NOMINAL_DISK if x >= actual - 0.5), int(round(actual / 100.0)) * 100)
    return "%s（%sGB）" % (model, nom) if nom else model


def norm_os(line):
    s = (line or "").strip()
    s = re.sub(r"^Microsoft\s+", "", s)
    s = s.replace("Windows 11 Pro", "Windows 11 专业版").replace("Windows 10 Pro", "Windows 10 专业版")
    return s
