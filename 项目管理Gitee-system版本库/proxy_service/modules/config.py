import os
from dotenv import load_dotenv

load_dotenv()
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

HOST = os.getenv("HOST", "0.0.0.0")
PORT = int(os.getenv("PORT", "5000"))
DEBUG = os.getenv("DEBUG", "false").lower() == "true"
LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO")

# Windows 上 localhost 可能优先解析到 ::1，而 Memurai/PostgreSQL 只监听 IPv4。
# 默认使用显式 IPv4，避免预检和业务线程出现间歇性连接失败。
REDIS_HOST = os.getenv("REDIS_HOST", "127.0.0.1")
REDIS_PORT = int(os.getenv("REDIS_PORT", "6379"))
REDIS_DB = int(os.getenv("REDIS_DB", "0"))
REDIS_PASSWORD = os.getenv("REDIS_PASSWORD", "")

# Redis 故障时仍将状态写入本地 SQLite，避免 Memurai/Redis 重启后退化为
# 纯内存并丢失代理用户、账号索引和登录态。健康检查仍会明确报告 Redis 降级。
STORAGE_FALLBACK_ENABLED = os.getenv("STORAGE_FALLBACK_ENABLED", "true").lower() == "true"
STORAGE_FALLBACK_PATH = os.getenv("STORAGE_FALLBACK_PATH", "data/storage_fallback.db")

# 数据仓库（获取的数据按领星账号入库，表名带账号后缀）
# SQLite: sqlite:///data/lx_data.db   生产推荐 PostgreSQL:
# postgresql://user:pass@host:5432/dbname
DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///data/lx_data.db")
# 项目固定安装 psycopg2-binary。SQLAlchemy 新版本可能把普通
# postgresql:// 自动路由到 psycopg(v3)，导致未安装 psycopg 的环境失败。
# 显式指定 psycopg2，同时兼容已有 .env 和 Docker Compose 配置。
if DATABASE_URL.startswith("postgresql://"):
    DATABASE_URL = "postgresql+psycopg2://" + DATABASE_URL[len("postgresql://"):]
DATA_STORE_ENABLED = os.getenv("DATA_STORE_ENABLED", "true").lower() == "true"
DATA_TABLE_PREFIX = os.getenv("DATA_TABLE_PREFIX", "lx_data")  # 表名前缀，最终为 lx_data_{账号后缀}
DATA_STORE_INTERVAL = int(os.getenv("DATA_STORE_INTERVAL", "300"))  # 秒，去重窗口（同URL+Body 多久内不重复落库）
DATA_RETENTION_ENABLED = os.getenv("DATA_RETENTION_ENABLED", "true").lower() == "true"
DATA_RETENTION_DAYS = int(os.getenv("DATA_RETENTION_DAYS", "7"))
DATA_MAINTENANCE_INTERVAL = int(os.getenv("DATA_MAINTENANCE_INTERVAL", "21600"))
DATA_MAINTENANCE_STARTUP_DELAY = int(os.getenv("DATA_MAINTENANCE_STARTUP_DELAY", "300"))
DATA_MAINTENANCE_BATCH_SIZE = int(os.getenv("DATA_MAINTENANCE_BATCH_SIZE", "1000"))
DATA_CONTENT_DEDUP_ENABLED = os.getenv("DATA_CONTENT_DEDUP_ENABLED", "true").lower() == "true"

# 大字段外置到 NAS：单个 data JSON 达到阈值后写为 .json.gz，
# 数据库中只保存文件相对路径、SHA-256、原始字节数和读取指针。
DATA_EXTERNAL_ENABLED = os.getenv("DATA_EXTERNAL_ENABLED", "true").lower() == "true"
DATA_EXTERNAL_BACKEND = os.getenv("DATA_EXTERNAL_BACKEND", "filesystem").lower()
DATA_EXTERNAL_ROOT = os.getenv(
    "DATA_EXTERNAL_ROOT",
    r"\\192.168.40.3\home\lingxing-Zenyth-Auto-DB",
)
DATA_EXTERNAL_THRESHOLD_BYTES = int(os.getenv("DATA_EXTERNAL_THRESHOLD_BYTES", "1048576"))
DATA_EXTERNAL_HTTP_URL = os.getenv("DATA_EXTERNAL_HTTP_URL", "").rstrip("/")
DATA_EXTERNAL_HTTP_TOKEN = os.getenv("DATA_EXTERNAL_HTTP_TOKEN", "")
DATA_EXTERNAL_HTTP_TIMEOUT = float(os.getenv("DATA_EXTERNAL_HTTP_TIMEOUT", "60"))
DATA_MIGRATION_ON_STARTUP = os.getenv(
    "DATA_MIGRATION_ON_STARTUP", "false"
).lower() == "true"

# 内部服务站的任务级配额（按代理用户统计）。自动分页只在最外层计 1 次，
# 具体页数不重复占用配额；以下默认值是内部使用的宽松保护阈值。
DAILY_CALL_LIMIT = int(os.getenv("DAILY_CALL_LIMIT", "100000"))
RATE_LIMIT = int(os.getenv("RATE_LIMIT", "1200"))  # 每分钟外层任务数
TOKEN_EXPIRE_TIME = int(os.getenv("TOKEN_EXPIRE_TIME", "86400"))
USER_TOKEN_EXPIRE = int(os.getenv("USER_TOKEN_EXPIRE", "604800"))

# 自动翻页页数上限（安全阀：收满 total 或遇到空页/短页都会提前结束，不是固定翻这么多页）
MAX_AUTO_PAGINATION_PAGES = int(os.getenv("MAX_AUTO_PAGINATION_PAGES", "10000"))
DEFAULT_PAGE_SIZE = int(os.getenv("DEFAULT_PAGE_SIZE", "100"))
# 自动分页先落临时 JSON 文件，再流式返回，避免全部页长期占用 Python 内存。
AUTO_PAGINATION_SPOOL_DIR = os.getenv(
    "AUTO_PAGINATION_SPOOL_DIR",
    os.path.join(BASE_DIR, "data", "pagination_spool"),
)
MAX_AUTO_PAGINATION_ITEMS = int(os.getenv("MAX_AUTO_PAGINATION_ITEMS", "200000"))
MAX_AUTO_PAGINATION_BYTES = int(
    os.getenv("MAX_AUTO_PAGINATION_BYTES", str(512 * 1024 * 1024))
)
# 重任务并发上限。自动分页默认全局 1 路，避免多个大结果同时占用 CPU/磁盘/网络。
MAX_CONCURRENT_PROXY_TASKS = int(os.getenv("MAX_CONCURRENT_PROXY_TASKS", "4"))
MAX_CONCURRENT_AUTO_PAGINATIONS = int(
    os.getenv("MAX_CONCURRENT_AUTO_PAGINATIONS", "1")
)
TASK_SLOT_WAIT_SECONDS = float(os.getenv("TASK_SLOT_WAIT_SECONDS", "30"))
# 翻页请求间隔（秒）。这是面向领星上游的保护，不是本地用户配额；
# 上游出现间歇性 api_error 时优先保持/增大，不要为了提速压到 0。
AUTO_PAGINATION_INTERVAL = float(os.getenv("AUTO_PAGINATION_INTERVAL", "0.3"))
REQUEST_TIMEOUT = int(os.getenv("REQUEST_TIMEOUT", "60"))

# 网络层异常（SSL/超时/连接断开等偶发问题）自动重试
MAX_NETWORK_RETRIES = int(os.getenv("MAX_NETWORK_RETRIES", "3"))
NETWORK_RETRY_DELAY = float(os.getenv("NETWORK_RETRY_DELAY", "2"))

# 登录态刷新合并窗口（秒）：同一账号/用户在该窗口内已有请求触发过重新登录时，
# 后续并发请求直接复用新登录态重试，避免「各自重登 -> 互相顶号 -> 8003 刷屏」。
REFRESH_COALESCE_WINDOW = float(os.getenv("REFRESH_COALESCE_WINDOW", "60"))

LX_BASE_URL = os.getenv("LX_BASE_URL", "https://gw.lingxingerp.com")
LX_ORIGIN = os.getenv("LX_ORIGIN", "https://huizhixin.lingxing.com")
LX_REFERER = os.getenv("LX_REFERER", "https://huizhixin.lingxing.com/")
LX_ENV_KEY = os.getenv("LX_ENV_KEY", "huizhixin")
LX_VERSION = os.getenv("LX_VERSION", "3.8.9.3.0.121")

# 浏览器/CDP 配置（多用户自动登录）
# ── 按领星账号分配独立 CDP 端口（每个账号一个浏览器进程，可独立释放/重建）──
LX_CDP_PORT = int(os.getenv("LX_CDP_PORT", "18800"))
LX_CDP_HOST = os.getenv("LX_CDP_HOST", "127.0.0.1")
LX_CDP_BIND = os.getenv("LX_CDP_BIND", "127.0.0.1")  # Docker 内访问宿主机浏览器传 0.0.0.0
# 账号独立浏览器端口池
CDP_PORT_BASE = int(os.getenv("CDP_PORT_BASE", "19000"))   # 端口池起始
MAX_ACCOUNT_BROWSERS = int(os.getenv("MAX_ACCOUNT_BROWSERS", "3"))  # 最多同时浏览器数
BROWSER_IDLE_TTL_SECONDS = int(os.getenv("BROWSER_IDLE_TTL_SECONDS", "180"))
BROWSER_REAPER_INTERVAL_SECONDS = int(
    os.getenv("BROWSER_REAPER_INTERVAL_SECONDS", "30")
)
BROWSER_HEADLESS = os.getenv("BROWSER_HEADLESS", "true").lower() == "true"
BROWSER_PROFILE_DIR = os.getenv("BROWSER_PROFILE_DIR", "/app/browser_profiles")
# 浏览器渠道：留空用 playwright 自带 Chromium；本地未安装时可设为 chrome / msedge 使用系统浏览器
BROWSER_CHANNEL = os.getenv("BROWSER_CHANNEL", "")
LOGIN_ACTION_DELAY = float(os.getenv("LOGIN_ACTION_DELAY", "0.8"))
MFA_PAGE_SETTLE_DELAY = float(os.getenv("MFA_PAGE_SETTLE_DELAY", "1.5"))
MFA_SUBMIT_DELAY = float(os.getenv("MFA_SUBMIT_DELAY", "0.8"))
MFA_RESULT_WAIT = float(os.getenv("MFA_RESULT_WAIT", "3"))
LOGIN_CHECK_ACCOUNT_DELAY = float(os.getenv("LOGIN_CHECK_ACCOUNT_DELAY", "2.5"))
VNC_ENABLED = os.getenv("VNC_ENABLED", "false").lower() == "true"
VNC_PORT = int(os.getenv("VNC_PORT", "6080"))
LX_LOGIN_URL = os.getenv("LX_LOGIN_URL", "https://huizhixin.lingxing.com/login")
LX_LISTING_URL = os.getenv("LX_LISTING_URL", "https://huizhixin.lingxing.com/erp/listing")
LX_USER_AGENT = os.getenv("LX_USER_AGENT",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/139.0.0.0 Safari/537.36")

# DeepSeek AI（接口解析）
DEEPSEEK_API_KEY = os.getenv("DEEPSEEK_API_KEY", "")
DEEPSEEK_API_URL = os.getenv("DEEPSEEK_API_URL", "https://api.deepseek.com/chat/completions")
DEEPSEEK_MODEL = os.getenv("DEEPSEEK_MODEL", "deepseek-chat")

# 登录态看门狗（定时检测领星账号 auth-token/cookie 是否有效）
LOGIN_CHECK_ENABLED = os.getenv("LOGIN_CHECK_ENABLED", "true").lower() == "true"
LOGIN_CHECK_INTERVAL = int(os.getenv("LOGIN_CHECK_INTERVAL", "3600"))  # 秒，默认每小时
LOGIN_CHECK_STARTUP_DELAY = int(os.getenv("LOGIN_CHECK_STARTUP_DELAY", "60"))  # 启动后首检延迟（秒）
LOGIN_CHECK_RECOVERY = os.getenv("LOGIN_CHECK_RECOVERY", "true").lower() == "true"  # 失效后自动恢复
# 未配置自动 TOTP 的账号，密码重登通常会卡在 MFA。默认只做 cookie 重捕，
# 然后提示人工打开浏览器，避免定时任务或启动恢复占用浏览器队列。
LOGIN_RECOVERY_SKIP_WITHOUT_TOTP = os.getenv(
    "LOGIN_RECOVERY_SKIP_WITHOUT_TOTP", "true"
).lower() == "true"
LOGIN_CHECK_PROBE_TIMEOUT = int(os.getenv("LOGIN_CHECK_PROBE_TIMEOUT", "15"))  # 单次探测超时（秒）
# 探测接口（任一返回非过期响应即视为登录态有效；多个接口可降低误判）
LOGIN_CHECK_PROBE_URLS = [u.strip() for u in os.getenv(
    "LOGIN_CHECK_PROBE_URLS",
    "https://gw.lingxingerp.com/listing-api/api/product/showOnline,"
    "https://gw.lingxingerp.com/global-tag/global/tag/relation/getRelationTagList"
).split(",") if u.strip()]
# 探测请求体（保持极小，降低业务成本）
LOGIN_CHECK_PROBE_BODY = {"offset": 0, "length": 1}

LOG_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "logs")
os.makedirs(LOG_DIR, exist_ok=True)

LOGIN_PASSWORD_SALT = os.getenv("LOGIN_PASSWORD_SALT", "lingxing-proxy-salt-2026")

# ==================== 企业门户 SSO / 通知 ====================
PORTAL_ENABLED = os.getenv("PORTAL_ENABLED", "true").lower() == "true"
PORTAL_API_BASE_URL = os.getenv("PORTAL_API_BASE_URL", "http://192.168.40.194:6681")
PORTAL_PUBLIC_BASE_URL = os.getenv("PORTAL_PUBLIC_BASE_URL", "http://192.168.40.194:6690")
PORTAL_WEB_URL = os.getenv("PORTAL_WEB_URL", PORTAL_PUBLIC_BASE_URL)
PORTAL_LOGIN_URL = os.getenv(
    "PORTAL_LOGIN_URL", f"{PORTAL_PUBLIC_BASE_URL.rstrip('/')}/login"
)
PORTAL_LOGOUT_URL = os.getenv(
    "PORTAL_LOGOUT_URL", f"{PORTAL_PUBLIC_BASE_URL.rstrip('/')}/logout"
)
PORTAL_JWKS_URL = os.getenv(
    "PORTAL_JWKS_URL",
    f"{PORTAL_API_BASE_URL.rstrip('/')}/api/v1/iam/.well-known/jwks.json",
)
PORTAL_ISSUER = os.getenv("PORTAL_ISSUER", "portal")
PORTAL_AUDIENCE = os.getenv("PORTAL_AUDIENCE", "portal")
PORTAL_JWT_LEEWAY_SECONDS = int(os.getenv("PORTAL_JWT_LEEWAY_SECONDS", "30"))
PORTAL_REMOTE_INTROSPECTION = os.getenv(
    "PORTAL_REMOTE_INTROSPECTION", "true"
).lower() == "true"
PORTAL_ME_CACHE_SECONDS = int(os.getenv("PORTAL_ME_CACHE_SECONDS", "20"))
PORTAL_SSO_CALLBACK_URL = os.getenv("PORTAL_SSO_CALLBACK_URL", "")
PORTAL_TOKEN_COOKIE_NAME = os.getenv("PORTAL_TOKEN_COOKIE_NAME", "lx_portal_token")
PORTAL_STATE_COOKIE_NAME = os.getenv("PORTAL_STATE_COOKIE_NAME", "lx_portal_sso_state")
PORTAL_STATE_MAX_AGE = int(os.getenv("PORTAL_STATE_MAX_AGE", "300"))
PORTAL_COOKIE_SECURE = os.getenv("PORTAL_COOKIE_SECURE", "false").lower() == "true"
PORTAL_SESSION_MAX_AGE = int(os.getenv("PORTAL_SESSION_MAX_AGE", "28800"))
PORTAL_TIMEOUT = float(os.getenv("PORTAL_TIMEOUT", "8"))
