"""校验自动生成的飞书 API 端点脚本：模块可导入、索引可构造请求、路径无残留占位符。"""

from __future__ import annotations

import importlib
import pkgutil

import pytest

import feishu_api


def _endpoint_modules() -> list[str]:
    names = []
    for info in pkgutil.iter_modules(feishu_api.__path__):
        if info.name.endswith("_endpoints") and info.name != "attendance_endpoints":
            names.append(info.name)
    return sorted(names)


ENDPOINT_MODULES = _endpoint_modules()


def test_generated_modules_exist():
    assert ENDPOINT_MODULES, "未发现自动生成的 *_endpoints.py"
    assert "contact_endpoints" in ENDPOINT_MODULES
    assert "approval_endpoints" in ENDPOINT_MODULES


@pytest.mark.parametrize("module_name", ENDPOINT_MODULES)
def test_api_index_builds_requests(module_name: str):
    module = importlib.import_module(f"feishu_api.{module_name}")
    groups = [
        obj
        for obj in vars(module).values()
        if isinstance(obj, type)
        and hasattr(obj, "api_index")
        and obj.__module__ == module.__name__
        and getattr(obj, "api_index", None)
    ]
    assert groups, f"{module_name} 缺少 EndpointGroup 子类"
    for group_cls in groups:
        group = group_cls()
        assert group.api_index, f"{group_cls.__name__} 索引为空"
        for key, spec in group.api_index.items():
            assert spec.method in {"GET", "POST", "PUT", "PATCH", "DELETE"}
            assert spec.path.startswith("/open-apis/")
            params = {
                part[1:]: "x"
                for part in spec.path.split("/")
                if part.startswith(":")
            }
            request = group.build(key, path_params=params or None)
            assert ":" not in request.path, f"{key} 路径存在未替换占位符"
            assert request.method == spec.method


@pytest.mark.parametrize("module_name", ENDPOINT_MODULES)
def test_module_methods_are_callable(module_name: str):
    module = importlib.import_module(f"feishu_api.{module_name}")
    groups = [
        obj
        for obj in vars(module).values()
        if isinstance(obj, type)
        and hasattr(obj, "api_index")
        and obj.__module__ == module.__name__
        and getattr(obj, "api_index", None)
    ]
    for group_cls in groups:
        group = group_cls()
        for key in group.api_index:
            method = getattr(group, key)
            assert callable(method)
