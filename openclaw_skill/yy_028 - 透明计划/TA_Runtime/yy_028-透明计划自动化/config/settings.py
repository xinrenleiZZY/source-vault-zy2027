"""全局配置

支持通过 config.json 覆盖默认值（复制 config.json.example 为 config.json 后填写）。
敏感字段（领星/飞书密钥）也可用环境变量覆盖，避免入库：
    LINGXING_APP_ID / LINGXING_APP_SECRET / LINGXING_LOGIN_ACCOUNT / LINGXING_LOGIN_PASSWORD
    FEISHU_APP_ID / FEISHU_APP_SECRET / FEISHU_CHAT_ID / ZINIAO_CDP_PORT
"""

import json
import os
import sys
from pathlib import Path

# 项目根目录：
# - 开发模式：取源码位置（config/ 的上一级）
# - PyInstaller 打包(frozen)：源码在临时解包目录，根目录指向 exe 所在目录，
#   使日志(logs/)、产物(data/)、配置(config.json)统一落在 exe 旁，便于发布与读取状态
if getattr(sys, "frozen", False):
    PROJECT_ROOT = Path(sys.executable).resolve().parent
else:
    PROJECT_ROOT = Path(__file__).resolve().parent.parent

# 数据目录
DATA_DIR = PROJECT_ROOT / "data"
TEMPLATES_DIR = DATA_DIR / "templates"
# 阶段一产物（加入透明标签）: data/output
OUTPUT_DIR = DATA_DIR / "output"
# 阶段二产物（手动同步-店铺维度管理）: data/output_2
OUTPUT_2_DIR = DATA_DIR / "output_2"
# 阶段三产物（开启 OPR）: data/output_3
OUTPUT_3_DIR = DATA_DIR / "output_3"
CACHE_DIR = DATA_DIR / "cache"
DB_DIR = DATA_DIR / "db"
LOG_DIR = DATA_DIR / "logs"

# 配置文件（敏感信息不入库）
CONFIG_FILE = PROJECT_ROOT / "config.json"

# 同步店铺范围（可由 config.json 的 sync_stores 覆盖）
SYNC_STORES_OVERRIDE = None

# 原始需求目录（引用模板文件）
REQUIREMENTS_DIR = PROJECT_ROOT.parent / "yy_028-透明计划板块自动化需求，含3个独立板块"

# 模板备用目录（需求目录缺失/迁移时兜底，见 mode_file/）
MODE_FILE_DIR = PROJECT_ROOT / "mode_file"

# 领星配置
LINGXING = {
    "base_url": "https://huizhixin.lingxing.com",
    "login_url": "https://huizhixin.lingxing.com/login",
    "openapi_url": "https://openapi.lingxing.com",
    "upc_manage_url": "https://huizhixin.lingxing.com/erp/upcManage",
    "upc_list_url": "https://huizhixin.lingxing.com/api/module/listingPublish/upc.manager/getList",
    # UPC 备注更新接口（已实测确认 2026-08-07）
    "upc_update_url": "https://huizhixin.lingxing.com/api/module/listingPublish/upc.manager/editRemarkInfo",
    # Listing 数据接口（待抓包确认，如 /api/module/listing/.../list）
    "listing_list_url": "",
    "transparency_url": "https://huizhixin.lingxing.com/erp/transparencyManage",
    # 透明计划商品列表接口（已抓包确认 2026-08-10，见 data/api_h/）
    "transparency_list_url": "https://gw.lingxingerp.com/shipment-service/api/v1/transparencyProduct/getTransparencyProductList",
    "listing_url": "https://huizhixin.lingxing.com/erp/listing",
    "app_id": "",
    "app_secret": "",
    "login_account": "",
    "login_password": "",
}

# UPC 使用情况实时库（预分配 allocate / 审核 audit 服务）
# 见项目外文档《UPC使用情况实时库接口文档.md》；可用 config.json upc_repo 或
# 环境变量 UPC_REPO_BASE_URL / UPC_REPO_API_TOKEN 覆盖
UPC_REPO = {
    "base_url": "http://192.168.40.34:7640",
    "api_token": "",
}

# 透明计划网站
TRANSPARENCY = {
    "enrollment_url": "https://transparency.amazon.com/v2/products/enrollment",
    # 上传页面（已实测确认 2026-08-10）
    "enrollment_upload_url": "https://transparency.amazon.com/v2/products/enrollment/upload",
    "opr_upload_url": "https://transparency.amazon.com/v2/opr/upload",
    "manage_url": "https://transparency.amazon.com/v2/products/manage",
}

# 紫鸟浏览器配置（CDP连接）
# 紫鸟固定 9222 端口启动（多店铺共用一个浏览器实例，店铺为其中的窗口）
ZINIAO = {
    "cdp_port": 9222,  # 默认端口（config.json ziniao.cdp_port 可覆盖）
    "cdp_url": "http://127.0.0.1:9222",
    # 紫鸟下载目录基础路径：%APPDATA%\ziniaobrowserdatas\ziniao browser\{店铺名}
    # 店铺子目录名通常是紫鸟店铺全名（如 Easyplay子账号），用环境变量提高可移植性
    "download_dir_base": os.path.join(
        os.environ.get("APPDATA", str(Path.home() / "AppData" / "Roaming")),
        "ziniaobrowserdatas",
        "ziniao browser",
    ),
}

# 谷歌浏览器（领星）配置：固定 16600 端口
# 阶段二/三中"回到谷歌浏览器打开领星"即连接此端口
LX_BROWSER = {
    "cdp_port": 16600,
    "cdp_url": "http://127.0.0.1:16600",
}

# 浏览器配置
BROWSER = {
    "headless": False,
    "user_data_dir": str(PROJECT_ROOT / "playwright_profile"),
    "channel": "chrome",
    "timeout": 30000,
    "locale": "zh-CN",
}

# 模板文件映射
TEMPLATES = {
    "product_onboarding": "ProductOnboardingTemplate模板.xlsm",
    "empty_opr": "Empty_Template模板.xlsm",
    "import_transparency": "导入透明计划商品模板.xlsx",
}

# 飞书通知（可选）
FEISHU = {
    "app_id": "",
    "app_secret": "",
    "chat_id": "",  # 目标群 chat_id（receive_id_type=chat_id），多个群用英文逗号分隔
}

# 日志配置
LOG = {
    "level": "INFO",
    "format": "%(asctime)s [%(levelname)s] %(message)s",
    "datefmt": "%Y-%m-%d %H:%M:%S",
}

# 操作延迟（秒）
DELAY = {
    "short": 0.5,
    "medium": 1.5,
    "long": 3.0,
    "upload_wait": 300,  # 上传后等待审核最大秒数
    "retry_interval": 20,  # 透明计划页面刷新间隔
}


def _load_env_file():
    """加载项目根目录 .env 到 os.environ（不覆盖已存在的环境变量）

    让 FEISHU_APP_ID / FEISHU_APP_SECRET / FEISHU_CHAT_ID 等敏感项可从 .env 读取，
    避免写入 config.json 入库。
    """
    env_file = PROJECT_ROOT / ".env"
    if not env_file.exists():
        return
    try:
        for raw in env_file.read_text(encoding="utf-8").splitlines():
            line = raw.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, _, value = line.partition("=")
            key = key.strip()
            if key:
                os.environ.setdefault(key, value.strip().strip("'\""))
    except Exception as e:
        print(f"[配置] 读取 .env 失败: {e}")


def _load_config_file():
    """加载 config.json，合并覆盖默认配置；支持环境变量覆盖敏感项"""
    global SYNC_STORES_OVERRIDE

    if CONFIG_FILE.exists():
        try:
            with open(CONFIG_FILE, encoding="utf-8") as f:
                cfg = json.load(f)
        except Exception as e:
            print(f"[配置] 读取 config.json 失败，使用默认配置: {e}")
            cfg = {}
    else:
        cfg = {}

    def _merge(target: dict, section, env_map: dict = None):
        if isinstance(section, dict):
            for k, v in section.items():
                if v is not None and str(v) != "":
                    target[k] = v
        if env_map:
            for k, env_key in env_map.items():
                if os.environ.get(env_key):
                    target[k] = os.environ[env_key]

    _merge(LINGXING, cfg.get("lingxing"), {
        "app_id": "LINGXING_APP_ID",
        "app_secret": "LINGXING_APP_SECRET",
        "login_account": "LINGXING_LOGIN_ACCOUNT",
        "login_password": "LINGXING_LOGIN_PASSWORD",
    })
    _merge(FEISHU, cfg.get("feishu"), {
        "app_id": "FEISHU_APP_ID",
        "app_secret": "FEISHU_APP_SECRET",
        "chat_id": "FEISHU_CHAT_ID",
    })
    _merge(ZINIAO, cfg.get("ziniao"))
    _merge(LX_BROWSER, cfg.get("lx_browser"))
    _merge(BROWSER, cfg.get("browser"))
    _merge(UPC_REPO, cfg.get("upc_repo"), {
        "base_url": "UPC_REPO_BASE_URL",
        "api_token": "UPC_REPO_API_TOKEN",
    })

    if isinstance(cfg.get("delay"), dict):
        DELAY.update({k: v for k, v in cfg["delay"].items() if v is not None})

    stores = (cfg.get("ziniao") or {}).get("stores")
    if isinstance(stores, dict):
        ZINIAO["store_ports"] = {str(k): int(v) for k, v in stores.items() if v}

    env_port = os.environ.get("ZINIAO_CDP_PORT")
    if env_port:
        ZINIAO["cdp_port"] = int(env_port)

    sync_stores = cfg.get("sync_stores")
    if isinstance(sync_stores, list) and sync_stores:
        SYNC_STORES_OVERRIDE = [str(s) for s in sync_stores]


def resolve_cdp_port(store_name: str = "", default_port: int = None) -> int:
    """按店铺名解析紫鸟 CDP 端口（config.json 的 ziniao.stores 映射），未配置则用默认端口"""
    default_port = default_port or ZINIAO["cdp_port"]
    ports = ZINIAO.get("store_ports") or {}
    if store_name and store_name in ports:
        return int(ports[store_name])
    return int(default_port)


_load_env_file()
_load_config_file()
