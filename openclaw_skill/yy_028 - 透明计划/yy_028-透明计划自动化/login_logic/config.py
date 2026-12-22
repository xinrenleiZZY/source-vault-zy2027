r"""紫鸟驱动配置（整合 V13.8.10 版本 + 兼容现有项目）

支持从环境变量覆盖：
    ZINIAO_BROWSER_PATH / ZINIAO_API_PORT / ZINIAO_API_URL
    ZINIAO_COMPANY / ZINIAO_USERNAME / ZINIAO_PASSWORD

紫鸟安装目录在多台机器上不固定（C:\ziniao / D:\ziniao / Program Files 等），
未显式配置 ZINIAO_BROWSER_PATH 时自动探测，见 detect_ziniao_browser_path()。
"""

import os
import string
import subprocess
from pathlib import Path


def _load_env_file():
    """把项目根目录 .env 载入 os.environ（不覆盖已存在项）

    便于多台机器通过 .env 里的 ZINIAO_BROWSER_PATH 指定各自安装目录。
    """
    env_file = Path(__file__).resolve().parent.parent / ".env"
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
    except Exception:
        pass


_load_env_file()

# ====================== 紫鸟客户端 ======================
# 紫鸟浏览器可执行文件路径兜底值（全部探测失败时使用，保证报错信息可读）
ZINIAO_BROWSER_PATH_FALLBACK = r"C:\ziniao\ziniao.exe"


def _iter_local_drives() -> list:
    """枚举本机固定磁盘盘符；探测失败时退化为 C-Z（不触达网络盘/光驱，避免卡顿）"""
    try:
        import ctypes
        DRIVE_FIXED = 3
        drives = [
            d for d in string.ascii_uppercase
            if ctypes.windll.kernel32.GetDriveTypeW(f"{d}:\\") == DRIVE_FIXED
        ]
        return drives or list(string.ascii_uppercase)
    except Exception:
        return list(string.ascii_uppercase)


def _path_from_running_process() -> str:
    """已启动紫鸟时，直接取其进程可执行文件路径（最准确）"""
    try:
        out = subprocess.check_output(
            "wmic process where \"name='ziniao.exe'\" get ExecutablePath /format:list",
            text=True, errors="ignore", timeout=10, stderr=subprocess.DEVNULL,
        )
    except Exception:
        return ""
    for line in out.splitlines():
        key, _, value = line.strip().partition("=")
        if key.lower() == "executablepath" and value.strip() and os.path.exists(value.strip()):
            return value.strip()
    return ""


def detect_ziniao_browser_path() -> str:
    """智能探测紫鸟客户端路径（适配多台机器安装目录不固定）

    优先级：
      1) 环境变量 ZINIAO_BROWSER_PATH（显式指定且文件存在）
      2) 正在运行的 ziniao.exe 进程路径
      3) 常见安装位置：各固定盘 {盘}:\\ziniao\\ziniao.exe、Program Files\\ziniao\\ziniao.exe
      4) 各固定盘根目录下名称含 ziniao 的目录（如 E:\\ziniao软件\\ziniao.exe）
      5) 兜底：环境变量原值 / ZINIAO_BROWSER_PATH_FALLBACK
    """
    # 1) 环境变量显式指定
    env_path = (os.getenv("ZINIAO_BROWSER_PATH") or "").strip()
    if env_path and os.path.exists(env_path):
        return env_path

    # 2) 正在运行的紫鸟进程
    running = _path_from_running_process()
    if running:
        return running

    drives = _iter_local_drives()

    # 3) 常见安装位置
    for drive in drives:
        for path in (
            rf"{drive}:\ziniao\ziniao.exe",
            rf"{drive}:\Program Files\ziniao\ziniao.exe",
            rf"{drive}:\Program Files (x86)\ziniao\ziniao.exe",
        ):
            if os.path.exists(path):
                return path

    # 4) 盘根一级目录名含 ziniao 的
    for drive in drives:
        try:
            for entry in os.scandir(f"{drive}:\\"):
                if entry.is_dir() and "ziniao" in entry.name.lower():
                    path = os.path.join(entry.path, "ziniao.exe")
                    if os.path.exists(path):
                        return path
        except Exception:
            continue

    # 5) 兜底
    return env_path or ZINIAO_BROWSER_PATH_FALLBACK


ZINIAO_BROWSER_PATH = detect_ziniao_browser_path()
# 紫鸟 API 网关监听端口（以 WebDriver 模式启动时的 HTTP 端口，与原始 登录逻辑/config.py 保持一致为 9515）
ZINIAO_API_PORT = int(os.getenv("ZINIAO_API_PORT", "9515"))
# 网关 API 地址
ZINIAO_API_URL = os.getenv("ZINIAO_API_URL", f"http://127.0.0.1:{ZINIAO_API_PORT}")

# ====================== 紫鸟账号凭据 ======================
# 注意：优先环境变量，避免凭据入库
ZINIAO_COMPANY = os.getenv("ZINIAO_COMPANY", "广州汇挚鑫科技")
ZINIAO_USERNAME = os.getenv("ZINIAO_USERNAME", "xiazhanggui")
ZINIAO_PASSWORD = os.getenv("ZINIAO_PASSWORD", "123amazonc.")

# ====================== 超时 & 等待参数 ======================
# 单次 API 请求超时（秒）
ZINIAO_API_TIMEOUT = int(os.getenv("ZINIAO_API_TIMEOUT", "120"))
# 启动紫鸟客户端后的固定等待时长（秒）
ZINIAO_BROWSER_BOOT_WAIT = int(os.getenv("ZINIAO_BROWSER_BOOT_WAIT", "10"))
# 核心服务就绪检测：最大重试次数 & 每次间隔（秒）
ZINIAO_CORE_WAIT_RETRIES = int(os.getenv("ZINIAO_CORE_WAIT_RETRIES", "60"))
ZINIAO_CORE_WAIT_INTERVAL = int(os.getenv("ZINIAO_CORE_WAIT_INTERVAL", "3"))
# 店铺启动后窗口标题校验：最大轮询次数 & 间隔（秒）
ZINIAO_TITLE_CHECK_RETRIES = int(os.getenv("ZINIAO_TITLE_CHECK_RETRIES", "20"))
ZINIAO_TITLE_CHECK_INTERVAL = int(os.getenv("ZINIAO_TITLE_CHECK_INTERVAL", "1"))
# CDP 附着后等待浏览器上下文/标签页的最大轮询次数（每次 1 秒）
CDP_CTX_WAIT_RETRIES = int(os.getenv("CDP_CTX_WAIT_RETRIES", "20"))

# ====================== 默认店铺 ======================
# 不传店铺名时默认打开的店铺（留空则取店铺列表第一个）
ZINIAO_LOCAL_SHOP_NAME = os.getenv("ZINIAO_LOCAL_SHOP_NAME", "")

# ====================== 兼容旧配置（ziniao_driver.py 使用） ======================
# 候选探测端口（旧版 ziniao_client 使用）
ZINIAO_PORTS = [33532, 9515, 9516, 9510, 9520]
# 浏览器窗口缩放比例
ZINIAO_WINDOW_SCALE = float(os.getenv("ZINIAO_WINDOW_SCALE", "0.8"))
# 页面加载超时（毫秒）
PAGE_TIMEOUT = int(os.getenv("PAGE_TIMEOUT", "30000"))
# 亚马逊库存页目标地址
INVENTORY_BASE_URL = os.getenv(
    "INVENTORY_BASE_URL", "https://sellercentral.amazon.com/inventory"
)
