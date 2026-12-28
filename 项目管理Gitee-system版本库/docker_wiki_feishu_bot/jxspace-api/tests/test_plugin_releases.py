import json
import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from app.core import catalog
from app.core.plugin_releases import (
    BuiltArtifact,
    PluginReleaseService,
    RuntimeContainer,
)


class FakeRuntime:
    def __init__(self) -> None:
        self.containers: dict[str, dict] = {}
        self.images: dict[str, str] = {}
        self.health_enabled = True
        self._sequence = 0

    def build_image(
        self,
        *,
        source: Path,
        image_ref: str,
        plugin_id: str,
        release_id: str,
    ) -> BuiltArtifact:
        del source, plugin_id, release_id
        self._sequence += 1
        image_id = f"sha256:{self._sequence:064d}"
        self.images[image_ref] = image_id
        return BuiltArtifact(image_ref=image_ref, image_id=image_id)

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
        del environment, volumes
        self._sequence += 1
        container_id = f"container-{self._sequence}"
        self.containers[container_id] = {
            "name": name,
            "image_ref": image_ref,
            "plugin_id": plugin_id,
            "release_id": release_id,
            "status": "running",
        }
        return RuntimeContainer(container_id=container_id, name=name)

    def container_status(self, container_id: str) -> str:
        return self.containers.get(container_id, {}).get("status", "missing")

    def container_logs(self, container_id: str) -> str:
        del container_id
        return "candidate failed"

    def stop_and_remove(self, container_id: str) -> bool:
        if container_id not in self.containers:
            return False
        self.containers[container_id]["status"] = "missing"
        return True

    def remove_container(self, container_id: str) -> bool:
        if container_id not in self.containers:
            return False
        self.containers[container_id]["status"] = "missing"
        return True

    def check_health(
        self,
        *,
        base_url: str,
        token: str,
        timeout: float = 3.0,
    ) -> dict:
        del token, timeout
        del base_url
        return {
            "status": "ok" if self.health_enabled else "degraded"
        }


class AutoWebRuntime(FakeRuntime):
    def __init__(self) -> None:
        super().__init__()
        self.web_rebuilds = 0

    def rebuild_web(self) -> dict:
        self.web_rebuilds += 1
        return {"ok": "true", "image_id": "sha256:" + "2" * 64}


class PluginReleaseTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.source_root = self.root / "services"
        self.source = self.source_root / "demo-alert-service"
        self.source.mkdir(parents=True)
        self._write_manifest(version="1.0.0")
        self.runtime = FakeRuntime()
        self.clock = patch.dict(
            os.environ,
            {"JXSPACE_DATA_DIR": str(self.root / "data")},
            clear=False,
        )
        self.clock.start()
        self.storage = patch.object(catalog, "jxspace_storage", None)
        self.storage.start()
        self.manager = PluginReleaseService(
            self.runtime,
            source_root=self.source_root,
            start_timeout=3,
            drain_seconds=0,
            clock=lambda: time.time() + 1000,
            sleeper=lambda _: None,
        )

    def tearDown(self) -> None:
        self.storage.stop()
        self.clock.stop()
        self.temp.cleanup()

    def _write_manifest(self, *, version: str) -> None:
        (self.source / "module.json").write_text(
            json.dumps(
                {
                    "id": "demo-alert",
                    "name": "演示插件",
                    "department": "测试部",
                    "version": version,
                    "container_port": 8000,
                    "token_env": "DEMO_ALERT_SERVICE_TOKEN",
                    "pages": [
                        {
                            "id": "overview",
                            "label": "演示插件",
                            "path": "/functions/demo-alert",
                        }
                    ],
                    "ui": {"mode": "iframe", "entry": "/ui/"},
                },
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )

    def test_upgrade_starts_candidate_before_switching_pointer(self) -> None:
        first = self.manager.install_source_module("demo-alert")
        first_id = first["release_id"]
        first_container = first["container_id"]

        self._write_manifest(version="2.0.0")
        second = self.manager.install_source_module("demo-alert")
        second_id = second["release_id"]

        self.assertNotEqual(first_id, second_id)
        self.assertEqual(second["previous_release_id"], first_id)
        history = self.manager.get_releases("demo-alert")
        self.assertEqual(history["active_release_id"], second_id)
        statuses = {
            item["release_id"]: item["status"] for item in history["releases"]
        }
        self.assertEqual(statuses[first_id], "retired")
        self.assertEqual(statuses[second_id], "active")
        self.assertEqual(self.runtime.container_status(first_container), "missing")
        self.assertEqual(
            catalog.get_catalog_module("demo-alert")["release_id"],
            second_id,
        )

    def test_failed_candidate_keeps_old_version_active(self) -> None:
        first = self.manager.install_source_module("demo-alert")
        first_id = first["release_id"]
        self._write_manifest(version="2.0.0")
        self.runtime.health_enabled = False
        with self.assertRaisesRegex(RuntimeError, "原活动版本保持不变"):
            self.manager.install_source_module("demo-alert")

        history = self.manager.get_releases("demo-alert")
        self.assertEqual(history["active_release_id"], first_id)
        self.assertEqual(self.runtime.container_status(first["container_id"]), "running")
        self.assertTrue(any(item["status"] == "failed" for item in history["releases"]))
        self.assertEqual(
            catalog.get_catalog_module("demo-alert")["release_id"],
            first_id,
        )

    def test_rollback_reactivates_retired_image_when_needed(self) -> None:
        first = self.manager.install_source_module("demo-alert")
        first_id = first["release_id"]
        self._write_manifest(version="2.0.0")
        second = self.manager.install_source_module("demo-alert")

        result = self.manager.rollback("demo-alert", first_id)

        self.assertTrue(result["restarted"])
        self.assertEqual(result["previous_release_id"], second["release_id"])
        history = self.manager.get_releases("demo-alert")
        self.assertEqual(history["active_release_id"], first_id)
        self.assertEqual(
            catalog.get_catalog_module("demo-alert")["release_id"],
            first_id,
        )

    def test_uninstall_preserves_database_history_and_images(self) -> None:
        installed = self.manager.install_source_module("demo-alert")
        result = self.manager.uninstall_source_module("demo-alert")

        self.assertTrue(result["container_removed"])
        self.assertTrue(result["database_preserved"])
        self.assertTrue(result["images_preserved"])
        self.assertIn(installed["image"], self.runtime.images.values())
        history = self.manager.get_releases("demo-alert")
        self.assertIsNone(history["active_release_id"])
        self.assertEqual(history["releases"][0]["status"], "disabled")
        self.assertIsNone(catalog.get_catalog_module("demo-alert"))

    def test_release_history_records_creator_publisher_rollback_and_disable(self) -> None:
        creator = {
            "portal_uid": "1001",
            "username": "creator",
            "display_name": "创建人",
        }
        publisher = {
            "portal_uid": "1002",
            "username": "publisher",
            "display_name": "发布人",
        }
        rollback_actor = {
            "portal_uid": "1003",
            "username": "rollbacker",
            "display_name": "回滚人",
        }
        disabler = {
            "portal_uid": "1004",
            "username": "disabler",
            "display_name": "停用人",
        }

        first = self.manager.install_source_module(
            "demo-alert",
            actor=creator,
        )
        manifest = json.loads(
            (self.source / "module.json").read_text(encoding="utf-8")
        )
        self.assertEqual(manifest["created_by"], creator)
        self.assertEqual(manifest["updated_by"], creator)

        manifest["version"] = "2.0.0"
        manifest.pop("created_by", None)
        manifest.pop("owner", None)
        (self.source / "module.json").write_text(
            json.dumps(manifest, ensure_ascii=False),
            encoding="utf-8",
        )
        second = self.manager.install_source_module(
            "demo-alert",
            actor=publisher,
        )
        history = self.manager.get_releases("demo-alert")
        first_record = next(
            item
            for item in history["releases"]
            if item["release_id"] == first["release_id"]
        )
        second_record = next(
            item
            for item in history["releases"]
            if item["release_id"] == second["release_id"]
        )
        self.assertEqual(first_record["created_by"], creator)
        self.assertEqual(first_record["published_by"], creator)
        self.assertEqual(second_record["created_by"], creator)
        self.assertEqual(second_record["published_by"], publisher)
        self.assertEqual(second_record["last_action"]["by"], publisher)

        self.manager.rollback(
            "demo-alert",
            first["release_id"],
            actor=rollback_actor,
        )
        self.manager.uninstall_source_module("demo-alert", actor=disabler)
        history = self.manager.get_releases("demo-alert")
        first_record = next(
            item
            for item in history["releases"]
            if item["release_id"] == first["release_id"]
        )
        self.assertEqual(first_record["rollback_by"], rollback_actor)
        self.assertEqual(first_record["disabled_by"], disabler)
        self.assertEqual(first_record["last_action"]["by"], disabler)

    def test_import_actor_wins_over_stale_manifest_ownership(self) -> None:
        uploader = {
            "portal_uid": "2001",
            "username": "uploader",
            "display_name": "导入人",
        }
        stale_owner = {
            "portal_uid": "9999",
            "username": "stale",
            "display_name": "旧作者",
        }
        manifest = json.loads(
            (self.source / "module.json").read_text(encoding="utf-8")
        )
        manifest["created_by"] = stale_owner
        manifest["updated_by"] = stale_owner
        manifest["owner"] = stale_owner["display_name"]
        (self.source / "module.json").write_text(
            json.dumps(manifest, ensure_ascii=False),
            encoding="utf-8",
        )

        with patch(
            "app.core.plugin_releases.read_source_metadata",
            return_value={
                "source_kind": "upload",
                "created_by": uploader,
                "updated_by": uploader,
            },
        ):
            installed = self.manager.install_source_module(
                "demo-alert",
                actor=uploader,
            )

        saved = json.loads(
            (self.source / "module.json").read_text(encoding="utf-8")
        )
        self.assertEqual(saved["created_by"], uploader)
        self.assertEqual(saved["updated_by"], uploader)
        self.assertEqual(saved["owner"], uploader["display_name"])
        history = self.manager.get_releases("demo-alert")
        record = next(
            item
            for item in history["releases"]
            if item["release_id"] == installed["release_id"]
        )
        self.assertEqual(record["created_by"], uploader)

    def test_platform_page_is_synced_and_restored_on_rollback(self) -> None:
        (self.source / "module.json").write_text(
            json.dumps(
                {
                    "id": "demo-alert",
                    "name": "演示平台页面",
                    "department": "测试部",
                    "version": "1.0.0",
                    "container_port": 8000,
                    "pages": [
                        {
                            "id": "overview",
                            "label": "演示页面",
                            "path": "/demo-alert",
                        }
                    ],
                    "ui": {"mode": "platform"},
                },
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
        page = self.source / "web" / "demo-alert" / "page.tsx"
        page.parent.mkdir(parents=True)
        page.write_text("export default function Page() { return 'v1'; }", encoding="utf-8")

        first = self.manager.install_source_module("demo-alert")
        target = self.manager.frontend_app_root / "demo-alert" / "page.tsx"
        self.assertIn("v1", target.read_text(encoding="utf-8"))
        self.assertTrue(first["frontend_sync"]["rebuild_required"])

        manifest = json.loads(
            (self.source / "module.json").read_text(encoding="utf-8")
        )
        manifest["version"] = "2.0.0"
        (self.source / "module.json").write_text(
            json.dumps(manifest, ensure_ascii=False),
            encoding="utf-8",
        )
        page.write_text("export default function Page() { return 'v2'; }", encoding="utf-8")
        self.manager.install_source_module("demo-alert")
        self.assertIn("v2", target.read_text(encoding="utf-8"))

        rollback = self.manager.rollback("demo-alert", first["release_id"])
        self.assertIn("v1", target.read_text(encoding="utf-8"))
        self.assertTrue(rollback["frontend_sync"]["rebuild_required"])

    def test_platform_install_automatically_rebuilds_web(self) -> None:
        runtime = AutoWebRuntime()
        manager = PluginReleaseService(
            runtime,
            source_root=self.source_root,
            start_timeout=3,
            drain_seconds=0,
            clock=lambda: time.time() + 1000,
            sleeper=lambda _: None,
        )
        (self.source / "module.json").write_text(
            json.dumps(
                {
                    "id": "demo-alert",
                    "name": "演示平台页面",
                    "department": "测试部",
                    "version": "1.0.0",
                    "container_port": 8000,
                    "pages": [
                        {
                            "id": "overview",
                            "label": "演示页面",
                            "path": "/demo-alert",
                        }
                    ],
                    "ui": {"mode": "platform"},
                },
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
        page = self.source / "web" / "demo-alert" / "page.tsx"
        page.parent.mkdir(parents=True)
        page.write_text(
            "export default function Page() { return 'v1'; }",
            encoding="utf-8",
        )
        maintenance: list[bool] = []

        def set_state(active: bool, **_kwargs) -> dict:
            maintenance.append(active)
            return {"active": active}

        with patch(
            "app.core.plugin_releases.set_maintenance",
            side_effect=set_state,
        ):
            installed = manager.install_source_module("demo-alert")

        self.assertEqual(runtime.web_rebuilds, 1)
        self.assertEqual(maintenance, [True, False])
        self.assertTrue(installed["frontend_rebuild"]["ok"])
        self.assertFalse(installed["frontend_sync"]["rebuild_required"])
        self.assertTrue(installed["frontend_sync"]["rebuilt"])


if __name__ == "__main__":
    unittest.main()
