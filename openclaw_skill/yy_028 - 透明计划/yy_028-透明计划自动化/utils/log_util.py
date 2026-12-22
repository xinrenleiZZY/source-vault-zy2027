"""日志工具

三种用法：
1. enable_file_logging()：把运行期间**所有输出**（print 走 stdout、异常栈走 stderr）
   同步写入 logs/run_*.log，控制台照常显示。每个可执行入口启动时调用一次即可，全模块生效。
2. log_info / log_warn / log_error：需要带级别/时间戳的结构化日志时使用，写入同一份日志。
3. update_progress() / write_run_status()：覆盖写 logs/run_status.json（机器可读），
   供打包成 exe 后由外部/GUI 轮询获取最新运行状态（步骤/消息/成功与否/日志路径）。

打包 exe 说明（PyInstaller）：
- frozen 环境下 config.settings.PROJECT_ROOT 自动指向 exe 所在目录，
  日志落 exe 旁 logs/、产物落 exe 旁 data/（不写入临时解包目录）。
"""

import json
import logging
import sys
from datetime import datetime
from pathlib import Path

from config.settings import LOG, LOG_DIR

_installed = False
_default_logger = None
_active_log_file = None
# Tee 安装前的原始控制台流：logger 的控制台 handler 固定用它，避免经 Tee 造成日志重复写文件
_console_out = sys.stdout
_console_err = sys.stderr


def _default_log_path() -> Path:
    """默认日志路径：logs/run_YYYYmmdd_HHMMSS.log（frozen 时 LOG_DIR 已由 settings 指向 exe 旁）"""
    log_dir = Path(LOG_DIR)
    log_dir.mkdir(parents=True, exist_ok=True)
    return log_dir / f"run_{datetime.now().strftime('%Y%m%d_%H%M%S')}.log"


def setup_logger(name: str = "transparency", log_file: str = None) -> logging.Logger:
    """配置并获取日志器（控制台 + 文件），默认与 print Tee 写同一份文件"""
    logger = logging.getLogger(name)
    logger.setLevel(getattr(logging, LOG["level"].upper(), logging.INFO))
    # 本 logger 已自带 handler，禁止向 root 传播，避免 root handler 造成重复输出
    logger.propagate = False

    # 避免重复添加 handler
    if logger.handlers:
        return logger

    # 控制台输出（固定用原始控制台流，不经过 Tee，防止同一行被写两遍）
    console_handler = logging.StreamHandler(_console_out)
    console_handler.setFormatter(logging.Formatter(LOG["format"], datefmt=LOG["datefmt"]))
    logger.addHandler(console_handler)

    # 文件输出（默认与 enable_file_logging 安装的 Tee 使用同一路径）
    if log_file is None:
        log_file = str(_active_log_file or _default_log_path())

    file_handler = logging.FileHandler(log_file, encoding="utf-8")
    file_handler.setFormatter(logging.Formatter(LOG["format"], datefmt=LOG["datefmt"]))
    logger.addHandler(file_handler)
    return logger


def _install_root_handler():
    """把未挂 handler 的原生 logging 接管到日志流。

    项目内多个模块（如 login_logic 各文件）用 logging.getLogger(__name__) 记录，
    但从未挂 handler。root logger 默认级别 WARNING，导致这些 logger.info 被静默丢弃。
    这里给 root 挂一个 handler：既让它们进入日志文件，又统一成标准格式。

    只挂一次；写往 sys.stdout（enable_file_logging 后即 Tee），一次写控制台 + 日志文件。
    """
    root = logging.getLogger()
    if getattr(root, "_ta_installed", False):
        return
    root.setLevel(getattr(logging, LOG["level"].upper(), logging.INFO))
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(logging.Formatter(LOG["format"], datefmt=LOG["datefmt"]))
    root.addHandler(handler)
    root._ta_installed = True


class _Tee:
    """把写往 stdout/stderr 的内容同时写入日志文件（不改变控制台行为）"""

    def __init__(self, stream, log_file: Path):
        self._stream = stream
        self._log_file = log_file

    def write(self, data: str):
        self._stream.write(data)
        # 写入全部原始数据（含单独到达的换行/空行），保证日志行结构与控制台一致
        if data:
            try:
                with open(self._log_file, "a", encoding="utf-8") as f:
                    f.write(data)
            except Exception:
                pass

    def flush(self):
        try:
            self._stream.flush()
        except Exception:
            pass

    def __getattr__(self, name):
        # 兼容 input() 提示等对 stdout/stderr 的其它属性访问
        return getattr(self._stream, name)


def enable_file_logging(log_dir=None) -> str:
    """把 print + 异常栈全部同步写入日志文件，返回日志文件路径

    幂等：多次调用不重复安装；已安装时返回当前生效的日志路径。
    """
    global _installed, _active_log_file
    if _installed:
        return _active_log_file or ""

    if log_dir:
        log_dir = Path(log_dir)
        log_dir.mkdir(parents=True, exist_ok=True)
        log_file = log_dir / f"run_{datetime.now().strftime('%Y%m%d_%H%M%S')}.log"
    else:
        log_file = _default_log_path()

    _active_log_file = log_file
    sys.stdout = _Tee(_console_out, log_file)
    sys.stderr = _Tee(_console_err, log_file)
    _installed = True
    # Tee 装好后再接管原生 logging，使其它模块 logger.* 也进同一份日志
    _install_root_handler()
    return str(log_file)


def get_active_log_file() -> str:
    """返回当前生效的日志文件路径（未启用则空字符串）"""
    return _active_log_file or ""


def write_run_status(status_file=None, **fields) -> str:
    """覆盖写最新运行状态 JSON（默认 logs/run_status.json），供 exe/GUI/外部轮询读取

    Args:
        status_file: 自定义状态文件路径（默认 logs/run_status.json）
        **fields: 状态字段（如 step/msg/ok/total/done）

    Returns:
        状态文件路径
    """
    path = Path(status_file) if status_file else (Path(LOG_DIR) / "run_status.json")
    path.parent.mkdir(parents=True, exist_ok=True)
    data = {"updated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"), **fields}
    if _active_log_file:
        data.setdefault("log_file", str(_active_log_file))
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    return str(path)


def update_progress(step: str = "", msg: str = "", ok: bool = None) -> str:
    """轻量进度状态写点：step 步骤名、msg 说明、ok 成功/失败（None=进行中）"""
    fields = {"step": step, "msg": msg}
    if ok is not None:
        fields["ok"] = bool(ok)
    return write_run_status(**fields)


# 飞书触发上下文：只做审计记录，缺失即跳过，禁止参与业务判断
FEISHU_TRIGGER_KEYS = ("sender", "message", "message_id", "task_id")
FEISHU_MESSAGE_MAX_LEN = 2000


def record_feishu_trigger(args, keys=FEISHU_TRIGGER_KEYS) -> dict:
    """记录飞书触发上下文（发送人/消息原文/消息ID/任务ID），仅用于审计

    - 只读 argparse 命名空间，缺失或空串直接跳过（不补全、不编造发送人）
    - 消息超过 2000 字符截断，尾部标注原长
    - 打印一行 [飞书触发上下文] 到 stderr，经 Tee 同时落到 run 日志
    - 返回值禁止参与业务判断（采集范围/人员/时间等一律不受其影响）
    """
    ctx = {}
    for key in keys:
        value = getattr(args, key, None)
        if value is None or not str(value).strip():
            continue
        ctx[key] = str(value)
    if not ctx:
        return {}
    message = ctx.get("message", "")
    if len(message) > FEISHU_MESSAGE_MAX_LEN:
        ctx["message"] = f"{message[:FEISHU_MESSAGE_MAX_LEN]}…(已截断，原文 {len(message)} 字)"
    # 消息原文可能含换行：转义成字面量，保证日志里是单行、可对齐追踪
    line = " | ".join(f"{key}={value}" for key, value in ctx.items())
    line = line.replace("\r", "").replace("\n", "\\n")
    print(f"[飞书触发上下文] {line}", file=sys.stderr)
    return ctx


def _get_default_logger() -> logging.Logger:
    global _default_logger
    if _default_logger is None:
        _default_logger = setup_logger("transparency")
    return _default_logger


def log_info(msg: str):
    _get_default_logger().info(msg)


def log_warn(msg: str):
    _get_default_logger().warning(msg)


def log_error(msg: str):
    _get_default_logger().error(msg)
