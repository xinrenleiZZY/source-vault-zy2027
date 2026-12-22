"""执行机器的 IP 与实例信息检测。"""
import socket
from functools import lru_cache

from .config import settings


@lru_cache(maxsize=1)
def get_machine_ip() -> str:
    """获取执行当前进程的机器 IP，支持 MACHINE_IP 环境变量覆盖。"""
    configured = (settings.machine_ip or "").strip()
    if configured:
        return configured[:64]

    # UDP connect 不发送数据，仅用于让系统选择默认出口地址。
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.settimeout(0.3)
            sock.connect(("8.8.8.8", 80))
            address = sock.getsockname()[0]
            if address and not address.startswith("127."):
                return address[:64]
    except OSError:
        pass

    try:
        addresses = socket.gethostbyname_ex(socket.gethostname())[2]
        for address in addresses:
            if address and not address.startswith("127."):
                return address[:64]
    except OSError:
        pass

    try:
        return socket.gethostbyname(socket.gethostname())[:64]
    except OSError:
        return "127.0.0.1"


@lru_cache(maxsize=1)
def get_instance_name() -> str:
    try:
        return socket.gethostname()[:128] or "unknown"
    except OSError:
        return "unknown"
