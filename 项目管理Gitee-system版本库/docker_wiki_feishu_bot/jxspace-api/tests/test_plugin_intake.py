import io
import json
import tarfile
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

    @staticmethod
    def _tar_gz(entries: dict[str, bytes]) -> bytes:
        buffer = io.BytesIO()
        with tarfile.open(fileobj=buffer, mode="w:gz") as archive:
            for path, content in entries.items():
                info = tarfile.TarInfo(path)
                info.size = len(content)
                archive.addfile(info, io.BytesIO(content))
        return buffer.getvalue()

    @staticmethod
    def _windows_vendor_wheel() -> bytes:
        buffer = io.BytesIO()
        dist_info = "automation_portal_common-0.0.0.dist-info"
        record = (
            "automation_portal_common\\__init__.py,,\n"
            f"{dist_info}/METADATA,,\n"
            f"{dist_info}/WHEEL,,\n"
            f"{dist_info}/RECORD,,\n"
        ).encode("utf-8")
        with zipfile.ZipFile(buffer, "w") as archive:
            archive.writestr(
                "automation_portal_common/__init__.py",
                b"VALUE = 1\n",
            )
            archive.writestr(
                f"{dist_info}/METADATA",
                b"Metadata-Version: 2.1\nName: automation-portal-common\nVersion: 0.0.0\n",
            )
            archive.writestr(
                f"{dist_info}/WHEEL",
                b"Wheel-Version: 1.0\nGenerator: test\nRoot-Is-Purelib: true\nTag: py3-none-any\n",
            )
            archive.writestr(f"{dist_info}/RECORD", record)
        data = buffer.getvalue()
        valid_name = b"automation_portal_common/__init__.py"
        windows_name = b"automation_portal_common\\__init__.py"
        return data.replace(valid_name, windows_name)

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

    def test_import_archive_supports_tar_gz(self) -> None:
        archive = self._tar_gz(
            {
                "plugin/module.json": self._manifest("warehouse-alert"),
                "plugin/app/main.py": b"app = object()\n",
            }
        )
        imported = plugin_intake.import_archive(
            archive,
            "warehouse-plugin.tar.gz",
        )
        self.assertEqual(imported[0]["id"], "warehouse-alert")
        self.assertTrue(
            (self.source_root / "warehouse-alert-service" / "app" / "main.py").is_file()
        )

    def test_import_archive_stream_supports_zip_file(self) -> None:
        archive = self._zip(
            {
                "plugin/module.json": self._manifest("warehouse-alert"),
                "plugin/app/main.py": b"app = object()\n",
            }
        )
        imported = plugin_intake.import_archive_stream(
            io.BytesIO(archive),
            "warehouse-plugin.zip",
        )
        self.assertEqual(imported[0]["id"], "warehouse-alert")
        self.assertTrue(
            (self.source_root / "warehouse-alert-service" / "module.json").is_file()
        )

    def test_archive_format_detection_includes_requested_formats(self) -> None:
        for filename in (
            "plugin.zip",
            "plugin.rar",
            "plugin.7z",
            "plugin.tar",
            "plugin.tar.gz",
            "plugin.tgz",
            "PLUGIN.RAR",
        ):
            with self.subTest(filename=filename):
                self.assertTrue(plugin_intake.is_supported_archive(filename))
        self.assertFalse(plugin_intake.is_supported_archive("module.json"))

    def test_windows_zip_directory_uses_backslash_separator(self) -> None:
        member = zipfile.ZipInfo("placeholder")
        member.orig_filename = "plugin\\web\\"
        self.assertTrue(plugin_intake._zip_member_is_directory(member))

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

    def test_import_file_streams_preserves_folder_structure(self) -> None:
        imported = plugin_intake.import_file_streams(
            [
                (
                    "plugin/module.json",
                    io.BytesIO(self._manifest("warehouse-alert")),
                ),
                ("plugin/app/main.py", io.BytesIO(b"app = object()\n")),
            ]
        )
        self.assertEqual(imported[0]["id"], "warehouse-alert")
        self.assertTrue(
            (self.source_root / "warehouse-alert-service" / "app" / "main.py").is_file()
        )

    def test_import_normalizes_windows_vendored_wheel_paths(self) -> None:
        wheel_name = "automation_portal_common-0.0.0-py3-none-any.whl"
        imported = plugin_intake.import_file_map(
            [
                ("plugin/module.json", self._manifest("warehouse-alert")),
                (
                    f"plugin/vendor/{wheel_name}",
                    self._windows_vendor_wheel(),
                ),
            ]
        )
        self.assertEqual(imported[0]["id"], "warehouse-alert")
        wheel = (
            self.source_root
            / "warehouse-alert-service"
            / "vendor"
            / wheel_name
        )
        with zipfile.ZipFile(wheel) as archive:
            self.assertIsNone(archive.testzip())
            self.assertTrue(
                all("\\" not in item.orig_filename for item in archive.infolist())
            )
            record = archive.read(
                "automation_portal_common-0.0.0.dist-info/RECORD"
            )
        self.assertNotIn(b"\\", record)

    def test_import_records_and_preserves_creator_actor(self) -> None:
        creator = {
            "portal_uid": "1001",
            "username": "creator",
            "display_name": "创建人",
        }
        updater = {
            "portal_uid": "1002",
            "username": "updater",
            "display_name": "更新人",
        }
        files = [
            ("plugin/module.json", self._manifest("warehouse-alert")),
            ("plugin/app/main.py", b"app = object()\n"),
        ]

        plugin_intake.import_file_map(files, actor=creator)
        metadata = plugin_intake.read_source_metadata("warehouse-alert")
        self.assertEqual(metadata["created_by"], creator)
        self.assertEqual(metadata["updated_by"], creator)

        plugin_intake.import_file_map(files, actor=updater, overwrite=True)
        metadata = plugin_intake.read_source_metadata("warehouse-alert")
        self.assertEqual(metadata["created_by"], creator)
        self.assertEqual(metadata["updated_by"], updater)

    def test_zip_rejects_parent_path_traversal(self) -> None:
        archive = self._zip(
            {
                "../module.json": self._manifest("warehouse-alert"),
            }
        )
        with self.assertRaisesRegex(ValueError, "越界"):
            plugin_intake.import_zip(archive)

    def test_tar_archive_rejects_parent_path_traversal(self) -> None:
        archive = self._tar_gz(
            {
                "../module.json": self._manifest("warehouse-alert"),
            }
        )
        with self.assertRaisesRegex(ValueError, "越界"):
            plugin_intake.import_archive(archive, "plugin.tar.gz")

    def test_archive_rejects_symlink_entries(self) -> None:
        buffer = io.BytesIO()
        with tarfile.open(fileobj=buffer, mode="w:gz") as archive:
            info = tarfile.TarInfo("plugin/link")
            info.type = tarfile.SYMTYPE
            info.linkname = "../outside"
            archive.addfile(info)
        with self.assertRaisesRegex(ValueError, "符号链接"):
            plugin_intake.import_archive(buffer.getvalue(), "plugin.tar.gz")

    def test_archive_stream_rejects_expansion_over_limit(self) -> None:
        archive = self._tar_gz(
            {
                "plugin/module.json": self._manifest("warehouse-alert"),
                "plugin/payload.bin": b"x" * 4096,
            }
        )
        with patch.object(plugin_intake, "MAX_IMPORT_BYTES", 1024):
            with self.assertRaisesRegex(ValueError, "解压后超过大小限制"):
                plugin_intake.import_archive_stream(
                    io.BytesIO(archive),
                    "plugin.tar.gz",
                )


if __name__ == "__main__":
    unittest.main()
