"""通过 Docker Engine Unix Socket 执行容器生命周期操作。"""
from __future__ import annotations

import logging
import os
import re
import socket
from urllib.parse import quote

logger = logging.getLogger("jxspace.docker")

DOCKER_SOCK = os.getenv("DOCKER_SOCK", "/var/run/docker.sock")
PLUGIN_AGENT_URL = os.getenv("JXSPACE_PLUGIN_AGENT_URL", "").strip()
PLUGIN_AGENT_TOKEN = os.getenv("JXSPACE_PLUGIN_AGENT_TOKEN", "").strip()
CONTAINER_NAME_PATTERN = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9_.-]*$")


def docker_available() -> bool:
    if PLUGIN_AGENT_URL:
        from .plugin_agent_client import PluginAgentRuntime

        return PluginAgentRuntime(
            PLUGIN_AGENT_URL,
            PLUGIN_AGENT_TOKEN,
        ).available()
    return os.path.exists(DOCKER_SOCK)


def restart_container(name: str, *, timeout: int = 30) -> dict[str, str]:
    """请求 Docker 重启单个容器，并返回 Engine API 状态行。"""
    if not CONTAINER_NAME_PATTERN.fullmatch(name):
        return {
            "container": name,
            "status": "error",
            "error": "容器名称不合法",
        }
    if PLUGIN_AGENT_URL:
        from .plugin_agent_client import PluginAgentRuntime

        try:
            return PluginAgentRuntime(
                PLUGIN_AGENT_URL,
                PLUGIN_AGENT_TOKEN,
            ).restart_container(name, timeout=timeout)
        except RuntimeError as exc:
            return {
                "container": name,
                "status": "error",
                "error": str(exc),
            }

    sock: socket.socket | None = None
    try:
        sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        sock.settimeout(timeout)
        sock.connect(DOCKER_SOCK)
        request = (
            f"POST /containers/{quote(name, safe='')}/restart?t=10 HTTP/1.1\r\n"
            "Host: docker\r\n"
            "Content-Length: 0\r\n"
            "Connection: close\r\n"
            "\r\n"
        )
        sock.sendall(request.encode("utf-8"))

        status_line = b""
        while b"\r\n" not in status_line:
            chunk = sock.recv(1)
            if not chunk:
                break
            status_line += chunk
        status_text = status_line.decode("utf-8", errors="ignore").strip()
        logger.info("已请求重启容器 %s: %s", name, status_text)
        if not status_text.startswith(("HTTP/1.1 2", "HTTP/1.0 2")):
            return {"container": name, "status": "error", "error": status_text}
        return {"container": name, "status": status_text}
    except OSError as exc:
        logger.error("重启容器 %s 失败: %s", name, exc, exc_info=True)
        return {"container": name, "status": "error", "error": str(exc)}
    finally:
        if sock is not None:
            sock.close()


__all__ = ["DOCKER_SOCK", "docker_available", "restart_container"]
