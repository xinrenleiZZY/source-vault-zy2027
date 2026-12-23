import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app.core import plugin_metadata


class PluginMetadataTests(unittest.TestCase):
    def test_metadata_updates_preserve_creator_and_record_updater(self) -> None:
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
        with tempfile.TemporaryDirectory() as temp_name:
            root = Path(temp_name)
            source_root = root / "services"
            source = source_root / "demo-alert-service"
            source.mkdir(parents=True)
            (source / "module.json").write_text(
                json.dumps(
                    {
                        "id": "demo-alert",
                        "name": "演示插件",
                        "department": "测试部",
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )

            with (
                patch.object(plugin_metadata, "SOURCE_ROOT", source_root),
                patch.object(
                    plugin_metadata,
                    "get_plugin_detail",
                    return_value={},
                ),
                patch.object(
                    plugin_metadata,
                    "_update_registry_metadata",
                ) as update_registry,
            ):
                plugin_metadata.update_plugin_metadata(
                    "demo-alert",
                    {"description": "第一版介绍"},
                    actor=creator,
                )
                manifest = json.loads(
                    (source / "module.json").read_text(encoding="utf-8")
                )
                self.assertEqual(manifest["created_by"], creator)
                self.assertEqual(manifest["updated_by"], creator)
                self.assertEqual(manifest["owner"], "创建人")

                plugin_metadata.update_plugin_metadata(
                    "demo-alert",
                    {"description": "第二版介绍"},
                    actor=updater,
                )
                manifest = json.loads(
                    (source / "module.json").read_text(encoding="utf-8")
                )
                self.assertEqual(manifest["created_by"], creator)
                self.assertEqual(manifest["updated_by"], updater)
                self.assertEqual(manifest["owner"], "创建人")

                metadata = update_registry.call_args.args[1]
                self.assertEqual(metadata["created_by"], creator)
                self.assertEqual(metadata["updated_by"], updater)


if __name__ == "__main__":
    unittest.main()
