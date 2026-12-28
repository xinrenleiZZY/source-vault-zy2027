"""版本化插件的候选发布、健康切换、回滚和退役。

发布器只改变活动版本指针，不把可变容器名当作版本标识。旧版本在新版本通过
检查前保持运行，旧镜像在切换后继续保留用于回滚。
"""
from __future__ import annotations

import json
import logging
import os
import re
import shutil
import threading
import time
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Protocol

from .catalog import (
    BUILTIN_BY_ID,
    MODULE_ID_PATTERN,
    get_catalog_module,
    mutate_registry_document,
    read_registry_document,
    validate_external_manifest,
)
from .http import ModuleClient
from .plugin_intake import read_source_metadata
from .system_maintenance import set_maintenance

logger = logging.getLogger("jxspace.plugin.releases")

DEFAULT_SOURCE_ROOT = Path(
    os.getenv("JXSPACE_MODULE_SOURCE_ROOT", "/app/project/services")
)
DEFAULT_DOCKER_NETWORK = os.getenv(
    "JXSPACE_DOCKER_NETWORK", "docker_wiki_feishu_bot_default"
)
DEFAULT_START_TIMEOUT = int(os.getenv("JXSPACE_MODULE_START_TIMEOUT", "90"))
DEFAULT_DRAIN_SECONDS = int(os.getenv("JXSPACE_PLUGIN_DRAIN_SECONDS", "300"))
MODULE_ADMIN_TOKEN = os.getenv("JXSPACE_MODULE_ADMIN_TOKEN", "").strip()


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _timestamp(value: Any) -> float:
    if not value:
        return 0.0
    try:
        return datetime.fromisoformat(str(value)).timestamp()
    except (TypeError, ValueError):
        return 0.0


@dataclass(frozen=True)
class BuiltArtifact:
    image_ref: str
    image_id: str


@dataclass(frozen=True)
class RuntimeContainer:
    container_id: str
    name: str


class PluginRuntime(Protocol):
    """发布器需要的最小容器运行时边界，便于替换和故障注入测试。"""

    def build_image(
        self,
        *,
        source: Path,
        image_ref: str,
        plugin_id: str,
        release_id: str,
    ) -> BuiltArtifact: ...

    def run_container(
        self,
        *,
        name: str,
        image_ref: str,
        plugin_id: str,
        release_id: str,
        environment: dict[str, str],
        volumes: dict[str, dict[str, str]],
    ) -> RuntimeContainer: ...

    def container_status(self, container_id: str) -> str: ...

    def container_logs(self, container_id: str) -> str: ...

    def stop_and_remove(self, container_id: str) -> bool: ...

    def remove_container(self, container_id: str) -> bool: ...

    def check_health(
        self,
        *,
        base_url: str,
        token: str,
        timeout: float = 3.0,
    ) -> dict[str, Any]: ...


class DockerPluginRuntime:
    """通过 Docker Engine 执行版本化插件容器。"""

    def __init__(self, network: str = DEFAULT_DOCKER_NETWORK) -> None:
        self.network = network

    @staticmethod
    def _client() -> Any:
        import docker

        return docker.from_env()

    def build_image(
        self,
        *,
        source: Path,
        image_ref: str,
        plugin_id: str,
        release_id: str,
    ) -> BuiltArtifact:
        image, build_logs = self._client().images.build(
            path=str(source),
            tag=image_ref,
            rm=True,
            labels={
                "jxspace.plugin.id": plugin_id,
                "jxspace.release.id": release_id,
            },
        )
        # 消费构建日志，确保 Docker SDK 完整执行构建流。
        for chunk in build_logs:
            if isinstance(chunk, dict) and chunk.get("error"):
                raise RuntimeError(str(chunk["error"]))
        return BuiltArtifact(image_ref=image_ref, image_id=image.id)

    def run_container(
        self,
        *,
        name: str,
        image_ref: str,
        plugin_id: str,
        release_id: str,
        environment: dict[str, str],
        volumes: dict[str, dict[str, str]],
    ) -> RuntimeContainer:
        import docker

        client = self._client()
        for volume_name in volumes:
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
        container = client.containers.run(
            image_ref,
            name=name,
            detach=True,
            network=self.network,
            restart_policy={"Name": "unless-stopped"},
            environment=environment,
            volumes=volumes,
            labels={
                "jxspace.managed": "true",
                "jxspace.plugin.id": plugin_id,
                "jxspace.release.id": release_id,
            },
        )
        return RuntimeContainer(container_id=container.id, name=container.name)

    def container_status(self, container_id: str) -> str:
        import docker

        try:
            container = self._client().containers.get(container_id)
            container.reload()
            return container.status
        except docker.errors.NotFound:
            return "missing"

    def container_logs(self, container_id: str) -> str:
        import docker

        try:
            container = self._client().containers.get(container_id)
            return container.logs(tail=100).decode("utf-8", errors="replace")
        except docker.errors.NotFound:
            return ""

    def stop_and_remove(self, container_id: str) -> bool:
        import docker

        try:
            container = self._client().containers.get(container_id)
        except docker.errors.NotFound:
            return False
        try:
            container.stop(timeout=10)
        finally:
            container.remove()
        return True

    def remove_container(self, container_id: str) -> bool:
        import docker

        try:
            container = self._client().containers.get(container_id)
        except docker.errors.NotFound:
            return False
        container.remove()
        return True

    def check_health(
        self,
        *,
        base_url: str,
        token: str,
        timeout: float = 3.0,
    ) -> dict[str, Any]:
        return ModuleClient(
            name="插件候选版本",
            base_url=base_url,
            token=token,
            timeout=timeout,
        ).get("/health")


class PluginReleaseService:
    """管理插件不可变版本及活动指针。

    该服务是当前单实例 jxspace-api 的发布内核。所有发布操作使用线程锁串行化；
    同一插件出现并发升级请求时，后一个请求等待前一次切换结束。
    """

    def __init__(
        self,
        runtime: PluginRuntime | None = None,
        *,
        source_root: Path | None = None,
        frontend_app_root: Path | None = None,
        release_asset_root: Path | None = None,
        start_timeout: int = DEFAULT_START_TIMEOUT,
        drain_seconds: int = DEFAULT_DRAIN_SECONDS,
        clock=time.time,
        sleeper=time.sleep,
    ) -> None:
        self.runtime = runtime or DockerPluginRuntime()
        self.source_root = Path(source_root or DEFAULT_SOURCE_ROOT)
        project_root = os.getenv("JXSPACE_PROJECT_DIR", "").strip()
        if frontend_app_root is not None:
            self.frontend_app_root = Path(frontend_app_root)
        elif project_root:
            self.frontend_app_root = (
                Path(project_root) / "jxspace-web" / "src" / "app"
            )
        else:
            self.frontend_app_root = (
                self.source_root.parent / "jxspace-web" / "src" / "app"
            )
        self.release_asset_root = Path(
            release_asset_root
            or (
                (
                    Path(project_root)
                    if project_root
                    else self.source_root.parent
                )
                / "jxspace-framework"
                / "plugin-release-assets"
            )
        )
        self.start_timeout = start_timeout
        self.drain_seconds = drain_seconds
        self._clock = clock
        self._sleep = sleeper
        self._lock = threading.RLock()

    def list_source_modules(self) -> list[dict[str, Any]]:
        """扫描源码插件，不启动容器。"""
        modules: list[dict[str, Any]] = []
        if not self.source_root.exists():
            return modules
        document = read_registry_document()
        for source in sorted(self.source_root.iterdir()):
            if (
                not source.is_dir()
                or source.name.startswith("_")
                or not source.name.endswith("-service")
            ):
                continue
            try:
                raw = json.loads((source / "module.json").read_text(encoding="utf-8"))
                plugin_id = str(raw.get("id") or "").strip()
                if plugin_id in BUILTIN_BY_ID:
                    continue
                manifest = self._manifest(source)
            except ValueError as exc:
                modules.append(
                    {"id": source.name, "source": str(source), "error": str(exc)}
                )
                continue
            releases = document.get("releases", {}).get(plugin_id, [])
            active_id = document.get("active_releases", {}).get(plugin_id)
            active = next(
                (
                    item
                    for item in releases
                    if item.get("release_id") == active_id
                ),
                None,
            )
            container_status = "not_created"
            if active and active.get("container_id"):
                try:
                    container_status = self.runtime.container_status(
                        str(active["container_id"])
                    )
                except Exception:  # noqa: BLE001
                    container_status = "unavailable"
            modules.append(
                {
                    "id": plugin_id,
                    "name": manifest.get("name"),
                    "department": manifest.get("department"),
                    "description": manifest.get("description") or "",
                    "icon": str(
                        manifest.get("icon")
                        or (
                            (manifest.get("pages") or [{}])[0].get("icon")
                            if manifest.get("pages")
                            else ""
                        )
                        or "🧩"
                    ),
                    "category": manifest.get("category")
                    or manifest.get("department"),
                    "tags": manifest.get("tags")
                    or manifest.get("keywords")
                    or [],
                    "author": manifest.get("author") or "",
                    "homepage": manifest.get("homepage") or "",
                    "owner": manifest.get("owner") or "",
                    "created_by": manifest.get("created_by") or {},
                    "updated_by": manifest.get("updated_by") or {},
                    "updated_at": manifest.get("updated_at") or "",
                    "version": manifest.get("version"),
                    "plugin_type": manifest.get("plugin_type") or "service",
                    "permission": str(manifest.get("permission") or ""),
                    "ui_mode": str((manifest.get("ui") or {}).get("mode") or "platform"),
                    "page_path": str(
                        (manifest.get("pages") or [{}])[0].get("path")
                        or f"/functions/{plugin_id}"
                    ),
                    "source": str(source),
                    "container": active.get("container_name") if active else "",
                    "container_status": container_status,
                    "registered": bool(get_catalog_module(plugin_id)),
                    "active_release_id": active_id,
                    "release_count": len(releases),
                    "source_metadata": read_source_metadata(plugin_id),
                }
            )
        return modules

    def get_releases(self, plugin_id: str) -> dict[str, Any]:
        self._validate_plugin_id(plugin_id)
        document = read_registry_document()
        releases = [
            self._public_release(item)
            for item in document.get("releases", {}).get(plugin_id, [])
        ]
        return {
            "plugin_id": plugin_id,
            "active_release_id": document.get("active_releases", {}).get(plugin_id),
            "releases": releases,
        }

    def install_source_module(
        self,
        plugin_id: str,
        *,
        actor: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """构建并启用一个候选版本，失败时保持原活动版本不变。"""
        with self._lock:
            source = self._source_dir(plugin_id)
            manifest = self._manifest(source)
            manifest = self._record_ownership(
                source=source,
                manifest=manifest,
                actor=actor,
            )
            version = str(manifest.get("version") or "1.0.0")
            release_id = self._new_release_id(version)
            image_ref = f"jxspace-plugin-{plugin_id}:{release_id}"
            container_name = self._container_name(plugin_id, release_id)
            port = int(manifest.get("container_port") or 8000)
            if not 1 <= port <= 65535:
                raise ValueError("container_port 不合法")
            service_url = f"http://{container_name}:{port}"
            normalized = validate_external_manifest(
                {
                    **manifest,
                    "service_url": service_url,
                    "token_env": str(
                        manifest.get("token_env")
                        or f"{plugin_id.upper().replace('-', '_')}_SERVICE_TOKEN"
                    ),
                    "ui": manifest.get("ui") or {"mode": "platform"},
                },
                allow_managed_service=True,
            )
            record = {
                "release_id": release_id,
                "plugin_id": plugin_id,
                "version": version,
                "status": "building",
                "image_ref": image_ref,
                "image_id": "",
                "container_id": "",
                "container_name": container_name,
                "service_url": service_url,
                "manifest": normalized,
                "source_manifest": {
                    key: manifest[key]
                    for key in (
                        "id",
                        "name",
                        "version",
                        "api_version",
                        "container_port",
                        "token_env",
                        "env",
                        "database",
                    )
                    if key in manifest
                },
                "database_mode": "",
                "source": str(source),
                "created_at": _utc_now(),
                "activated_at": "",
                "superseded_at": "",
                "retired_at": "",
                "error": "",
                "created_by": manifest.get("created_by") or {},
                "published_by": actor or {},
                "published_at": _utc_now(),
                "last_action": {
                    "type": "publish",
                    "by": actor or {},
                    "at": _utc_now(),
                },
            }
            self._append_release(record)
            container_id = ""
            old_active = self._active_release_id(plugin_id)
            try:
                artifact = self.runtime.build_image(
                    source=source,
                    image_ref=image_ref,
                    plugin_id=plugin_id,
                    release_id=release_id,
                )
                database_url, database_mode, database_warning = self._module_database(
                    manifest
                )
                self._update_release(
                    plugin_id,
                    release_id,
                    database_mode=database_mode,
                )
                environment = self._runtime_environment(manifest, database_url)
                volumes = self._volumes(manifest, database_mode)
                container = self.runtime.run_container(
                    name=container_name,
                    image_ref=artifact.image_ref,
                    plugin_id=plugin_id,
                    release_id=release_id,
                    environment=environment,
                    volumes=volumes,
                )
                container_id = container.container_id
                self._update_release(
                    plugin_id,
                    release_id,
                    image_id=artifact.image_id,
                    container_id=container_id,
                    container_name=container.name,
                    status="verifying",
                )
                service_url = self._service_url(
                    release_id, plugin_id, manifest, container.name
                )
                normalized = validate_external_manifest(
                    {
                        **manifest,
                        "service_url": service_url,
                        "token_env": normalized["token_env"],
                        "ui": normalized["ui"],
                    },
                    allow_managed_service=True,
                )
                health = self._wait_for_health(
                    manifest=manifest,
                    normalized=normalized,
                    container_id=container_id,
                    service_url=service_url,
                )
                frontend_sync = self._sync_platform_pages(
                    source=source,
                    manifest=manifest,
                    release_id=release_id,
                )
                self._update_release(
                    plugin_id,
                    release_id,
                    frontend_sync=frontend_sync,
                )
                self._activate_release(
                    plugin_id=plugin_id,
                    release_id=release_id,
                    normalized={**normalized, "release_id": release_id, "artifact_digest": artifact.image_id},
                    service_url=service_url,
                )
                self._retire_eligible(plugin_id, preserve=release_id)
                self._schedule_cleanup(plugin_id)
                frontend_rebuild = self._rebuild_platform_frontend(
                    plugin_id=plugin_id,
                    release_id=release_id,
                    frontend_sync=frontend_sync,
                )
                if frontend_rebuild.get("ok"):
                    frontend_sync["rebuild_required"] = False
                    frontend_sync["rebuilt"] = True
                elif frontend_rebuild.get("attempted"):
                    frontend_sync["rebuild_required"] = True
                    frontend_sync["rebuilt"] = False
                self._update_release(
                    plugin_id,
                    release_id,
                    frontend_rebuild=frontend_rebuild,
                )
                return {
                    "ok": True,
                    "module": {
                        **normalized,
                        "release_id": release_id,
                        "artifact_digest": artifact.image_id,
                    },
                    "release_id": release_id,
                    "previous_release_id": old_active,
                    "container_id": container_id,
                    "container_name": container.name,
                    "image": artifact.image_id,
                    "health": health,
                    "database_created": bool(database_url),
                    "database_mode": database_mode,
                    "database_warning": database_warning,
                    "frontend_sync": frontend_sync,
                    "frontend_rebuild": frontend_rebuild,
                }
            except Exception as exc:  # noqa: BLE001
                if container_id:
                    try:
                        self.runtime.remove_container(container_id)
                    except Exception:  # noqa: BLE001
                        logger.exception("清理失败候选容器 %s 时出错", release_id)
                self._update_release(
                    plugin_id,
                    release_id,
                    status="failed",
                    error=f"{type(exc).__name__}: {exc}"[:1000],
                )
                raise RuntimeError(
                    f"插件 {plugin_id} 候选版本 {release_id} 发布失败，"
                    f"原活动版本保持不变: {exc}"
                ) from exc

    def rollback(
        self,
        plugin_id: str,
        release_id: str,
        *,
        actor: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """把活动指针切回已存在的不可变版本。"""
        with self._lock:
            self._validate_plugin_id(plugin_id)
            document = read_registry_document()
            releases = document.get("releases", {}).get(plugin_id, [])
            target = next(
                (item for item in releases if item.get("release_id") == release_id),
                None,
            )
            if not target:
                raise ValueError(f"找不到插件 {plugin_id} 的版本 {release_id}")
            if target.get("status") in {"failed", "building", "verifying"}:
                raise ValueError("失败或未完成的版本不能用于回滚")
            previous = document.get("active_releases", {}).get(plugin_id)
            container_id = str(target.get("container_id") or "")
            healthy = False
            if container_id and self.runtime.container_status(container_id) == "running":
                try:
                    health = self._health_check(target, str(target["service_url"]))
                    healthy = health.get("status") == "ok"
                except Exception:  # noqa: BLE001
                    healthy = False
            if not healthy:
                manifest = self._manifest_from_release(target)
                if not target.get("image_id"):
                    raise ValueError("目标版本没有可用的不可变镜像摘要")
                instance_name = self._container_name(
                    plugin_id, release_id, suffix=uuid.uuid4().hex[:4]
                )
                environment = self._runtime_environment(manifest, "")
                volumes = self._volumes(
                    manifest,
                    str(target.get("database_mode") or "postgres"),
                )
                # 回滚不重建数据库；恢复出的容器继续连接模块已有存储。
                environment = self._runtime_environment_with_existing_database(
                    manifest, environment
                )
                container = self.runtime.run_container(
                    name=instance_name,
                    image_ref=str(target["image_id"]),
                    plugin_id=plugin_id,
                    release_id=release_id,
                    environment=environment,
                    volumes=volumes,
                )
                container_id = container.container_id
                service_url = self._service_url(
                    release_id, plugin_id, manifest, container.name
                )
                normalized = validate_external_manifest(
                    {
                        **manifest,
                        "service_url": service_url,
                        "token_env": manifest.get(
                            "token_env",
                            f"{plugin_id.upper().replace('-', '_')}_SERVICE_TOKEN",
                        ),
                        "ui": manifest.get("ui") or {"mode": "platform"},
                    },
                    allow_managed_service=True,
                )
                try:
                    health = self._wait_for_health(
                        manifest=manifest,
                        normalized=normalized,
                        container_id=container_id,
                        service_url=service_url,
                    )
                except Exception:
                    self.runtime.remove_container(container_id)
                    raise
                self._update_release(
                    plugin_id,
                    release_id,
                    container_id=container_id,
                    container_name=container.name,
                    service_url=service_url,
                    status="verifying",
                    error="",
                )
            else:
                normalized = validate_external_manifest(
                    {
                        **self._manifest_from_release(target),
                        "service_url": target["service_url"],
                        "token_env": target["manifest"].get("token_env"),
                        "ui": target["manifest"].get("ui") or {"mode": "platform"},
                    },
                    allow_managed_service=True,
                )
                service_url = str(target["service_url"])
            frontend_sync = self._restore_frontend_snapshot(target)
            self._activate_release(
                plugin_id=plugin_id,
                release_id=release_id,
                normalized={
                    **normalized,
                    "release_id": release_id,
                    "artifact_digest": target.get("image_id", ""),
                },
                service_url=service_url,
            )
            self._update_release(
                plugin_id,
                release_id,
                rollback_by=actor or {},
                last_action={
                    "type": "rollback",
                    "by": actor or {},
                    "at": _utc_now(),
                },
            )
            self._retire_eligible(plugin_id, preserve=release_id)
            self._schedule_cleanup(plugin_id)
            frontend_rebuild = self._rebuild_platform_frontend(
                plugin_id=plugin_id,
                release_id=release_id,
                frontend_sync=frontend_sync,
            )
            if frontend_rebuild.get("ok"):
                frontend_sync["rebuild_required"] = False
                frontend_sync["rebuilt"] = True
            elif frontend_rebuild.get("attempted"):
                frontend_sync["rebuild_required"] = True
                frontend_sync["rebuilt"] = False
            self._update_release(
                plugin_id,
                release_id,
                frontend_rebuild=frontend_rebuild,
            )
            return {
                "ok": True,
                "plugin_id": plugin_id,
                "release_id": release_id,
                "previous_release_id": previous,
                "restarted": not healthy,
                "health": health,
                "frontend_sync": frontend_sync,
                "frontend_rebuild": frontend_rebuild,
            }

    def uninstall_source_module(
        self,
        plugin_id: str,
        *,
        actor: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """停用并移除当前实例；镜像、版本记录、数据库和卷均保留。"""
        with self._lock:
            self._validate_plugin_id(plugin_id)
            document = read_registry_document()
            active_id = document.get("active_releases", {}).get(plugin_id)
            target = next(
                (
                    item
                    for item in document.get("releases", {}).get(plugin_id, [])
                    if item.get("release_id") == active_id
                ),
                None,
            )
            container_removed = False
            if target and target.get("container_id"):
                container_removed = self.runtime.stop_and_remove(
                    str(target["container_id"])
                )

            def deactivate(registry: dict[str, Any]) -> None:
                registry["modules"] = [
                    item
                    for item in registry.get("modules", [])
                    if item.get("id") != plugin_id
                ]
                registry.get("active_releases", {}).pop(plugin_id, None)
                for release in registry.get("releases", {}).get(plugin_id, []):
                    if release.get("release_id") == active_id:
                        release["status"] = "disabled"
                        release["retired_at"] = _utc_now()
                        release["disabled_by"] = actor or {}
                        release["last_action"] = {
                            "type": "disable",
                            "by": actor or {},
                            "at": _utc_now(),
                        }

            mutate_registry_document(deactivate)
            return {
                "ok": True,
                "plugin_id": plugin_id,
                "previous_release_id": active_id,
                "container_removed": container_removed,
                "database_preserved": True,
                "images_preserved": True,
            }

    def retire_release(
        self,
        plugin_id: str,
        release_id: str,
        *,
        actor: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """显式停止一个非活动版本的容器，保留发布记录和镜像。"""
        with self._lock:
            self._validate_plugin_id(plugin_id)
            document = read_registry_document()
            if document.get("active_releases", {}).get(plugin_id) == release_id:
                raise ValueError("活动版本不能直接退役，请先切换或回滚")
            target = next(
                (
                    item
                    for item in document.get("releases", {}).get(plugin_id, [])
                    if item.get("release_id") == release_id
                ),
                None,
            )
            if not target:
                raise ValueError("发布版本不存在")
            removed = False
            if target.get("container_id"):
                removed = self.runtime.stop_and_remove(
                    str(target["container_id"])
                )
            self._update_release(
                plugin_id,
                release_id,
                status="retired",
                retired_at=_utc_now(),
                container_id="",
                last_action={
                    "type": "retire",
                    "by": actor or {},
                    "at": _utc_now(),
                },
            )
            return {"ok": True, "container_removed": removed}

    def cleanup_releases(self, plugin_id: str) -> dict[str, Any]:
        with self._lock:
            return self._retire_eligible(plugin_id, preserve=None)

    def cleanup_all_releases(self) -> dict[str, Any]:
        """供 API 启动时清理重启前已超过排空宽限期的旧实例。"""
        with self._lock:
            plugin_ids = set(read_registry_document().get("releases", {}).keys())
            retired: dict[str, list[str]] = {}
            for plugin_id in sorted(plugin_ids):
                result = self._retire_eligible(plugin_id, preserve=None)
                if result["retired_releases"]:
                    retired[plugin_id] = result["retired_releases"]
            return {"retired": retired}

    def _schedule_cleanup(self, plugin_id: str) -> None:
        if self.drain_seconds <= 0:
            return

        def cleanup() -> None:
            try:
                self.cleanup_releases(plugin_id)
            except Exception:  # noqa: BLE001
                logger.exception("延迟清理插件 %s 旧实例失败", plugin_id)

        timer = threading.Timer(self.drain_seconds + 1, cleanup)
        timer.daemon = True
        timer.start()

    def _sync_platform_pages(
        self,
        *,
        source: Path,
        manifest: dict[str, Any],
        release_id: str,
    ) -> dict[str, Any]:
        """把 platform 模式的独立页面同步到主站，并保存版本快照。

        只复制插件自己声明的路由目录，不修改 jxspace-web 的导航、布局或权限文件。
        """
        ui = manifest.get("ui") or {}
        if str(ui.get("mode") or "platform") != "platform":
            return {
                "mode": "iframe",
                "required": False,
                "copied": [],
                "changed": [],
                "warnings": [],
                "rebuild_required": False,
            }

        routes = []
        for page in manifest.get("pages") or []:
            route = self._safe_app_route(str(page.get("path") or ""))
            if route and route not in routes:
                routes.append(route)

        copied: list[str] = []
        changed: list[str] = []
        warnings: list[str] = []
        for route in routes:
            source_dir = self._platform_page_source(source, route)
            if source_dir is None:
                warnings.append(
                    f"未找到 {route} 的页面源码，请在插件目录提供 "
                    f"web/{route}/page.tsx"
                )
                continue
            snapshot_dir = self.release_asset_root / release_id / route
            snapshot_changed = self._copy_directory_files(
                source_dir,
                snapshot_dir,
            )
            del snapshot_changed
            target_dir = (
                self.frontend_app_root
                / route
            )
            route_changed = self._copy_directory_files(
                source_dir,
                target_dir,
            )
            copied.append(route)
            if route_changed:
                changed.append(route)

        return {
            "mode": "platform",
            "required": True,
            "copied": copied,
            "changed": changed,
            "warnings": warnings,
            "rebuild_required": bool(copied),
        }

    def _rebuild_platform_frontend(
        self,
        *,
        plugin_id: str,
        release_id: str,
        frontend_sync: dict[str, Any],
    ) -> dict[str, Any]:
        if not frontend_sync.get("rebuild_required"):
            return {
                "attempted": False,
                "ok": True,
                "skipped": True,
                "message": "无需重建 jxspace-web",
            }
        rebuild = getattr(self.runtime, "rebuild_web", None)
        if not callable(rebuild):
            return {
                "attempted": False,
                "ok": False,
                "error": "当前部署节点不支持自动重建 jxspace-web",
            }
        try:
            set_maintenance(
                True,
                message=(
                    f"正在安装 {plugin_id} 并重建 JXSpace 页面，"
                    "请稍候…"
                ),
                reason=f"{plugin_id}:{release_id}",
            )
        except Exception as exc:  # noqa: BLE001
            return {
                "attempted": False,
                "ok": False,
                "error": f"无法进入维护状态: {exc}",
            }
        try:
            result = rebuild()
            return {
                "attempted": True,
                "ok": True,
                "message": "jxspace-web 已自动重建并切换",
                "result": result,
            }
        except Exception as exc:  # noqa: BLE001
            logger.exception(
                "自动重建 jxspace-web 失败，旧容器保持不变"
            )
            return {
                "attempted": True,
                "ok": False,
                "error": str(exc)[:1000],
            }
        finally:
            try:
                set_maintenance(False)
            except Exception:  # noqa: BLE001
                logger.exception("解除系统维护状态失败")

    def _restore_frontend_snapshot(
        self,
        release: dict[str, Any],
    ) -> dict[str, Any]:
        sync = release.get("frontend_sync") or {}
        copied = list(sync.get("copied") or [])
        if not copied:
            return {
                "mode": sync.get("mode", "unknown"),
                "required": False,
                "copied": [],
                "changed": [],
                "warnings": [],
                "rebuild_required": False,
            }

        changed: list[str] = []
        warnings: list[str] = []
        release_id = str(release.get("release_id") or "")
        for route in copied:
            snapshot = self.release_asset_root / release_id / route
            if not snapshot.is_dir():
                warnings.append(f"版本快照缺少页面目录 {route}")
                continue
            target = self.frontend_app_root / route
            if self._copy_directory_files(snapshot, target):
                changed.append(route)
        return {
            "mode": "platform",
            "required": True,
            "copied": copied,
            "changed": changed,
            "warnings": warnings,
            "rebuild_required": bool(copied),
        }

    @staticmethod
    def _safe_app_route(route: str) -> str:
        clean = route.strip()
        if clean in {"", "/"} or not clean.startswith("/"):
            return ""
        parts = [part for part in clean.strip("/").split("/") if part]
        if not parts or any(part in {".", ".."} for part in parts):
            raise ValueError(f"平台页面路由不合法: {route}")
        if any(not re.fullmatch(r"[A-Za-z0-9._-]+", part) for part in parts):
            raise ValueError(f"平台页面路由包含不支持字符: {route}")
        return "/".join(parts)

    @staticmethod
    def _platform_page_source(source: Path, route: str) -> Path | None:
        candidates = (
            source / "web" / route,
            source / "frontend" / "src" / "app" / route,
            source / "web" / "src" / "app" / route,
        )
        for candidate in candidates:
            if candidate.is_dir() and any(candidate.rglob("page.tsx")):
                return candidate
        return None

    @staticmethod
    def _copy_directory_files(source: Path, target: Path) -> bool:
        changed = False
        for source_file in sorted(source.rglob("*")):
            if not source_file.is_file() or source_file.is_symlink():
                continue
            relative = source_file.relative_to(source)
            if any(
                part in {"__pycache__", "node_modules", ".next"}
                or part.startswith(".env")
                for part in relative.parts
            ):
                continue
            target_file = target / relative
            target_file.parent.mkdir(parents=True, exist_ok=True)
            if (
                target_file.is_file()
                and target_file.read_bytes() == source_file.read_bytes()
            ):
                continue
            shutil.copyfile(source_file, target_file)
            changed = True
        return changed

    def _retire_eligible(
        self,
        plugin_id: str,
        *,
        preserve: str | None,
    ) -> dict[str, Any]:
        """停止超过宽限期且未引用的旧实例，避免蓝绿切换立即中断旧请求。"""
        document = read_registry_document()
        active_id = document.get("active_releases", {}).get(plugin_id)
        preserve_ids = {item for item in (preserve, active_id) if item}
        retired: list[str] = []
        for release in document.get("releases", {}).get(plugin_id, []):
            release_id = str(release.get("release_id") or "")
            if release_id in preserve_ids or not release.get("container_id"):
                continue
            if release.get("status") not in {"superseded", "disabled"}:
                continue
            changed_at = release.get("superseded_at") or release.get("retired_at")
            if self._clock() - _timestamp(changed_at) < self.drain_seconds:
                continue
            if self.runtime.stop_and_remove(str(release["container_id"])):
                self._update_release(
                    plugin_id,
                    release_id,
                    status="retired",
                    container_id="",
                    retired_at=_utc_now(),
                )
                retired.append(release_id)
        return {"plugin_id": plugin_id, "retired_releases": retired}

    def _append_release(self, record: dict[str, Any]) -> None:
        def update(document: dict[str, Any]) -> None:
            releases = document.setdefault("releases", {})
            releases.setdefault(record["plugin_id"], []).append(record)

        mutate_registry_document(update)

    def _update_release(
        self,
        plugin_id: str,
        release_id: str,
        **changes: Any,
    ) -> None:
        def update(document: dict[str, Any]) -> None:
            for release in document.get("releases", {}).get(plugin_id, []):
                if release.get("release_id") == release_id:
                    release.update(changes)
                    return
            raise ValueError("发布版本不存在")

        mutate_registry_document(update)

    def _active_release_id(self, plugin_id: str) -> str | None:
        return read_registry_document().get("active_releases", {}).get(plugin_id)

    def _activate_release(
        self,
        *,
        plugin_id: str,
        release_id: str,
        normalized: dict[str, Any],
        service_url: str,
    ) -> None:
        now = _utc_now()

        def activate(document: dict[str, Any]) -> None:
            previous_id = document.get("active_releases", {}).get(plugin_id)
            found = False
            for release in document.get("releases", {}).get(plugin_id, []):
                if release.get("release_id") == release_id:
                    found = True
                    release.update(
                        {
                            "status": "active",
                            "service_url": service_url,
                            "manifest": normalized,
                            "activated_at": now,
                            "superseded_at": "",
                            "retired_at": "",
                            "error": "",
                        }
                    )
                elif release.get("release_id") == previous_id:
                    release.update(
                        {
                            "status": "superseded",
                            "superseded_at": now,
                        }
                    )
            if not found:
                raise ValueError("候选发布版本不存在")
            document.setdefault("active_releases", {})[plugin_id] = release_id
            document["modules"] = [
                item
                for item in document.get("modules", [])
                if item.get("id") != plugin_id
            ]
            document["modules"].append(normalized)

        mutate_registry_document(activate)

    def _wait_for_health(
        self,
        *,
        manifest: dict[str, Any],
        normalized: dict[str, Any],
        container_id: str,
        service_url: str,
    ) -> dict[str, Any]:
        deadline = self._clock() + self.start_timeout
        last_error = ""
        while self._clock() < deadline:
            status = self.runtime.container_status(container_id)
            if status in {"exited", "dead", "missing"}:
                last_error = f"候选容器状态为 {status}"
                break
            try:
                health = self.runtime.check_health(
                    base_url=service_url,
                    token=self._token(normalized),
                    timeout=3.0,
                )
                if health.get("status") == "ok":
                    return health
                last_error = f"health={health}"
            except Exception as exc:  # noqa: BLE001
                last_error = str(exc)
            self._sleep(min(2.0, max(0.0, deadline - self._clock())))
        logs = self.runtime.container_logs(container_id)
        raise RuntimeError(
            f"候选版本健康检查失败: {last_error or '超时'}\n{logs[-4000:]}"
        )

    def _health_check(
        self,
        release: dict[str, Any],
        service_url: str,
    ) -> dict[str, Any]:
        return self.runtime.check_health(
            base_url=service_url,
            token=PluginReleaseService._token(release["manifest"]),
            timeout=3.0,
        )

    @staticmethod
    def _token(normalized: dict[str, Any]) -> str:
        token_env = str(normalized.get("token_env") or "")
        return os.getenv(token_env, "") if token_env else ""

    def _manifest(self, source: Path) -> dict[str, Any]:
        path = source / "module.json"
        if not path.is_file():
            raise ValueError("源码目录缺少 module.json")
        try:
            manifest = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise ValueError(f"module.json 无效: {exc}") from exc
        plugin_id = str(manifest.get("id") or "").strip()
        if plugin_id != source.name.removesuffix("-service"):
            raise ValueError("module.json 的 id 必须与 <plugin-id>-service 目录名一致")
        if plugin_id in BUILTIN_BY_ID:
            raise ValueError("不能通过第三方发布接口覆盖内置模块")
        self._validate_plugin_id(plugin_id)
        return manifest

    @staticmethod
    def _manifest_from_release(release: dict[str, Any]) -> dict[str, Any]:
        manifest = {
            **dict(release.get("manifest") or {}),
            **dict(release.get("source_manifest") or {}),
        }
        manifest["id"] = release.get("plugin_id")
        manifest["version"] = release.get("version")
        return manifest

    def _record_ownership(
        self,
        *,
        source: Path,
        manifest: dict[str, Any],
        actor: dict[str, Any] | None,
    ) -> dict[str, Any]:
        source_metadata = read_source_metadata(str(manifest.get("id") or ""))
        source_creator = source_metadata.get("created_by")
        if not isinstance(source_creator, dict):
            source_creator = {}
        previous_creator = next(
            (
                item.get("created_by")
                for item in reversed(read_registry_document().get("releases", {}).get(
                    str(manifest.get("id") or ""),
                    [],
                ))
                if isinstance(item.get("created_by"), dict)
                and item.get("created_by")
            ),
            {},
        )
        created_by = (
            previous_creator
            or source_creator
            or manifest.get("created_by")
            or actor
            or {}
        )
        updated_by = actor or {}
        manifest["created_by"] = created_by
        manifest["updated_by"] = updated_by
        manifest["updated_at"] = _utc_now()
        owner_actor = source_creator or actor or created_by
        if not previous_creator:
            manifest["owner"] = str(
                owner_actor.get("display_name")
                or owner_actor.get("username")
                or owner_actor.get("portal_uid")
                or ""
            )
        elif not manifest.get("owner"):
            manifest["owner"] = str(
                created_by.get("display_name")
                or created_by.get("username")
                or ""
            )
        manifest_path = source / "module.json"
        temp = manifest_path.with_suffix(".json.tmp")
        temp.write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        temp.replace(manifest_path)
        return manifest

    def _source_dir(self, plugin_id: str) -> Path:
        self._validate_plugin_id(plugin_id)
        root = self.source_root.resolve()
        target = (root / f"{plugin_id}-service").resolve()
        if target.parent != root:
            raise ValueError("插件源码目录越界")
        if not target.is_dir():
            raise ValueError(f"源码目录不存在: {target}")
        return target

    def _service_url(
        self,
        release_id: str,
        plugin_id: str,
        manifest: dict[str, Any],
        container_name: str,
    ) -> str:
        del release_id, plugin_id
        port = int(manifest.get("container_port") or 8000)
        return f"http://{container_name}:{port}"

    @staticmethod
    def _validate_plugin_id(plugin_id: str) -> None:
        if not MODULE_ID_PATTERN.fullmatch(plugin_id):
            raise ValueError("插件 ID 必须为小写中划线格式")

    def _new_release_id(self, version: str) -> str:
        safe_version = re.sub(r"[^a-zA-Z0-9_.-]+", "-", version).strip(".-")
        safe_version = (safe_version or "0.0.0")[:24]
        stamp = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")
        return f"{safe_version}-{stamp}-{uuid.uuid4().hex[:8]}"

    @staticmethod
    def _container_name(
        plugin_id: str,
        release_id: str,
        *,
        suffix: str | None = None,
    ) -> str:
        tail = suffix or release_id.rsplit("-", 1)[-1]
        name = f"jxspace-plugin-{plugin_id}-{tail}"
        if len(name) > 63:
            raise ValueError("插件 ID 过长，无法生成不超过 63 字符的容器主机名")
        return name

    @staticmethod
    def _module_database(
        manifest: dict[str, Any],
    ) -> tuple[str, str, str]:
        database = manifest.get("database") or {}
        if not database.get("enabled"):
            return "", "disabled" if database else "module-managed", ""
        plugin_id = str(manifest["id"])
        name = str(
            database.get("name") or f"jxspace_{plugin_id.replace('-', '_')}"
        )
        if not re.fullmatch(r"jxspace_[a-z0-9_]+", name):
            raise ValueError("插件数据库名必须为 jxspace_ 开头的小写标识符")
        try:
            import psycopg2
            from sqlalchemy.engine.url import make_url

            base = os.getenv("JXSPACE_MODULE_DATABASE_ADMIN_URL", "").strip() or os.getenv(
                "DATABASE_URL", ""
            ).strip()
            if not base.startswith("postgresql"):
                raise ValueError(
                    "插件要求自动建库，但未配置 JXSPACE_MODULE_DATABASE_ADMIN_URL"
                )
            url = make_url(base)
            admin_url = url.set(database="postgres")
            connection = psycopg2.connect(str(admin_url), connect_timeout=5)
        except Exception as exc:
            if database.get("fallback_local"):
                logger.warning(
                    "插件 %s 远端建库失败，回退本地持久化存储: %s",
                    plugin_id,
                    exc,
                )
                return "", "local-fallback", f"远端数据库不可用，已回退本地存储: {exc}"
            raise ValueError(
                "插件数据库管理员连接失败，请配置有效的 "
                "JXSPACE_MODULE_DATABASE_ADMIN_URL"
            ) from exc
        connection.autocommit = True
        try:
            with connection.cursor() as cursor:
                cursor.execute(
                    "SELECT 1 FROM pg_database WHERE datname=%s", (name,)
                )
                if cursor.fetchone() is None:
                    cursor.execute(f'CREATE DATABASE "{name}"')
        finally:
            connection.close()
        return str(url.set(database=name)), "postgres", ""

    @staticmethod
    def _runtime_environment(
        manifest: dict[str, Any],
        database_url: str,
    ) -> dict[str, str]:
        plugin_id = str(manifest["id"])
        token_env = str(
            manifest.get("token_env")
            or f"{plugin_id.upper().replace('-', '_')}_SERVICE_TOKEN"
        )
        environment = {
            "TZ": "Asia/Shanghai",
            "JXSPACE_MODULE_ID": plugin_id,
            "JXSPACE_PLUGIN_ID": plugin_id,
            "JXSPACE_PROJECT_DIR": "/app/project",
        }
        token = os.getenv(token_env, "").strip()
        if token:
            environment["MODULE_SERVICE_TOKEN"] = token
        if database_url:
            environment["DATABASE_URL"] = database_url
        env_spec = manifest.get("env") or []
        if isinstance(env_spec, dict):
            for target, source in env_spec.items():
                value = os.getenv(str(source), "")
                if value:
                    environment[str(target)] = value
        else:
            for key in env_spec:
                value = os.getenv(str(key), "")
                if value:
                    environment[str(key)] = value
        return environment

    @staticmethod
    def _runtime_environment_with_existing_database(
        manifest: dict[str, Any],
        environment: dict[str, str],
    ) -> dict[str, str]:
        database = manifest.get("database") or {}
        if not database.get("enabled"):
            return environment
        from sqlalchemy.engine.url import make_url

        name = str(
            database.get("name")
            or f"jxspace_{str(manifest['id']).replace('-', '_')}"
        )
        base = os.getenv("JXSPACE_MODULE_DATABASE_ADMIN_URL", "").strip() or os.getenv(
            "DATABASE_URL", ""
        ).strip()
        if base.startswith("postgresql"):
            environment["DATABASE_URL"] = str(make_url(base).set(database=name))
        return environment

    @staticmethod
    def _volumes(
        manifest: dict[str, Any],
        database_mode: str,
    ) -> dict[str, dict[str, str]]:
        if database_mode != "local-fallback":
            return {}
        database = manifest.get("database") or {}
        plugin_id = str(manifest["id"])
        volume_name = str(
            database.get("local_volume") or f"jxspace-plugin-{plugin_id}-data"
        )
        mount = str(database.get("local_mount") or "/app/data")
        return {volume_name: {"bind": mount, "mode": "rw"}}

    @staticmethod
    def _public_release(release: dict[str, Any]) -> dict[str, Any]:
        return {
            "release_id": release.get("release_id"),
            "plugin_id": release.get("plugin_id"),
            "version": release.get("version"),
            "status": release.get("status"),
            "image_ref": release.get("image_ref"),
            "image_id": release.get("image_id"),
            "container_id": release.get("container_id"),
            "container_name": release.get("container_name"),
            "service_url": release.get("service_url"),
            "created_at": release.get("created_at"),
            "activated_at": release.get("activated_at"),
            "superseded_at": release.get("superseded_at"),
            "retired_at": release.get("retired_at"),
            "error": release.get("error") or "",
            "created_by": release.get("created_by") or {},
            "published_by": release.get("published_by") or {},
            "published_at": release.get("published_at") or "",
            "rollback_by": release.get("rollback_by") or {},
            "disabled_by": release.get("disabled_by") or {},
            "last_action": release.get("last_action") or {},
        }


def create_plugin_runtime() -> PluginRuntime:
    """生产环境走受控 agent；未配置时保留本地开发直连兼容。"""
    agent_url = os.getenv("JXSPACE_PLUGIN_AGENT_URL", "").strip()
    if agent_url:
        from .plugin_agent_client import PluginAgentRuntime

        return PluginAgentRuntime(
            agent_url,
            os.getenv("JXSPACE_PLUGIN_AGENT_TOKEN", "").strip(),
        )
    return DockerPluginRuntime()


plugin_releases = PluginReleaseService(create_plugin_runtime())
