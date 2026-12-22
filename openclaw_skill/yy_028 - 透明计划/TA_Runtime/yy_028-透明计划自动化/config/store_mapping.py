"""店铺信息映射表

数据来源：信息匹配.xlsx（含 3 个独立板块的需求表，其中"子账号店铺名"列为紫鸟实际店铺名）
映射字段：紫鸟店铺名(业务别名) -> 品牌名, 领星透明计划账号, Mandatory Information, 紫鸟子账号店铺名
说明：
  - 键（K）为业务别名 / Listing 店铺前缀，如上流传参 --store Climber2021；
  - ziniao_store_name 为紫鸟 WebDriver 店铺列表（getBrowserList browserName）中的真实名称，
    连接紫鸟前必须先用它替换别名，否则 select_target_browser 匹配不到；
  - aliases 为可选别名列表，用于收纳亚马逊后台 / 领星 Listing 的店铺名，
    例如键 "Jollylife" 的 Listing shop 实际是 "Jollylife Direct-US 美国"。
"""

import re
from typing import Optional, Dict

STORE_MAPPING: Dict[str, dict] = {
    "Seagoodbye": {
        "brand": "Seagoodbye",
        "lingxing_account": "SE-Seagoodbye",
        "mandatory_info": "A21J3D05PT0Y5T",
        "ziniao_store_name": "SeaGoodbye2",
    },
    "Fly Since": {
        "brand": "Eternity sky",
        "lingxing_account": "FS-Eternity sky",
        "mandatory_info": "ACWAWH1JU6BQ1",
        "ziniao_store_name": "FlySince2",
    },
    "Happy Buddy": {
        "brand": "Yen Jean",
        "lingxing_account": "HB-Yen Jean",
        "mandatory_info": "A3JT7S3CZX7ZI2",
        "ziniao_store_name": "HappyBuddy2",
    },
    "Youngher": {
        "brand": "luck sea",
        "lingxing_account": "YO-luck sea",
        "mandatory_info": "AXHH421BKCOVO",
        "ziniao_store_name": "Youngher LuckSea2",
    },
    "Geefuun": {
        "brand": "Geefuun",
        "lingxing_account": "GE-Geefuun",
        "mandatory_info": "A40WCAHC6O76Z",
        "ziniao_store_name": "Geefuun2",
    },
    "Easyplay": {
        "brand": "Moon Boat",
        "lingxing_account": "EA-Moon Boat",
        "mandatory_info": "A3O3VY9MG83SIF",
        "ziniao_store_name": "Easyplay子账号",
    },
    "Jollylife": {
        "brand": "jollylife",
        "lingxing_account": "JO-jollylife",
        "mandatory_info": "A1WN36LMZMA2ME",
        "ziniao_store_name": "Jollylife2",
        # 亚马逊后台 / 领星 Listing 店铺名，与业务别名不同，需显式登记
        "aliases": ["Jollylife Direct"],
    },
    "jilmart": {
        "brand": "90shine",
        "lingxing_account": "JI-90shine",
        "mandatory_info": "A1QIM7SE9RHQW8",
        "ziniao_store_name": "Jilmart90shine2",
    },
    "Bright Brilliance Store": {
        "brand": "Winrain",
        "lingxing_account": "BB-Winrain",
        "mandatory_info": "AQZ1N0FHUFF5V",
        "ziniao_store_name": "光华Bright Brilliance Store",
    },
    "Daizi": {
        "brand": "Freesdai",
        "lingxing_account": "DZ-Freesdai",
        "mandatory_info": "A3HA12EVNRXBOP",
        "ziniao_store_name": "LVDAI2",
    },
    "Novelty Dream": {
        "brand": "Maqiauly",
        "lingxing_account": "ND-Maqiauly",
        "mandatory_info": "A28EHPKAMPCYTO",
        "ziniao_store_name": "NoveltyDream2",
    },
    "Tks Brother": {
        "brand": "Lvdeer",
        "lingxing_account": "TB-Lvdeer",
        "mandatory_info": "AGEOBC87QMCEQ",
        "ziniao_store_name": "Tks Brother子账号",
    },
    "Be very good": {
        "brand": "Jpfezry",
        "lingxing_account": "BV-Jpfezry",
        "mandatory_info": "A2RY6WWU2R1T17",
        "ziniao_store_name": "beibing  new",
    },
    "Climber2021": {
        "brand": "Renbuzhu",
        "lingxing_account": "CL-Renbuzhu",
        "mandatory_info": "A19DMZ16DTWT6Y",
        "ziniao_store_name": "刘建峰new",
    },
    "Final Winner": {
        "brand": "Tieshankao",
        "lingxing_account": "FW-Tieshankao",
        "mandatory_info": "A3IJ3ESVLEYRZ3",
        "ziniao_store_name": "舒逢威new",
    },
    "Play Novelty": {
        "brand": "80UncleKimby",
        "lingxing_account": "PN-80UncleKimby",
        "mandatory_info": "A7931BB1H7I3",
        "ziniao_store_name": "Play Novelty子账号",
    },
}

# 需要手动同步的8个店铺（根据需求文档）
SYNC_STORES = [
    "Seagoodbye", "Fly Since", "Happy Buddy", "Youngher",
    "Geefuun", "Easyplay", "Jollylife", "jilmart",
]


def _norm_name(name: str) -> str:
    """归一化用于比较的店铺名：去空白/连字符/下划线并转小写"""
    return re.sub(r"[\s\-_]+", "", str(name or "")).lower()


def _match_store_key(name: str) -> Optional[str]:
    """用归一化名字匹配键、紫鸟店铺名、别名"""
    target = _norm_name(name)
    if not target:
        return None
    for key, info in STORE_MAPPING.items():
        aliases = info.get("aliases") or []
        if isinstance(aliases, str):
            aliases = [aliases]
        candidates = [key, info.get("ziniao_store_name") or "", *aliases]
        if any(c and _norm_name(c) == target for c in candidates):
            return key
    return None


def resolve_store_key(store_name: str) -> Optional[str]:
    """把店铺名解析为 STORE_MAPPING 的键

    匹配顺序：键（忽略大小写/空白/连字符） -> 紫鸟店铺名 -> aliases
    -> 去掉站点/地区后缀后重试（如 "Jollylife Direct-US 美国" -> "Jollylife Direct"）。

    用于容忍指令、Listing shop、亚马逊后台店铺名与映射表键之间的命名差异，
    避免同一店铺因名字不同被判为"店铺不一致"或被当成两个店铺分组。
    """
    if not store_name:
        return None
    name = str(store_name).strip()
    if not name:
        return None
    key = _match_store_key(name)
    if key:
        return key
    cleaned = normalize_shop_name(name)
    if cleaned and cleaned != name:
        return _match_store_key(cleaned)
    return None


def get_store_info(store_name: str) -> Optional[Dict]:
    """根据紫鸟店铺名获取店铺信息（大小写不敏感）"""
    key = resolve_store_key(store_name)
    return STORE_MAPPING.get(key) if key else None


def get_lingxing_account(store_name: str) -> Optional[str]:
    """获取领星透明计划账号"""
    info = get_store_info(store_name)
    return info["lingxing_account"] if info else None


def get_mandatory_info(store_name: str) -> Optional[str]:
    """获取 Mandatory Information"""
    info = get_store_info(store_name)
    return info["mandatory_info"] if info else None


def get_brand(store_name: str) -> Optional[str]:
    """获取品牌名"""
    info = get_store_info(store_name)
    return info["brand"] if info else None


def get_ziniao_store_name(store_name: str) -> Optional[str]:
    """获取紫鸟子账号店铺名（getBrowserList 中的真实 browserName，大小写不敏感）

    连接紫鸟前必须用该名称替换业务别名（如 Climber2021 -> 刘建峰new），
    否则 select_target_browser / get_store_debugging_port_by_title 匹配不到真实店铺。
    """
    info = get_store_info(store_name)
    if not info:
        return None
    return info.get("ziniao_store_name") or info.get("brand") or store_name


def normalize_shop_name(shop: str) -> str:
    """把 Listing 接口返回的 shop/seller_name 归一化为紫鸟店铺名

    示例：
        "Easyplay-US 美国"      -> "Easyplay"
        "Climber2021-US"        -> "Climber2021"
        "Seagoodbye"            -> "Seagoodbye"
    """
    if not shop:
        return ""
    name = str(shop).strip()
    # 去掉 " 美国" / " 加拿大" 等地区后缀
    import re
    name = re.sub(r"\s+[^A-Za-z0-9].*$", "", name)
    # 去掉 "-US" / "-UK" 等站点后缀
    name = re.sub(r"-(US|CA|UK|DE|FR|IT|ES|JP|MX|AU|AE|IN|SE|NL|PL|SG|SA|TR|BR|BE|EG|ZA|PE|CH)$", "", name, flags=re.I)
    return name.strip()


def get_store_info_by_shop(shop: str) -> Optional[Dict]:
    """根据 Listing 的 shop 字段获取店铺信息（品牌/账号/Mandatory，大小写不敏感）"""
    store = normalize_shop_name(shop)
    return get_store_info(store)


def find_store_by_brand(brand_name: str) -> Optional[str]:
    """按透明计划品牌名（brand_name）反查紫鸟店铺名

    抓取数据 transparency_products.json 的 brand_name 字段即映射表中的品牌，
    用于阶段三 OPR 表格自动判定店铺与 Mandatory Information。
    """
    if not brand_name:
        return None
    target = str(brand_name).strip()
    for store, info in STORE_MAPPING.items():
        if str(info.get("brand") or "").strip() == target:
            return store
    return None


def find_store_by_account(account_name: str) -> Optional[str]:
    """按领星透明计划账号（account_name）反查紫鸟店铺名

    抓取数据 transparency_products.json 的 account_name 字段
    （如 "EA-Moon Boat"）即映射表中的 lingxing_account。
    """
    if not account_name:
        return None
    target = str(account_name).strip()
    for store, info in STORE_MAPPING.items():
        if str(info.get("lingxing_account") or "").strip() == target:
            return store
    return None


def resolve_store_from_product(record: Dict) -> Optional[str]:
    """按抓取记录（含 brand_name / account_name）反查紫鸟店铺名

    优先用领星账号（唯一），失败再用品牌名兜底。
    """
    account = (record or {}).get("account_name") or ""
    store = find_store_by_account(account)
    if store:
        return store
    brand = (record or {}).get("brand_name") or ""
    return find_store_by_brand(brand)
