import io
import unittest
import zipfile
from pathlib import Path

from app.core.plugin_kit import build_plugin_kit_archive


class PluginKitTests(unittest.TestCase):
    def test_plugin_kit_contains_template_and_guides(self) -> None:
        project_root = Path(__file__).resolve().parents[2]
        archive = build_plugin_kit_archive(project_root)

        with zipfile.ZipFile(io.BytesIO(archive)) as package:
            names = set(package.namelist())
            start_here = package.read(
                "jxspace-plugin-kit/START-HERE.md"
            ).decode("utf-8")
            template_readme = package.read(
                "jxspace-plugin-kit/template/README.md"
            ).decode("utf-8")

        self.assertIn("jxspace-plugin-kit/START-HERE.md", names)
        self.assertIn("jxspace-plugin-kit/template/module.json", names)
        self.assertIn("jxspace-plugin-kit/template/app/main.py", names)
        self.assertIn("jxspace-plugin-kit/template/tests/test_api.py", names)
        self.assertIn("jxspace-plugin-kit/guides/README.md", names)
        self.assertIn(
            "jxspace-plugin-kit/guides/02-plugin-development.md",
            names,
        )
        self.assertIn(
            "jxspace-plugin-kit/guides/插件热发布与运行规范.md",
            names,
        )
        self.assertTrue(
            all(not name.endswith("/.env") for name in names)
        )
        self.assertIn("上传插件文件夹", start_here)
        self.assertIn("上传插件压缩包（推荐 ZIP）", start_here)
        self.assertIn("ZIP、RAR、7Z、TAR 和 TAR.GZ", start_here)
        self.assertIn("无需手动复制", start_here)
        self.assertIn("推荐：本地修改后通过页面上传", template_readme)
        self.assertIn("上传插件文件夹", template_readme)


if __name__ == "__main__":
    unittest.main()
