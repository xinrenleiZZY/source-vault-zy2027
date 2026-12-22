# -*- coding:utf-8 -*-
"""
全局配置文件
所有业务参数集中管理，便于系统级维护和更新迭代
"""
import os
from dotenv import load_dotenv
load_dotenv()

# ====================== 环境模式 ======================
IS_LOCAL_DEBUG = True

# ====================== 数据刷新 ======================
# 匹配不到 ASIN 时是否自动运行 scraper 刷新产品数据
AUTO_REFRESH_SCRAPER = os.getenv("AUTO_REFRESH_SCRAPER", "false").lower() == "true"

# 上传图片前是否先清空已有图片
CLEAR_IMAGES_BEFORE_UPLOAD = os.getenv("CLEAR_IMAGES_BEFORE_UPLOAD", "false").lower() == "true"

# 是否自动启动浏览器（CDP 连接失败时是否尝试 launch_persistent）
AUTO_START_BROWSER = os.getenv("AUTO_START_BROWSER", "false").lower() == "true"

# ====================== 默认 xlsx ======================
DEFAULT_XLSX_PATH = os.path.join(
    os.path.dirname(__file__), "idxlsx", "1.xlsx"
)

# ====================== NAS 配置 ======================
NAS_BASE_PATH = r"\\192.168.40.3\00运营美工组"
NAS_USERNAME = os.getenv("NAS_USERNAME", "")
NAS_PASSWORD = os.getenv("NAS_PASSWORD", "")
NAS_AUTO_CONNECT = True            # 访问 NAS 前自动尝试连接
SKIP_NAS_CHECK = True              # 开发调试时跳过 NAS 连接检查

# ====================== 领星系统 ======================
LINGXING_BASE_URL = "https://huizhixin.lingxing.com"
LINGXING_LISTING_URL = "https://huizhixin.lingxing.com/erp/listing"
LINGXING_PUBLISH_QUEUE_URL = "https://huizhixin.lingxing.com/erp/PublishManageV2"

# ====================== 浏览器配置 ======================
BROWSER_HEADLESS = False
BROWSER_TIMEOUT_MS = 30000
BROWSER_SLOW_MO_MS = 200
SCREENSHOT_ON_ERROR = True

# 独立浏览器 CDP 配置
BROWSER_CDP_PORT = 18800  # CDP 调试端口（与 V12 元素提取器统一）
BROWSER_USER_DATA_DIR = os.path.join(os.path.dirname(__file__), "playwright_profile")

# ====================== 重试配置 ======================
RETRY = {
    "max_attempts": 3,
    "delay_ms": 2000,
    "backoff_factor": 2,
}

# ====================== 图片文件规则 ======================
# 支持读取的图片文件扩展名
IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".gif", ".bmp", ".webp", ".tiff"}

# ====================== 图片命名关键词 → 优先级 ======================
# 数字越小优先级越高
# 0=主图  1=详情/内容  2=尺寸/尺寸图+数量图
# 3=细节  4=拼图  5=使用/操作/步骤/组装  99=未识别
KEYWORD_PRIORITY_MAP = {
    "主图": 0,
    "详情": 1, "内容": 1,
    "尺寸": 2, "尺寸图": 2, "数量图": 2,
    "细节": 3,
    "拼图": 4,
    "使用": 5, "操作": 5, "步骤": 5, "组装": 5,
}
UNKNOWN_PRIORITY = 99  # 未识别的中文命名图优先级
MAIN_IMAGE_KEYWORD = "主图"  # 主图识别关键词

# ====================== 图片选取规则 ======================
IMAGE_RULES = {
    "min_count": 5,                     # 最小图片总数（低于此数转人工）
    "max_chinese_count": 5,             # 中文命名图最大数量（含主图，超出转人工）
    "target_positions": 7,              # 目标上传位置数
    "chinese_slots": [3, 4, 5, 6],      # 中文命名图可放入的位置范围
    "digit_start_slot": 2,              # 数字命名图起始位置（位置2固定选第1张）
    # ABCD 规则：中文命名图(不含主图)数量 → 对应放入位置
    "abcd_rule": {
        1: [3],              # 情况A
        2: [4, 5],           # 情况B
        3: [4, 5, 6],        # 情况C
        "4+": [3, 4, 5, 6],  # 情况D（4张及以上）
    },
}

# ====================== NAS 文件夹匹配规则 ======================
# 搜索 ASIN 文件夹时，优先匹配同时包含 ASIN 和以下关键词的文件夹
FOLDER_PROCESS_KEYWORD = "图片处理"

# ====================== 完成通知接口 ======================
# 任务完成后上报 ASIN + 负责人（留空则跳过该步骤）
DONE_NOTIFY_API_URL = os.getenv("DONE_NOTIFY_API_URL", "")
DONE_NOTIFY_SOURCE = os.getenv("DONE_NOTIFY_SOURCE", "product-image-upload")
DONE_NOTIFY_TIMEOUT = int(os.getenv("DONE_NOTIFY_TIMEOUT", "10"))

# ====================== 计数统计 ======================
STATS_DB_PATH = os.path.join(os.path.dirname(__file__), "data", "stats.db")
STATS_AUTO_EXPORT = True
STATS_EXPORT_DIR = os.path.join(os.path.dirname(__file__), "data", "exports")

# ====================== 日志 ======================
LOG_DIR = os.path.join(os.path.dirname(__file__), "logs")
LOG_LEVEL = "INFO"
