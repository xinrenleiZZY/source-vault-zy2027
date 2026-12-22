import json
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

from app.core.catalog import (
    BUILTIN_MODULES,
    grouped_catalog,
    plugin_access_rules,
    register_external_module,
    search_catalog,
    validate_external_manifest,
)


class CatalogTests(TestCase):
    def test_department_classification(self) -> None:
        groups = {
            item["name"]: {module["id"] for module in item["modules"]}
            for item in grouped_catalog()["departments"]
        }
        self.assertEqual(groups["采购部"], {"purchase-monitor"})
        self.assertEqual(
            groups["产品部"],
            {
                "product-purchase-progress",
                "product-design-reminder",
                "product-dev-issues",
            },
        )
        self.assertIn("运营部", groups)
        self.assertIn("人事部", groups)
        first = grouped_catalog()["departments"][0]["modules"][0]
        self.assertTrue(first["menu"])
        self.assertNotIn("service_url", first)

    def test_design_search_finds_page_and_task(self) -> None:
        results = search_catalog("设计确认")
        paths = {item["path"] for item in results}
        self.assertIn("/product/design-checks", paths)
        self.assertTrue(any(item["type"] == "task" for item in results))

    def test_clock_search_matches_cron(self) -> None:
        results = search_catalog("17:00")
        self.assertTrue(results)
        self.assertTrue(any("17" in item["subtitle"] or item["type"] == "task" for item in results))

    def test_external_module_requires_docker_service_name(self) -> None:
        manifest = {
            "id": "demo-alert",
            "name": "演示预警",
            "department": "测试部",
            "service_url": "http://demo-alert-service:8000",
            "pages": [
                {
                    "id": "overview",
                    "label": "演示预警",
                    "path": "/functions/demo-alert",
                }
            ],
            "ui": {"mode": "iframe", "entry": "/ui/"},
        }
        module = validate_external_manifest(manifest)
        self.assertEqual(module["id"], "demo-alert")
        self.assertNotIn("app_secret", module)

        with self.assertRaises(ValueError):
            validate_external_manifest(
                {**manifest, "service_url": "http://127.0.0.1:8000"}
            )

    def test_all_builtin_modules_have_pages(self) -> None:
        for module in BUILTIN_MODULES:
            self.assertTrue(module["pages"], module["id"])
            self.assertTrue(module["tasks"], module["id"])

    def test_module_template_manifest_is_valid(self) -> None:
        root = Path(__file__).resolve().parents[2]
        manifest = json.loads(
            (root / "services" / "_module-template" / "module.json").read_text(
                encoding="utf-8"
            )
        )
        manifest["service_url"] = "http://example-alert-service:8000"
        module = validate_external_manifest(manifest)
        self.assertEqual(module["ui"]["mode"], "platform")
        self.assertTrue(module["tasks"])

    def test_platform_module_rejects_generic_host_path(self):
        manifest = {
            "id": "warehouse-alert",
            "name": "仓库预警",
            "department": "仓储部",
            "service_url": "http://warehouse-alert-service:8000",
            "pages": [
                {
                    "id": "overview",
                    "label": "仓库预警",
                    "path": "/functions/warehouse-alert",
                }
            ],
            "ui": {"mode": "platform"},
        }
        with self.assertRaisesRegex(ValueError, "原生路由"):
            validate_external_manifest(manifest)

    def test_registered_plugin_generates_page_and_api_permissions(self) -> None:
        document = {
            "modules": [
                {
                    "id": "warehouse-alert",
                    "permission": "jxspace:plugin:warehouse-alert",
                    "pages": [{"path": "/warehouse-alert"}],
                    "ui": {"mode": "iframe"},
                }
            ]
        }
        with patch(
            "app.core.catalog._load_registry_document",
            return_value=document,
        ):
            rules = plugin_access_rules()
        prefixes = {item["prefix"] for item in rules}
        self.assertIn("/api/warehouse-alert", prefixes)
        self.assertIn("/functions/warehouse-alert", prefixes)
        self.assertIn("/warehouse-alert", prefixes)
        self.assertEqual(
            {item["permission"] for item in rules},
            {"jxspace:plugin:warehouse-alert"},
        )

    def test_registering_plugin_preserves_release_history(self) -> None:
        document = {
            "modules": [],
            "releases": {"warehouse-alert": [{"release_id": "old"}]},
            "active_releases": {"warehouse-alert": "old"},
        }
        saved: dict = {}

        def save(value: dict) -> None:
            saved.update(value)

        manifest = {
            "id": "warehouse-alert",
            "name": "仓库预警",
            "department": "仓储部",
            "service_url": "http://warehouse-alert-service:8000",
            "pages": [
                {
                    "id": "overview",
                    "label": "仓库预警",
                    "path": "/functions/warehouse-alert",
                }
            ],
            "ui": {"mode": "iframe", "entry": "/ui/"},
        }
        with (
            patch(
                "app.core.catalog._load_registry_document",
                return_value=dict(document),
            ),
            patch("app.core.catalog._save_registry_document", side_effect=save),
        ):
            register_external_module(manifest)
        self.assertEqual(
            saved["releases"]["warehouse-alert"][0]["release_id"],
            "old",
        )
        self.assertEqual(
            saved["active_releases"]["warehouse-alert"],
            "old",
        )
