"""Parse and validate third-party permission manifests."""
from __future__ import annotations

import csv
import io
import json
import re
from dataclasses import dataclass, field
from typing import Any

PERMISSION_CODE_RE = re.compile(
    r"^(?:\*|[a-z][a-z0-9_-]*(?::[a-z0-9_*.-]+){1,3})$"
)
APP_CODE_RE = re.compile(r"^[a-z][a-z0-9_-]{0,63}$")
ALLOWED_TYPES = {"module", "menu", "button", "api", "field"}
ALLOWED_METHODS = {"GET", "POST", "PUT", "PATCH", "DELETE", "*"}


@dataclass
class ParsedPermission:
    code: str
    name: str
    perm_type: str
    module: str
    resource: str
    action: str
    description: str | None = None
    http_method: str | None = None
    path_pattern: str | None = None
    sort_order: int = 0


@dataclass
class ParsedManifest:
    app_code: str
    app_name: str
    permissions: list[ParsedPermission] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)


def _split_code(code: str) -> tuple[str, str, str]:
    parts = code.split(":")
    if len(parts) < 3:
        raise ValueError("权限编码必须至少包含“应用:资源:动作”三段")
    return parts[0], parts[1], ":".join(parts[2:])


def _clean(value: Any) -> str:
    return "" if value is None else str(value).strip()


def _parse_item(
    raw: dict[str, Any],
    index: int,
    expected_app_code: str | None,
) -> tuple[ParsedPermission | None, list[str]]:
    errors: list[str] = []
    label = f"第 {index} 条权限"
    code = _clean(raw.get("code")).lower()
    name = _clean(raw.get("name") or raw.get("perm_name"))
    if not code:
        errors.append(f"{label}：缺少 code")
    elif not PERMISSION_CODE_RE.fullmatch(code):
        errors.append(f"{label}：code 格式非法（{code}）")

    module = resource = action = ""
    if code and not errors:
        try:
            module, resource, action = _split_code(code)
        except ValueError as exc:
            errors.append(f"{label}：{exc}")

    if expected_app_code and module and module != expected_app_code:
        errors.append(
            f"{label}：code 命名空间 {module} 与 app_code "
            f"{expected_app_code} 不一致"
        )
    if not name:
        errors.append(f"{label}：缺少 name")
    elif len(name) > 100:
        errors.append(f"{label}：name 超过 100 个字符")

    perm_type = (_clean(raw.get("type") or raw.get("perm_type")) or "api").lower()
    if perm_type not in ALLOWED_TYPES:
        errors.append(
            f"{label}：type 必须是 {', '.join(sorted(ALLOWED_TYPES))} 之一"
        )

    supplied_module = _clean(raw.get("module")).lower()
    supplied_resource = _clean(raw.get("resource")).lower()
    supplied_action = _clean(raw.get("action")).lower()
    if supplied_module and supplied_module != module:
        errors.append(f"{label}：module 与 code 中的应用段不一致")
    if supplied_resource and supplied_resource != resource:
        errors.append(f"{label}：resource 与 code 中的资源段不一致")
    if supplied_action and supplied_action != action:
        errors.append(f"{label}：action 与 code 中的动作段不一致")

    description = _clean(raw.get("description")) or None
    if description and len(description) > 500:
        errors.append(f"{label}：description 超过 500 个字符")
    http_method = _clean(raw.get("http_method") or raw.get("httpMethod")).upper() or None
    if http_method and http_method not in ALLOWED_METHODS:
        errors.append(
            f"{label}：http_method 必须是 {', '.join(sorted(ALLOWED_METHODS))} 之一"
        )
    path_pattern = _clean(raw.get("path_pattern") or raw.get("pathPattern")) or None
    if path_pattern and len(path_pattern) > 200:
        errors.append(f"{label}：path_pattern 超过 200 个字符")

    sort_order_raw = raw.get("sort_order", raw.get("sortOrder", 0))
    try:
        sort_order = int(sort_order_raw or 0)
    except (TypeError, ValueError):
        errors.append(f"{label}：sort_order 必须是整数")
        sort_order = 0

    if errors:
        return None, errors
    return (
        ParsedPermission(
            code=code,
            name=name,
            perm_type=perm_type,
            module=module,
            resource=resource,
            action=action,
            description=description,
            http_method=http_method,
            path_pattern=path_pattern,
            sort_order=sort_order,
        ),
        [],
    )


def _parse_json(content: str) -> ParsedManifest:
    try:
        payload = json.loads(content)
    except json.JSONDecodeError as exc:
        raise ValueError(
            f"JSON 格式错误：第 {exc.lineno} 行第 {exc.colno} 列"
        ) from exc
    if not isinstance(payload, dict):
        raise ValueError("JSON 根节点必须是对象，不能直接使用数组")
    schema_version = _clean(payload.get("schema_version"))
    if schema_version and schema_version != "1.0":
        raise ValueError("schema_version 当前仅支持 1.0")
    app_code = _clean(payload.get("app_code")).lower()
    app_name = _clean(payload.get("app_name"))
    if not APP_CODE_RE.fullmatch(app_code):
        raise ValueError("app_code 格式非法，必须使用小写字母开头的英文编码")
    if not app_name:
        raise ValueError("缺少 app_name")
    raw_items = payload.get("permissions")
    if not isinstance(raw_items, list) or not raw_items:
        raise ValueError("permissions 必须是非空数组")
    if len(raw_items) > 2000:
        raise ValueError("单次最多导入 2000 条权限")

    manifest = ParsedManifest(app_code=app_code, app_name=app_name)
    seen: set[str] = set()
    for index, raw in enumerate(raw_items, start=1):
        if not isinstance(raw, dict):
            manifest.errors.append(f"第 {index} 条权限：必须是对象")
            continue
        item, errors = _parse_item(raw, index, app_code)
        manifest.errors.extend(errors)
        if item is None:
            continue
        if item.code in seen:
            manifest.errors.append(f"第 {index} 条权限：code 在文件中重复（{item.code}）")
            continue
        seen.add(item.code)
        manifest.permissions.append(item)
    return manifest


def _parse_csv(content: str) -> ParsedManifest:
    text = content.lstrip("\ufeff")
    reader = csv.DictReader(io.StringIO(text))
    if not reader.fieldnames:
        raise ValueError("CSV 缺少表头")
    normalized = {_clean(name).lower() for name in reader.fieldnames}
    required = {"code", "name"}
    missing = required - normalized
    if missing:
        raise ValueError(f"CSV 缺少必填列：{', '.join(sorted(missing))}")

    rows = list(reader)
    if not rows:
        raise ValueError("CSV 没有权限数据")
    if len(rows) > 2000:
        raise ValueError("单次最多导入 2000 条权限")

    first_code = _clean(rows[0].get("code")).lower()
    try:
        app_code, _, _ = _split_code(first_code)
    except ValueError as exc:
        raise ValueError(f"无法从首条权限推导 app_code：{exc}") from exc
    if not APP_CODE_RE.fullmatch(app_code):
        raise ValueError("CSV 权限编码中的应用段格式非法")

    manifest = ParsedManifest(app_code=app_code, app_name=app_code)
    seen: set[str] = set()
    for index, raw in enumerate(rows, start=2):
        item, errors = _parse_item(
            {str(key).strip().lower(): value for key, value in raw.items() if key},
            index,
            app_code,
        )
        manifest.errors.extend(errors)
        if item is None:
            continue
        if item.code in seen:
            manifest.errors.append(f"第 {index} 行：code 在文件中重复（{item.code}）")
            continue
        seen.add(item.code)
        manifest.permissions.append(item)
    return manifest


def parse_permission_manifest(
    content: str, import_format: str = "auto"
) -> ParsedManifest:
    stripped = content.strip()
    if not stripped:
        raise ValueError("导入内容为空")
    selected = import_format
    if selected == "auto":
        selected = "json" if stripped.startswith("{") else "csv"
    if selected == "json":
        return _parse_json(stripped)
    return _parse_csv(stripped)
