"""插件源码导入：本地归档、文件夹文件和受控 Git 稀疏检出。"""
from __future__ import annotations

import io
import json
import os
import re
import shutil
import subprocess
import tempfile
import threading
import zipfile
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from typing import Any, BinaryIO

from .catalog import MODULE_ID_PATTERN

PROJECT_ROOT = Path(os.getenv("JXSPACE_PROJECT_DIR", "/app/project"))
SOURCE_ROOT = Path(
    os.getenv("JXSPACE_MODULE_SOURCE_ROOT", PROJECT_ROOT / "services")
)
DATA_ROOT = Path(
    os.getenv("JXSPACE_DATA_DIR", PROJECT_ROOT / "jxspace-framework")
)
MAX_IMPORT_BYTES = int(
    os.getenv("JXSPACE_PLUGIN_IMPORT_MAX_BYTES", str(1024 * 1024 * 1024))
)
MAX_IMPORT_FILES = int(
    os.getenv("JXSPACE_PLUGIN_IMPORT_MAX_FILES", "2000")
)
MAX_ARCHIVE_LIST_BYTES = 16 * 1024 * 1024
ARCHIVE_TIMEOUT_SECONDS = int(
    os.getenv("JXSPACE_PLUGIN_ARCHIVE_TIMEOUT_SECONDS", "900")
)
STREAM_CHUNK_BYTES = 1024 * 1024
SUPPORTED_ARCHIVE_SUFFIXES = (".tar.gz", ".tgz", ".zip", ".rar", ".7z", ".tar")
MARKETPLACE_FILE = "plugin_marketplaces.json"
SOURCE_META_DIR = ".jxspace-source"
_CONFIG_LOCK = threading.RLock()


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _stream_size(source: BinaryIO) -> int:
    source.seek(0, io.SEEK_END)
    size = source.tell()
    source.seek(0)
    return size


def _copy_stream_limited(
    source: BinaryIO,
    destination: BinaryIO,
    *,
    limit: int,
    error_message: str,
) -> int:
    source.seek(0)
    copied = 0
    while True:
        chunk = source.read(STREAM_CHUNK_BYTES)
        if not chunk:
            return copied
        copied += len(chunk)
        if copied > limit:
            raise ValueError(error_message)
        destination.write(chunk)


def _safe_relative(raw: str) -> Path:
    normalized = raw.replace("\\", "/").strip()
    while normalized.startswith("./"):
        normalized = normalized[2:]
    if not normalized:
        raise ValueError("导入文件缺少相对路径")
    if re.match(r"^[A-Za-z]:", normalized):
        raise ValueError(f"导入路径越界: {raw}")
    path = PurePosixPath(normalized)
    if path.is_absolute() or ".." in path.parts:
        raise ValueError(f"导入路径越界: {raw}")
    return Path(*path.parts)


def is_supported_archive(filename: str) -> bool:
    clean = filename.strip().lower()
    return any(clean.endswith(suffix) for suffix in SUPPORTED_ARCHIVE_SUFFIXES)


def _zip_member_is_directory(member: zipfile.ZipInfo) -> bool:
    return member.orig_filename.replace("\\", "/").endswith("/")


def _should_copy(relative: Path) -> bool:
    return not any(
        part in {".git", "node_modules", "__pycache__", ".venv", "venv"}
        or part.startswith(".env")
        for part in relative.parts
    )


def _find_manifest_directories(root: Path) -> list[Path]:
    return sorted(
        {
            path.parent
            for path in root.rglob("module.json")
            if path.is_file() and _should_copy(path.relative_to(root))
        }
    )


def _manifest_for(directory: Path) -> dict[str, Any]:
    path = directory / "module.json"
    try:
        manifest = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ValueError(f"{path} 不是有效的 module.json") from exc
    plugin_id = str(manifest.get("id") or "").strip()
    if not MODULE_ID_PATTERN.fullmatch(plugin_id):
        raise ValueError("module.json.id 必须为小写中划线格式")
    if not str(manifest.get("name") or "").strip():
        raise ValueError("module.json.name 不能为空")
    return manifest


def _normalize_wheel_file(path: Path) -> None:
    """修复 Windows 打包工具写入反斜杠路径的 vendored wheel。"""
    normalized_path: Path | None = None
    try:
        with zipfile.ZipFile(path, "r") as source:
            entries = source.infolist()
            if not any("\\" in entry.orig_filename for entry in entries):
                return

            fd, temp_name = tempfile.mkstemp(
                prefix=f".{path.name}.",
                suffix=".tmp",
                dir=path.parent,
            )
            os.close(fd)
            normalized_path = Path(temp_name)
            with zipfile.ZipFile(normalized_path, "w") as target:
                target.comment = source.comment
                for original in entries:
                    raw_name = original.orig_filename.replace("\\", "/")
                    wheel_path = PurePosixPath(raw_name)
                    if (
                        not raw_name
                        or wheel_path.is_absolute()
                        or ".." in wheel_path.parts
                    ):
                        raise ValueError(
                            f"插件内置 wheel 包含越界路径: {path.name}"
                        )
                    info = zipfile.ZipInfo(
                        raw_name,
                        date_time=original.date_time,
                    )
                    info.compress_type = original.compress_type
                    info.comment = original.comment
                    info.create_system = original.create_system
                    info.external_attr = original.external_attr
                    info.internal_attr = original.internal_attr
                    content = (
                        b""
                        if raw_name.endswith("/")
                        else source.read(original)
                    )
                    if raw_name.lower().endswith("/record"):
                        content = content.replace(b"\\", b"/")
                    target.writestr(info, content)
        os.replace(normalized_path, path)
    except zipfile.BadZipFile:
        # 非有效 ZIP 的 wheel 保持原样，由后续 pip 构建报告确切错误。
        return
    finally:
        if normalized_path is not None:
            normalized_path.unlink(missing_ok=True)


def _copy_plugin_tree(source: Path, target: Path) -> None:
    target.mkdir(parents=True, exist_ok=True)
    for file in sorted(source.rglob("*")):
        if not file.is_file() or file.is_symlink():
            continue
        relative = file.relative_to(source)
        if not _should_copy(relative):
            continue
        destination = target / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(file, destination)
        if destination.suffix.lower() == ".whl":
            _normalize_wheel_file(destination)


def _write_source_metadata(
    plugin_id: str,
    *,
    actor: dict[str, Any] | None = None,
    kind: str,
    source: str = "",
    ref: str = "",
    commit: str = "",
    sparse_paths: list[str] | None = None,
) -> None:
    metadata_dir = SOURCE_ROOT / SOURCE_META_DIR
    metadata_dir.mkdir(parents=True, exist_ok=True)
    existing = read_source_metadata(plugin_id)
    actor_data = dict(actor or {})
    payload = {
        "plugin_id": plugin_id,
        "created_by": existing.get("created_by") or actor_data,
        "updated_by": actor_data,
        "source_kind": kind,
        "source": source,
        "git_ref": ref,
        "commit": commit,
        "sparse_paths": sparse_paths or [],
        "imported_at": _utc_now(),
    }
    (metadata_dir / f"{plugin_id}.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def read_source_metadata(plugin_id: str) -> dict[str, Any]:
    path = SOURCE_ROOT / SOURCE_META_DIR / f"{plugin_id}.json"
    if not path.is_file():
        return {"source_kind": "local"}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {"source_kind": "local"}
    except (OSError, ValueError):
        return {"source_kind": "local"}


def _import_roots(
    roots: list[Path],
    *,
    actor: dict[str, Any] | None = None,
    overwrite: bool,
    source_kind: str,
    source: str = "",
    ref: str = "",
    commit: str = "",
    sparse_paths: list[str] | None = None,
) -> list[dict[str, Any]]:
    if not roots:
        raise ValueError("未找到包含 module.json 的插件目录")
    imported: list[dict[str, Any]] = []
    for root in roots:
        manifest = _manifest_for(root)
        plugin_id = str(manifest["id"]).strip()
        destination = SOURCE_ROOT / f"{plugin_id}-service"
        if destination.exists() and not overwrite:
            raise ValueError(
                f"插件 {plugin_id} 的源码目录已存在；更新时请勾选覆盖"
            )
        _copy_plugin_tree(root, destination)
        _write_source_metadata(
            plugin_id,
            actor=actor,
            kind=source_kind,
            source=source,
            ref=ref,
            commit=commit,
            sparse_paths=sparse_paths,
        )
        imported.append(
            {
                "id": plugin_id,
                "name": manifest.get("name"),
                "version": manifest.get("version", "1.0.0"),
                "destination": str(destination),
                "source_kind": source_kind,
            }
        )
    return imported


def import_zip(
    data: bytes,
    *,
    actor: dict[str, Any] | None = None,
    overwrite: bool = False,
) -> list[dict[str, Any]]:
    return _import_zip_stream(
        io.BytesIO(data),
        input_size=len(data),
        actor=actor,
        overwrite=overwrite,
    )


def _import_zip_stream(
    source: BinaryIO,
    *,
    input_size: int,
    actor: dict[str, Any] | None = None,
    overwrite: bool = False,
) -> list[dict[str, Any]]:
    if not input_size or input_size > MAX_IMPORT_BYTES:
        raise ValueError("插件压缩包为空或超过大小限制")
    # 使用显式 ZipFile，避免盲解压路径和超大压缩炸弹。
    with tempfile.TemporaryDirectory(prefix="jxspace-plugin-zip-") as temp_name:
        temp = Path(temp_name)
        try:
            source.seek(0)
            with zipfile.ZipFile(source) as archive:
                members = archive.infolist()
                if len(members) > MAX_IMPORT_FILES:
                    raise ValueError("插件压缩包文件数量超过限制")
                total = sum(member.file_size for member in members)
                if total > MAX_IMPORT_BYTES:
                    raise ValueError("插件压缩包解压后超过大小限制")
                for member in members:
                    if _zip_member_is_directory(member):
                        continue
                    relative = _safe_relative(member.filename)
                    if not _should_copy(relative):
                        continue
                    target = temp / relative
                    target.parent.mkdir(parents=True, exist_ok=True)
                    with archive.open(member) as source, target.open(
                        "wb"
                    ) as destination:
                        shutil.copyfileobj(source, destination)
        except zipfile.BadZipFile as exc:
            raise ValueError("上传文件不是有效的 ZIP 压缩包") from exc
        except NotADirectoryError as exc:
            raise ValueError("ZIP 内存在同名的文件与目录，无法安全解压") from exc
        return _import_roots(
            _find_manifest_directories(temp),
            actor=actor,
            overwrite=overwrite,
            source_kind="upload",
        )


def _find_bsdtar() -> str:
    configured = os.getenv("JXSPACE_ARCHIVE_TOOL", "").strip()
    candidates = [configured] if configured else ["bsdtar", "tar"]
    for candidate in candidates:
        resolved = shutil.which(candidate)
        if not resolved:
            continue
        try:
            probe = subprocess.run(
                [resolved, "--version"],
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                timeout=10,
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired):
            continue
        if b"bsdtar" in probe.stdout.lower():
            return resolved
    raise RuntimeError(
        "服务器缺少 bsdtar/libarchive，无法导入 RAR、7Z 或 TAR 压缩包"
    )


def _run_bsdtar(args: list[str], *, max_stdout: int | None = None) -> bytes:
    tool = _find_bsdtar()
    try:
        completed = subprocess.run(
            [tool, *args],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=ARCHIVE_TIMEOUT_SECONDS,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise ValueError("读取压缩包超时") from exc
    except OSError as exc:
        raise RuntimeError("无法启动压缩包解析工具") from exc
    if completed.returncode != 0:
        raise ValueError("上传文件不是有效的压缩包或压缩包已损坏")
    if max_stdout is not None and len(completed.stdout) > max_stdout:
        raise ValueError("压缩包目录信息超过大小限制")
    return completed.stdout


def _decode_archive_names(raw: bytes) -> list[str]:
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ValueError("压缩包中的文件名必须使用 UTF-8 编码") from exc
    return text.splitlines()


def _validate_archive_entries(names: list[str], details_raw: bytes) -> None:
    if len(names) > MAX_IMPORT_FILES:
        raise ValueError("压缩包文件数量超过限制")
    # 详情中的本地化日期不参与解析；文件名以单独的 -tf 列表为准。
    detail_lines = details_raw.decode("utf-8", errors="replace").splitlines()
    if len(detail_lines) != len(names):
        raise ValueError("压缩包目录结构无法安全识别")

    total = 0
    detail_pattern = re.compile(
        r"^(?P<kind>\S)\S*\s+\d+\s+\S+\s+\S+\s+(?P<size>\d+)\s+\S+\s+\S+\s+\S+\s+.+$"
    )
    for name, detail in zip(names, detail_lines, strict=True):
        relative = _safe_relative(name)
        if relative == Path("."):
            continue
        match = detail_pattern.fullmatch(detail)
        if not match:
            raise ValueError("压缩包目录结构无法安全识别")
        kind = match.group("kind")
        if kind not in {"-", "d"}:
            raise ValueError("压缩包不能包含符号链接或特殊设备文件")
        if kind == "-":
            total += int(match.group("size"))
            if total > MAX_IMPORT_BYTES:
                raise ValueError("压缩包解压后超过大小限制")


def _validate_extracted_tree(root: Path) -> None:
    count = 0
    total = 0
    for path in root.rglob("*"):
        if path.is_symlink():
            raise ValueError("压缩包不能包含符号链接")
        count += 1
        if count > MAX_IMPORT_FILES:
            raise ValueError("压缩包文件数量超过限制")
        if path.is_file():
            total += path.stat().st_size
            if total > MAX_IMPORT_BYTES:
                raise ValueError("压缩包解压后超过大小限制")


def import_archive(
    data: bytes,
    filename: str,
    *,
    actor: dict[str, Any] | None = None,
    overwrite: bool = False,
) -> list[dict[str, Any]]:
    return import_archive_stream(
        io.BytesIO(data),
        filename,
        input_size=len(data),
        actor=actor,
        overwrite=overwrite,
    )


def import_archive_stream(
    source: BinaryIO,
    filename: str,
    *,
    input_size: int | None = None,
    actor: dict[str, Any] | None = None,
    overwrite: bool = False,
) -> list[dict[str, Any]]:
    clean_name = filename.strip().lower()
    if not is_supported_archive(clean_name):
        raise ValueError("仅支持 ZIP、RAR、7Z、TAR 和 TAR.GZ 压缩包")
    size = _stream_size(source) if input_size is None else input_size
    if not size or size > MAX_IMPORT_BYTES:
        raise ValueError("插件压缩包为空或超过大小限制")
    if clean_name.endswith(".zip"):
        return _import_zip_stream(
            source,
            input_size=size,
            actor=actor,
            overwrite=overwrite,
        )

    with tempfile.TemporaryDirectory(prefix="jxspace-plugin-archive-") as temp_name:
        temp = Path(temp_name)
        archive_path = temp / "upload.archive"
        with archive_path.open("wb") as destination:
            _copy_stream_limited(
                source,
                destination,
                limit=MAX_IMPORT_BYTES,
                error_message="插件压缩包为空或超过大小限制",
            )

        raw_names = _run_bsdtar(
            ["-tf", str(archive_path)],
            max_stdout=MAX_ARCHIVE_LIST_BYTES,
        )
        names = _decode_archive_names(raw_names)
        raw_details = _run_bsdtar(
            ["--numeric-owner", "-tvf", str(archive_path)],
            max_stdout=MAX_ARCHIVE_LIST_BYTES,
        )
        _validate_archive_entries(names, raw_details)

        output = temp / "extracted"
        output.mkdir()
        _run_bsdtar(
            [
                "-xf",
                str(archive_path),
                "-C",
                str(output),
                "--no-same-owner",
            ],
            max_stdout=MAX_ARCHIVE_LIST_BYTES,
        )
        _validate_extracted_tree(output)
        return _import_roots(
            _find_manifest_directories(output),
            actor=actor,
            overwrite=overwrite,
            source_kind="upload",
        )


def import_file_map(
    files: list[tuple[str, bytes]],
    *,
    actor: dict[str, Any] | None = None,
    overwrite: bool = False,
) -> list[dict[str, Any]]:
    return import_file_streams(
        [(raw_path, io.BytesIO(content)) for raw_path, content in files],
        actor=actor,
        overwrite=overwrite,
    )


def import_file_streams(
    files: list[tuple[str, BinaryIO]],
    *,
    actor: dict[str, Any] | None = None,
    overwrite: bool = False,
) -> list[dict[str, Any]]:
    if not files:
        raise ValueError("没有收到插件文件")
    if len(files) > MAX_IMPORT_FILES:
        raise ValueError("插件文件数量超过限制")
    with tempfile.TemporaryDirectory(prefix="jxspace-plugin-files-") as temp_name:
        temp = Path(temp_name)
        total = 0
        for raw_path, source in files:
            relative = _safe_relative(raw_path)
            if not _should_copy(relative):
                continue
            target = temp / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            with target.open("wb") as destination:
                total += _copy_stream_limited(
                    source,
                    destination,
                    limit=MAX_IMPORT_BYTES - total,
                    error_message="插件文件夹超过大小限制",
                )
        return _import_roots(
            _find_manifest_directories(temp),
            actor=actor,
            overwrite=overwrite,
            source_kind="upload",
        )


def _normalize_git_source(source: str) -> str:
    clean = source.strip()
    if not clean:
        raise ValueError("Git Source 不能为空")
    if re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", clean):
        return f"https://github.com/{clean}.git"
    if clean.startswith(("https://", "http://", "ssh://", "git@")):
        return clean
    raise ValueError("Git Source 只支持 owner/repo、HTTPS、SSH 或 git@ 地址")


def _normalize_git_ref(ref: str) -> str:
    clean = (ref or "main").strip()
    if (
        not clean
        or clean.startswith("-")
        or not re.fullmatch(r"[A-Za-z0-9._/-]+", clean)
    ):
        raise ValueError("Git ref 不合法")
    return clean


def _normalize_sparse_paths(raw: str | list[str]) -> list[str]:
    if isinstance(raw, str):
        items = [
            item.strip()
            for item in re.split(r"[\n,]+", raw)
            if item.strip()
        ]
    else:
        items = [str(item).strip() for item in raw if str(item).strip()]
    normalized = []
    for item in items:
        relative = _safe_relative(item)
        normalized.append(relative.as_posix())
    return list(dict.fromkeys(normalized))


def _run_git(arguments: list[str], *, cwd: Path | None = None) -> str:
    from .git_proxy import git_proxy_environment

    command = ["git"]
    if cwd is not None:
        command.extend(["-C", str(cwd)])
    command.extend(arguments)
    environment = os.environ.copy()
    environment.update(git_proxy_environment())
    try:
        completed = subprocess.run(
            command,
            cwd=str(cwd) if cwd else None,
            capture_output=True,
            text=True,
            timeout=180,
            check=True,
            env=environment,
        )
        return completed.stdout.strip()
    except FileNotFoundError as exc:
        raise RuntimeError("服务端未安装 git") from exc
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError("Git 检出超时") from exc
    except subprocess.CalledProcessError as exc:
        # 不回传原始 stderr，避免仓库 URL 中可能包含的凭据进入接口响应。
        raise RuntimeError(f"Git 操作失败，退出码 {exc.returncode}") from exc


def import_git(
    *,
    actor: dict[str, Any] | None = None,
    source: str,
    git_ref: str = "main",
    sparse_paths: str | list[str] = "",
    overwrite: bool = False,
    marketplace_name: str = "",
) -> dict[str, Any]:
    repository = _normalize_git_source(source)
    ref = _normalize_git_ref(git_ref)
    paths = _normalize_sparse_paths(sparse_paths)
    with tempfile.TemporaryDirectory(prefix="jxspace-plugin-git-") as temp_name:
        temp = Path(temp_name)
        _run_git(
            [
                "clone",
                "--filter=blob:none",
                "--no-checkout",
                repository,
                str(temp),
            ]
        )
        if paths:
            _run_git(["sparse-checkout", "init", "--cone"], cwd=temp)
            _run_git(["sparse-checkout", "set", *paths], cwd=temp)
        _run_git(["checkout", ref], cwd=temp)
        commit = _run_git(["rev-parse", "HEAD"], cwd=temp)

        search_roots = [temp / path for path in paths] if paths else [temp]
        manifest_roots: list[Path] = []
        for search_root in search_roots:
            if search_root.is_file():
                search_root = search_root.parent
            if search_root.is_dir():
                manifest_roots.extend(_find_manifest_directories(search_root))
        manifest_roots = sorted(set(manifest_roots))
        imported = _import_roots(
            manifest_roots,
            actor=actor,
            overwrite=overwrite,
            source_kind="git",
            source=repository,
            ref=ref,
            commit=commit,
            sparse_paths=paths,
        )
        record_marketplace(
            name=marketplace_name.strip(),
            source=repository,
            git_ref=ref,
            sparse_paths=paths,
            commit=commit,
            plugin_ids=[item["id"] for item in imported],
        )
        return {
            "ok": True,
            "source": repository,
            "git_ref": ref,
            "commit": commit,
            "sparse_paths": paths,
            "imported": imported,
        }


def list_marketplaces() -> list[dict[str, Any]]:
    path = DATA_ROOT / MARKETPLACE_FILE
    if not path.is_file():
        return []
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
        return payload if isinstance(payload, list) else []
    except (OSError, ValueError):
        return []


def record_marketplace(
    *,
    name: str = "",
    source: str,
    git_ref: str,
    sparse_paths: list[str],
    commit: str,
    plugin_ids: list[str],
) -> None:
    with _CONFIG_LOCK:
        entries = list_marketplaces()
        entries = [
            item
            for item in entries
            if not (
                item.get("source") == source
                and item.get("git_ref") == git_ref
                and item.get("sparse_paths") == sparse_paths
            )
        ]
        entries.append(
            {
                "name": name,
                "source": source,
                "git_ref": git_ref,
                "sparse_paths": sparse_paths,
                "commit": commit,
                "plugin_ids": plugin_ids,
                "synced_at": _utc_now(),
            }
        )
        DATA_ROOT.mkdir(parents=True, exist_ok=True)
        (DATA_ROOT / MARKETPLACE_FILE).write_text(
            json.dumps(entries, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
