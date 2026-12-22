import io
import json
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from app.core import plugin_intake


class PluginIntakeTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.source_root = self.root / "services"
        self.data_root = self.root / "data"
        self.source_patch = patch.object(
            plugin_intake,
            "SOURCE_ROOT",
            self.source_root,
        )
        self.data_patch = patch.object(
            plugin_intake,
            "DATA_ROOT",
            self.data_root,
        )
        self.source_patch.start()
        self.data_patch.start()

    def tearDown(self) -> None:
        self.data_patch.stop()
        self.source_patch.stop()
        self.temp.cleanup()

    @staticmethod
    def _manifest(plugin_id: str) -> bytes:
        return json.dumps(
            {
                "id": plugin_id,
                "name": "仓库预警",
                "department": "仓储部",
                "version": "1.0.0",
                "pages": [
                    {
                        "id": "overview",
                        "label": "仓库预警",
                        "path": f"/{plugin_id}",
                    }
                ],
                "ui": {"mode": "platform"},
            },
            ensure_ascii=False,
        ).encode("utf-8")

    def _zip(self, entries: dict[str, bytes]) -> bytes:
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as archive:
            for path, content in entries.items():
                archive.writestr(path, content)
        return buffer.getvalue()

    def test_import_zip_detects_manifest_and_installs_source(self) -> None:
        archive = self._zip(
            {
                "repo-main/warehouse-service/module.json": self._manifest(
                    "warehouse-alert"
                ),
                "repo-main/warehouse-service/app/main.py": b"app = object()\n",
                "repo-main/warehouse-service/web/warehouse-alert/page.tsx": (
                    b"export default function Page() { return null }\n"
                ),
            }
        )
        imported = plugin_intake.import_zip(archive)
        self.assertEqual(imported[0]["id"], "warehouse-alert")
        destination = self.source_root / "warehouse-alert-service"
        self.assertTrue((destination / "module.json").is_file())
        self.assertTrue(
            (destination / "web" / "warehouse-alert" / "page.tsx").is_file()
        )

    def test_import_file_map_preserves_folder_structure(self) -> None:
        imported = plugin_intake.import_file_map(
            [
                ("plugin/module.json", self._manifest("warehouse-alert")),
                ("plugin/app/main.py", b"app = object()\n"),
            ]
        )
        self.assertEqual(imported[0]["id"], "warehouse-alert")
        self.assertTrue(
            (self.source_root / "warehouse-alert-service" / "app" / "main.py").is_file()
        )

    def test_zip_rejects_parent_path_traversal(self) -> None:
        archive = self._zip(
            {
                "../module.json": self._manifest("warehouse-alert"),
            }
        )
        with self.assertRaisesRegex(ValueError, "越界"):
            plugin_intake.import_zip(archive)


if __name__ == "__main__":
    unittest.main()
