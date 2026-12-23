"""生成应用·插件开发套件下载包。"""
from __future__ import annotations

import io
import os
import zipfile
from pathlib import Path

PROJECT_ROOT = Path(os.getenv("JXSPACE_PROJECT_DIR", "/app/project"))

START_HERE = """# JXSpace 插件开发工具包

本压缩包包含：

- `template/`：可直接修改和上传的 FastAPI 插件模板；
- `guides/`：当前系统开发指南；
- `guides/插件热发布与运行规范.md`：版本、回滚和容器发布规范。

## 推荐流程：通过页面上传（无需手动复制到主系统）

1. 解压工具包，在本地把 `template/` 复制一份作为插件工作目录。
2. 修改 `module.json` 的 `id`、名称、部门、图标和页面路径；不要添加权限点。
3. 在 `app/` 中实现 `/health`、`/meta` 和 `/api/<plugin-id>/*`。
4. `platform` 页面放在 `web/<route>/page.tsx`。
5. 在本地插件目录运行模板测试并检查 Dockerfile。
6. 进入“系统管理 → 应用·插件 → Add”，选择“上传插件文件夹”或
   “上传插件压缩包（推荐 ZIP）”。压缩包支持 ZIP、RAR、7Z、TAR 和 TAR.GZ。
   上传文件和压缩包解压后的总大小上限均为 1GB。
   平台会递归查找 `module.json`，校验插件 ID，并自动复制到
   `services/<plugin-id>-service/`。不需要手动复制到主系统目录。
7. 上传只完成源码识别和导入。随后在应用列表中点击 `+` 执行构建、健康检查和安装。
8. `platform` 页面安装或更新后，平台会把页面源码同步到 `jxspace-web`；
   必须重建 `jxspace-web` 才能访问新页面。

安装后所有已登录门户用户都能使用该应用。创建人、更新人和发布人会从当前登录
账号自动记录，无需手写进 Manifest。

## 备选流程：直接在主仓库中开发

只有已经拿到 JXSpace 主仓库并直接修改主系统源码时，才需要把模板复制为
`services/<plugin-id>-service/`，再在“应用·插件 → Add → 重新扫描本地文件夹”
中识别。通过下载包开发时直接使用上面的页面上传流程即可。

不要在源码、压缩包或 Manifest 中保存 Token、密码和正式业务数据。
"""


def _add_directory(
    archive: zipfile.ZipFile,
    source: Path,
    archive_prefix: str,
) -> None:
    for file in sorted(source.rglob("*")):
        if not file.is_file() or file.is_symlink():
            continue
        relative = file.relative_to(source)
        if any(
            part in {".git", "node_modules", "__pycache__", ".next", ".venv"}
            or part.startswith(".env")
            for part in relative.parts
        ):
            continue
        archive.write(
            file,
            f"{archive_prefix}/{relative.as_posix()}",
        )


def build_plugin_kit_archive(
    project_root: Path | None = None,
) -> bytes:
    root = Path(project_root or PROJECT_ROOT)
    template = root / "services" / "_module-template"
    guides = root / "docs" / "development-guide"
    release_guide = root / "docs" / "插件热发布与运行规范.md"
    if not template.is_dir() or not guides.is_dir():
        raise FileNotFoundError("插件模板或开发指南不存在")

    output = io.BytesIO()
    with zipfile.ZipFile(
        output,
        "w",
        compression=zipfile.ZIP_DEFLATED,
    ) as archive:
        archive.writestr("jxspace-plugin-kit/START-HERE.md", START_HERE)
        _add_directory(
            archive,
            template,
            "jxspace-plugin-kit/template",
        )
        _add_directory(
            archive,
            guides,
            "jxspace-plugin-kit/guides",
        )
        if release_guide.is_file():
            archive.write(
                release_guide,
                "jxspace-plugin-kit/guides/插件热发布与运行规范.md",
            )
    return output.getvalue()
