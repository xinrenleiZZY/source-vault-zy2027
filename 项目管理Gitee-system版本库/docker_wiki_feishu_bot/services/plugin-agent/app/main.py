"""唯一持有 Docker Socket 的受控插件部署节点。"""
from __future__ import annotations

import hmac
import json
import logging
import os
import re
import socket
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Annotated, Any

from fastapi import Depends, FastAPI, Header, HTTPException

PLUGIN_ID_PATTERN = re.compile(r"^[a-z][a-z0-9]*(?:-[a-z0-9]+)*$")
RELEASE_ID_PATTERN = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9_.-]{0,80}$")
CONTAINER_NAME_PATTERN = re.compile(r"^jxspace-plugin-[a-z0-9-]+$")
CONTAINER_ID_PATTERN = re.compile(r"^[a-f0-9]{12,64}$")
VOLUME_NAME_PATTERN = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9_.-]{1,127}$")
IMAGE_ID_PATTERN = re.compile(r"^sha256:[a-f0-9]{64}$")
BUILD_LOGGER = logging.getLogger("uvicorn.error")
WEB_REBUILD_LOCK = threading.Lock()

AGENT_TOKEN = os.getenv("JXSPACE_PLUGIN_AGENT_TOKEN", "").strip()
SOURCE_ROOT = Path(
    os.getenv("JXSPACE_MODULE_SOURCE_ROOT", "/app/project/services")
).resolve()
WEB_SOURCE_ROOT = Path(
    os.getenv(
        "JXSPACE_WEB_SOURCE_ROOT",
        str(SOURCE_ROOT.parent / "jxspace-web"),
    )
).resolve()
DOCKER_NETWORK = os.getenv(
    "JXSPACE_DOCKER_NETWORK", "docker_wiki_feishu_bot_default"
)
RESTART_ALLOWLIST = {
    item.strip()
    for item in os.getenv("JXSPACE_AGENT_RESTART_ALLOWLIST", "").split(",")
    if item.strip()
}

app = FastAPI(title="JXSpace Plugin Agent", version="1.0.0")


def require_agent_token(
    token: Annotated[str | None, Header(alias="X-Plugin-Agent-Token")] = None,
) -> None:
    if not AGENT_TOKEN:
        raise HTTPException(
            status_code=503,
            detail="JXSPACE_PLUGIN_AGENT_TOKEN 尚未配置",
        )
    if not token or not hmac.compare_digest(token, AGENT_TOKEN):
        raise HTTPException(status_code=401, detail="插件部署节点认证失败")


def docker_client():
    import docker

    return docker.from_env()


def validate_identifier(value: str, pattern: re.Pattern[str], label: str) -> str:
    if not pattern.fullmatch(value):
        raise HTTPException(status_code=400, detail=f"{label} 不合法")
    return value


def source_directory(plugin_id: str) -> Path:
    validate_identifier(plugin_id, PLUGIN_ID_PATTERN, "plugin_id")
    source = (SOURCE_ROOT / f"{plugin_id}-service").resolve()
    if source.parent != SOURCE_ROOT or not source.is_dir():
        raise HTTPException(status_code=404, detail="插件源码目录不存在")
    manifest_path = source / "module.json"
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise HTTPException(status_code=400, detail="module.json 无效") from exc
    if manifest.get("id") != plugin_id:
        raise HTTPException(status_code=400, detail="module.json 标识与目录不一致")
    return source


def configured_image_ref(plugin_id: str, release_id: str) -> str:
    validate_identifier(plugin_id, PLUGIN_ID_PATTERN, "plugin_id")
    validate_identifier(release_id, RELEASE_ID_PATTERN, "release_id")
    return f"jxspace-plugin-{plugin_id}:{release_id}"


@app.get("/health")
def health() -> dict[str, Any]:
    return {
        "status": "ok" if AGENT_TOKEN else "unconfigured",
        "source_mounted": SOURCE_ROOT.is_dir(),
        "web_source_mounted": WEB_SOURCE_ROOT.is_dir(),
    }


def _compose_project(client: Any) -> str:
    configured = os.getenv("JXSPACE_COMPOSE_PROJECT", "").strip()
    if configured:
        return configured
    try:
        current = client.containers.get(socket.gethostname())
        return str(
            current.labels.get("com.docker.compose.project") or ""
        ).strip()
    except Exception:  # noqa: BLE001
        return ""


def _log_build_line(plugin_id: str, release_id: str, line: str) -> None:
    clean = re.sub(r"\x1b\[[0-9;]*m", "", line).strip()
    if clean:
        BUILD_LOGGER.info(
            "[plugin-build plugin=%s release=%s] %s",
            plugin_id,
            release_id,
            clean,
        )


def _normalize_image_ref(value: str) -> str:
    image_ref = value.strip()
    tail = image_ref.rsplit("/", 1)[-1]
    return image_ref if ":" in tail else f"{image_ref}:latest"


def _web_container_payload(
    attrs: dict[str, Any],
    *,
    image_ref: str,
    image_id: str,
    old_container_id: str,
) -> dict[str, Any]:
    config = dict(attrs.get("Config") or {})
    labels = dict(config.get("Labels") or {})
    if "com.docker.compose.image" in labels:
        labels["com.docker.compose.image"] = image_id
    payload: dict[str, Any] = {
        "Image": image_ref,
        "Labels": labels,
        "HostConfig": dict(attrs.get("HostConfig") or {}),
    }
    for key in (
        "User",
        "Env",
        "Cmd",
        "Entrypoint",
        "WorkingDir",
        "ExposedPorts",
        "StopSignal",
        "Healthcheck",
        "Tty",
        "OpenStdin",
        "StdinOnce",
    ):
        value = config.get(key)
        if value not in (None, [], {}):
            payload[key] = value

    networks = dict((attrs.get("NetworkSettings") or {}).get("Networks") or {})
    endpoints: dict[str, Any] = {}
    for name, network in networks.items():
        aliases = [
            alias
            for alias in (network.get("Aliases") or [])
            if alias and alias != old_container_id[:12]
        ]
        if "jxspace-web" not in aliases:
            aliases.append("jxspace-web")
        endpoints[name] = {"Aliases": list(dict.fromkeys(aliases))}
    if endpoints:
        payload["NetworkingConfig"] = {"EndpointsConfig": endpoints}
    return payload


def _wait_for_web_ready(*, timeout: int = 90) -> None:
    deadline = time.monotonic() + timeout
    last_error = ""
    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(
                "http://jxspace-web:3000/login",
                timeout=3,
            ) as response:
                if response.status < 500:
                    return
        except urllib.error.HTTPError as exc:
            if exc.code < 500:
                return
            last_error = f"HTTP {exc.code}"
        except Exception as exc:  # noqa: BLE001
            last_error = str(exc)
        time.sleep(1)
    raise RuntimeError(
        f"新 jxspace-web 未在 {timeout} 秒内就绪: {last_error}"
    )


@app.get(
    "/system-logs",
    dependencies=[Depends(require_agent_token)],
)
def system_logs(tail: int = 250) -> dict[str, Any]:
    """只读返回当前 Compose 项目的容器标准输出。"""
    safe_tail = max(1, min(int(tail), 500))
    client = docker_client()
    project = _compose_project(client)
    filters = (
        {"label": [f"com.docker.compose.project={project}"]}
        if project
        else {}
    )
    containers = client.containers.list(all=True, filters=filters)
    seen_ids = {container.id for container in containers}
    for plugin_container in client.containers.list(
        all=True,
        filters={"name": ["jxspace-plugin-"]},
    ):
        if plugin_container.id not in seen_ids:
            containers.append(plugin_container)
            seen_ids.add(plugin_container.id)
    payload: list[dict[str, str]] = []
    for container in sorted(containers, key=lambda item: item.name):
        if container.status not in {"running", "restarting"}:
            continue
        container.reload()
        error = ""
        try:
            logs = container.logs(
                timestamps=True,
                tail=safe_tail,
            ).decode("utf-8", errors="replace")
        except Exception as exc:  # noqa: BLE001
            logs = ""
            error = str(exc)
        config = container.attrs.get("Config") if container.attrs else {}
        image = str((config or {}).get("Image") or "")
        payload.append(
            {
                "name": container.name,
                "service": str(
                    container.labels.get("com.docker.compose.service")
                    or container.name
                ),
                "status": container.status,
                "image": image,
                "logs": logs,
                "error": error,
            }
        )
    return {
        "project": project,
        "containers": payload,
    }


@app.post("/build", dependencies=[Depends(require_agent_token)])
def build(payload: dict[str, Any]) -> dict[str, str]:
    plugin_id = str(payload.get("plugin_id") or "")
    release_id = str(payload.get("release_id") or "")
    expected_ref = configured_image_ref(plugin_id, release_id)
    image_ref = str(payload.get("image_ref") or "")
    if image_ref != expected_ref:
        raise HTTPException(status_code=400, detail="镜像标签与发布标识不匹配")
    source = source_directory(plugin_id)
    _log_build_line(plugin_id, release_id, "开始构建镜像")
    try:
        image, build_logs = docker_client().images.build(
            path=str(source),
            tag=image_ref,
            rm=True,
            labels={
                "jxspace.plugin.id": plugin_id,
                "jxspace.release.id": release_id,
            },
        )
        for chunk in build_logs:
            if isinstance(chunk, dict) and chunk.get("error"):
                error = str(chunk["error"])
                _log_build_line(plugin_id, release_id, f"构建失败：{error}")
                raise RuntimeError(error)
            if isinstance(chunk, dict):
                stream = str(chunk.get("stream") or "")
                for line in stream.splitlines():
                    _log_build_line(plugin_id, release_id, line)
    except Exception as exc:  # noqa: BLE001
        _log_build_line(plugin_id, release_id, f"异常终止：{exc}")
        raise HTTPException(status_code=500, detail=f"插件镜像构建失败: {exc}") from exc
    _log_build_line(plugin_id, release_id, f"构建完成 image={image.id}")
    return {"image_ref": image_ref, "image_id": image.id}


@app.post(
    "/web/rebuild",
    dependencies=[Depends(require_agent_token)],
)
def rebuild_web() -> dict[str, str]:
    """构建新前端镜像，健康后替换当前 jxspace-web 容器。"""
    if not WEB_SOURCE_ROOT.is_dir():
        raise HTTPException(
            status_code=503,
            detail="jxspace-web 源码目录未挂载",
        )
    if not WEB_REBUILD_LOCK.acquire(blocking=False):
        raise HTTPException(status_code=409, detail="jxspace-web 正在重建中")

    original_name = "jxspace-web"
    old_container = None
    new_container = None
    renamed = False
    stopped = False
    was_running = False
    try:
        client = docker_client()
        try:
            old_container = client.containers.get(original_name)
        except Exception as exc:  # noqa: BLE001
            raise HTTPException(
                status_code=404,
                detail=f"找不到 jxspace-web 容器: {exc}",
            ) from exc
        old_container.reload()
        was_running = old_container.status == "running"
        config = dict(old_container.attrs.get("Config") or {})
        image_ref = _normalize_image_ref(
            str(config.get("Image") or "docker_wiki_feishu_bot-jxspace-web")
        )
        old_image_id = str(old_container.image.id or "")
        BUILD_LOGGER.info(
            "[web-build] 开始构建 jxspace-web image=%s",
            image_ref,
        )
        try:
            image, build_logs = client.images.build(
                path=str(WEB_SOURCE_ROOT),
                tag=image_ref,
                rm=True,
                labels={"jxspace.component": "jxspace-web"},
            )
            for chunk in build_logs:
                if isinstance(chunk, dict) and chunk.get("error"):
                    error = str(chunk["error"])
                    BUILD_LOGGER.error("[web-build] 构建失败：%s", error)
                    raise RuntimeError(error)
                if isinstance(chunk, dict):
                    for line in str(chunk.get("stream") or "").splitlines():
                        clean = re.sub(r"\x1b\[[0-9;]*m", "", line).strip()
                        if clean:
                            BUILD_LOGGER.info("[web-build] %s", clean)
        except Exception as exc:  # noqa: BLE001
            BUILD_LOGGER.error("[web-build] 构建异常：%s", exc)
            raise HTTPException(
                status_code=500,
                detail=f"jxspace-web 镜像构建失败: {exc}",
            ) from exc

        backup_name = f"{original_name}-rebuild-old-{old_container.id[:8]}"
        if was_running:
            old_container.stop(timeout=15)
            stopped = True
        old_container.rename(backup_name)
        renamed = True
        payload = _web_container_payload(
            old_container.attrs,
            image_ref=image_ref,
            image_id=str(image.id or ""),
            old_container_id=old_container.id,
        )
        try:
            created = client.api.create_container_from_config(
                payload,
                name=original_name,
            )
            new_container = client.containers.get(created["Id"])
            new_container.start()
            _wait_for_web_ready()
        except Exception as exc:  # noqa: BLE001
            BUILD_LOGGER.error(
                "[web-build] 启动新容器失败，恢复旧容器：%s",
                exc,
            )
            if new_container is not None:
                try:
                    new_container.remove(force=True)
                except Exception:  # noqa: BLE001
                    pass
                new_container = None
            if renamed and old_container is not None:
                old_container.rename(original_name)
                renamed = False
            if stopped and old_container is not None:
                old_container.start()
                stopped = False
            raise HTTPException(
                status_code=500,
                detail=f"jxspace-web 新容器启动失败，已恢复旧容器: {exc}",
            ) from exc

        try:
            old_container.remove(force=True)
        except Exception:  # noqa: BLE001
            BUILD_LOGGER.warning(
                "[web-build] 旧容器清理失败，可稍后人工清理"
            )
        BUILD_LOGGER.info(
            "[web-build] 完成 container=%s image=%s",
            new_container.id[:12],
            image.id,
        )
        return {
            "ok": "true",
            "container_id": new_container.id,
            "container_name": new_container.name,
            "image_ref": image_ref,
            "image_id": str(image.id or ""),
            "previous_image_id": old_image_id,
        }
    finally:
        if (
            new_container is None
            and old_container is not None
            and (renamed or stopped)
        ):
            try:
                if renamed:
                    old_container.rename(original_name)
                if stopped and was_running:
                    old_container.start()
            except Exception:  # noqa: BLE001
                BUILD_LOGGER.exception("[web-build] 退出恢复旧容器失败")
        WEB_REBUILD_LOCK.release()


@app.post("/containers", dependencies=[Depends(require_agent_token)])
def create_container(payload: dict[str, Any]) -> dict[str, str]:
    import docker

    plugin_id = str(payload.get("plugin_id") or "")
    release_id = str(payload.get("release_id") or "")
    expected_tag = configured_image_ref(plugin_id, release_id)
    name = validate_identifier(
        str(payload.get("name") or ""),
        CONTAINER_NAME_PATTERN,
        "容器名称",
    )
    if not name.startswith(f"jxspace-plugin-{plugin_id}-"):
        raise HTTPException(status_code=400, detail="容器名称不属于该插件")
    image_ref = str(payload.get("image_ref") or "")
    if image_ref != expected_tag and not IMAGE_ID_PATTERN.fullmatch(image_ref):
        raise HTTPException(status_code=400, detail="镜像引用不合法")
    raw_environment = payload.get("environment") or {}
    if not isinstance(raw_environment, dict):
        raise HTTPException(status_code=400, detail="environment 必须为对象")
    environment = {
        str(key): str(value)
        for key, value in raw_environment.items()
        if str(key).strip()
    }
    raw_volumes = payload.get("volumes") or {}
    if not isinstance(raw_volumes, dict):
        raise HTTPException(status_code=400, detail="volumes 必须为对象")
    volumes: dict[str, dict[str, str]] = {}
    client = docker_client()
    for volume_name, mount in raw_volumes.items():
        volume_name = validate_identifier(
            str(volume_name), VOLUME_NAME_PATTERN, "卷名称"
        )
        if not isinstance(mount, dict):
            raise HTTPException(status_code=400, detail="卷挂载配置不合法")
        bind = str(mount.get("bind") or "")
        if not bind.startswith("/"):
            raise HTTPException(status_code=400, detail="容器挂载路径必须为绝对路径")
        volumes[volume_name] = {
            "bind": bind,
            "mode": str(mount.get("mode") or "rw"),
        }
        try:
            client.volumes.create(
                name=volume_name,
                labels={
                    "jxspace.plugin.id": plugin_id,
                    "jxspace.release.id": release_id,
                },
            )
        except docker.errors.APIError:
            client.volumes.get(volume_name)
    try:
        container = client.containers.run(
            image_ref,
            name=name,
            detach=True,
            network=DOCKER_NETWORK,
            restart_policy={"Name": "unless-stopped"},
            environment=environment,
            volumes=volumes,
            labels={
                "jxspace.managed": "true",
                "jxspace.plugin.id": plugin_id,
                "jxspace.release.id": release_id,
            },
        )
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=f"候选容器启动失败: {exc}") from exc
    return {"container_id": container.id, "name": container.name}


def find_container(container_id: str):
    import docker

    validate_identifier(
        container_id, CONTAINER_ID_PATTERN, "container_id"
    )
    try:
        return docker_client().containers.get(container_id)
    except docker.errors.NotFound as exc:
        raise HTTPException(status_code=404, detail="容器不存在") from exc


@app.get(
    "/containers/{container_id}/status",
    dependencies=[Depends(require_agent_token)],
)
def container_status(container_id: str) -> dict[str, str]:
    try:
        container = find_container(container_id)
        container.reload()
        return {"status": container.status}
    except HTTPException as exc:
        if exc.status_code == 404:
            return {"status": "missing"}
        raise


@app.get(
    "/containers/{container_id}/logs",
    dependencies=[Depends(require_agent_token)],
)
def container_logs(container_id: str) -> dict[str, str]:
    try:
        container = find_container(container_id)
        return {
            "logs": container.logs(tail=100).decode(
                "utf-8", errors="replace"
            )
        }
    except HTTPException as exc:
        if exc.status_code == 404:
            return {"logs": ""}
        raise


@app.delete(
    "/containers/{container_id}",
    dependencies=[Depends(require_agent_token)],
)
def remove_container(container_id: str, stop: bool = True) -> dict[str, bool]:
    try:
        container = find_container(container_id)
    except HTTPException as exc:
        if exc.status_code == 404:
            return {"removed": False}
        raise
    try:
        if stop:
            container.stop(timeout=10)
    finally:
        container.remove()
    return {"removed": True}


@app.post(
    "/restart/{container_name}",
    dependencies=[Depends(require_agent_token)],
)
def restart_container(container_name: str, timeout: int = 30) -> dict[str, str]:
    import docker

    validate_identifier(
        container_name,
        re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9_.-]*$"),
        "容器名称",
    )
    if container_name not in RESTART_ALLOWLIST:
        raise HTTPException(status_code=403, detail="容器不在重启白名单内")
    try:
        container = docker_client().containers.get(container_name)
        container.restart(timeout=timeout)
    except docker.errors.NotFound as exc:
        raise HTTPException(status_code=404, detail="容器不存在") from exc
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=f"容器重启失败: {exc}") from exc
    return {"container": container_name, "status": "restarted"}
