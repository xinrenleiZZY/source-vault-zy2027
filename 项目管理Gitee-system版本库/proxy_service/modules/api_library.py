# -*- coding: utf-8 -*-
"""
API 接口库 — 存储已添加可调用的领星接口

每条接口记录：
  {
    "id": "唯一id",
    "name": "接口名称（如：在线商品列表）",
    "url": "https://gw.lingxingerp.com/listing-api/api/product/showOnline",
    "method": "POST",
    "params": {"offset": 0, "length": 200, ...},   # 默认参数模板
    "description": "接口说明",
    "nav_note": "接口导航备注（如：产品-产品管理）",
    "source": "manual | deepseek",   # 手动 / AI解析
    "kind": "web | mcp",             # 接口类型：网页 API / MCP 工具
    "meta": {...},                   # 附加信息（MCP: tool/auth_header/auth_value/server_kind）
    "created_at": "..."
  }

存储：Redis list（lx:api_lib）+ 内存降级；每条一个 hash key 方便单独管理。

预置：seed_default_apis() 启动时调用，按 名称+URL 幂等写入（已存在默认跳过，不覆盖用户修改）。
"""
import hashlib
import json
import logging
import time
import uuid

from . import storage

logger = logging.getLogger(__name__)

_LIB_INDEX = "lx:api_lib_index"          # 接口 id 列表
_LIB_KEY = "lx:api_lib:{api_id}"         # 接口详情


def _new_id(name: str) -> str:
    return hashlib.md5(f"{name}-{uuid.uuid4().hex[:6]}".encode("utf-8")).hexdigest()[:12]


def add_api(name: str, url: str, method: str = "POST", params: dict = None,
            description: str = "", source: str = "manual",
            kind: str = "web", meta: dict = None,
            nav_note: str = "") -> dict:
    """添加接口到库；同名+同 URL 视为更新（保留原 id，避免 key 与内部 id 不一致）"""
    if not name or not url:
        raise ValueError("接口名称和 URL 必填")
    new_id = _new_id(name)
    kind = (kind or "web").strip().lower() or "web"
    api = {
        "id": new_id,
        "name": name.strip(),
        "url": url.strip(),
        "method": (method or "POST").upper(),
        "params": params or {},
        "description": (description or "").strip(),
        "nav_note": (nav_note or "").strip(),
        "source": source,
        "kind": kind,
        "meta": meta or {},
        "created_at": time.strftime("%Y-%m-%d %H:%M:%S"),
    }
    # 去重按 name+url：命中则原地更新，保留原 id
    idx = storage.get_list(_LIB_INDEX) or []
    for aid in idx:
        old = storage.get_json(_LIB_KEY.format(api_id=aid))
        if old and old.get("name") == api["name"] and old.get("url") == api["url"]:
            api["id"] = aid
            storage.set_json(_LIB_KEY.format(api_id=aid), api)
            if aid != new_id:
                storage.delete_key(_LIB_KEY.format(api_id=new_id))  # 清掉多余的临时 key
            logger.info(f"接口库已更新: {api['name']}")
            return api
    idx.insert(0, api["id"])
    storage.set_list(_LIB_INDEX, idx)
    storage.set_json(_LIB_KEY.format(api_id=api["id"]), api)
    logger.info(f"接口库已添加: {api['name']} ({api['url']})")
    return api


def list_apis() -> list:
    idx = storage.get_list(_LIB_INDEX) or []
    apis = []
    for aid in idx:
        api = storage.get_json(_LIB_KEY.format(api_id=aid))
        if api:
            apis.append(api)
    return apis


def get_api(api_id: str) -> dict:
    api = storage.get_json(_LIB_KEY.format(api_id=api_id))
    if api is None:
        raise ValueError(f"接口 {api_id} 不存在")
    return api


def get_api_by_name(name: str) -> dict:
    for api in list_apis():
        if api.get("name") == name:
            return api
    raise ValueError(f"接口 {name} 不存在")


def update_api(api_id: str, name: str = None, url: str = None, method: str = None,
               params: dict = None, description: str = None,
               kind: str = None, meta: dict = None,
               nav_note: str = None) -> dict:
    """更新接口定义（可只改部分字段）"""
    api = get_api(api_id)
    if name is not None:
        if not str(name).strip():
            raise ValueError("接口名称不能为空")
        api["name"] = str(name).strip()
    if url is not None:
        if not str(url).strip():
            raise ValueError("接口 URL 不能为空")
        api["url"] = str(url).strip()
    if method is not None:
        api["method"] = str(method).upper()
    if params is not None:
        api["params"] = params if isinstance(params, dict) else {}
    if description is not None:
        api["description"] = str(description).strip()
    if nav_note is not None:
        api["nav_note"] = str(nav_note).strip()
    if kind is not None:
        api["kind"] = str(kind).strip().lower() or "web"
    if meta is not None:
        api["meta"] = meta if isinstance(meta, dict) else {}
    storage.set_json(_LIB_KEY.format(api_id=api_id), api)
    logger.info(f"接口库已更新: {api['name']} ({api['url']})")
    return api


def delete_api(api_id: str) -> bool:
    storage.delete_key(_LIB_KEY.format(api_id=api_id))
    idx = storage.get_list(_LIB_INDEX) or []
    storage.set_list(_LIB_INDEX, [aid for aid in idx if aid != api_id])
    logger.info(f"接口库已删除: {api_id}")
    return True


def count() -> int:
    return len(storage.get_list(_LIB_INDEX) or [])


def seed_default_apis(apis: list = None, overwrite: bool = False) -> dict:
    """预置接口库（默认种子见 api_seed.DEFAULT_APIS，来自两份需求文档）。

    幂等：按 名称+URL 去重；已存在且 overwrite=False 时跳过（保留用户修改）。
    Returns: {"added": [...], "updated": [...], "skipped": [...]}
    """
    from . import api_seed
    apis = apis if apis is not None else api_seed.DEFAULT_APIS
    existing = {(a.get("name"), a.get("url")) for a in list_apis()}
    added, updated, skipped = [], [], []
    for item in apis:
        if not isinstance(item, dict) or not item.get("name") or not item.get("url"):
            continue
        key = (item["name"].strip(), item["url"].strip())
        if key in existing and not overwrite:
            skipped.append(item["name"])
            continue
        add_api(
            name=item["name"], url=item["url"],
            method=item.get("method", "POST"),
            params=item.get("params") or {},
            description=item.get("description", ""),
            source=str(item.get("source") or "manual"),
            kind=str(item.get("kind") or "web"),
            meta=item.get("meta") or {},
            nav_note=item.get("nav_note", ""),
        )
        (updated if key in existing else added).append(item["name"])
        existing.add(key)
    logger.info(f"接口库预置完成: 新增 {len(added)}，更新 {len(updated)}，跳过 {len(skipped)}")
    return {"added": added, "updated": updated, "skipped": skipped}
