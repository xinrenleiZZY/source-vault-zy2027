"""功能目录、搜索以及第三方模块注册和代理。"""
from __future__ import annotations

import os
import uuid
from typing import Any
from urllib.parse import urljoin

import requests
from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    Header,
    HTTPException,
    Query,
    Request,
    Response,
    UploadFile,
)
from starlette.concurrency import run_in_threadpool

from app.core.catalog import (
    all_modules,
    get_catalog_module,
    grouped_catalog,
    plugin_access_rules,
    register_external_module,
    search_catalog,
    unregister_external_module,
)
from app.core.git_proxy import (
    public_proxy_config,
    update_proxy_config,
)
from app.core.http import ModuleClient
from app.core.module_deployer import (
    MODULE_ADMIN_TOKEN,
    cleanup_releases,
    install_source_module,
    list_releases,
    list_source_modules,
    retire_release,
    rollback_release,
    uninstall_source_module,
)
from app.core.plugin_intake import (
    MAX_IMPORT_BYTES,
    import_file_map,
    import_git,
    import_zip,
    list_marketplaces,
)
from app.core.plugin_metadata import (
    get_plugin_detail,
    update_plugin_metadata,
)

router = APIRouter(tags=["功能目录与第三方模块"])
METHODS = ["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS", "HEAD"]


def require_module_admin(x_jxspace_admin_token: str | None = Header(default=None)) -> None:
    if not MODULE_ADMIN_TOKEN:
        raise HTTPException(
            status_code=503,
            detail="JXSPACE_MODULE_ADMIN_TOKEN 尚未配置，发布接口已禁用",
        )
    if x_jxspace_admin_token != MODULE_ADMIN_TOKEN:
        raise HTTPException(status_code=401, detail="模块管理认证失败")


@router.get("/api/catalog")
def catalog():
    """返回稳定的功能目录，不执行模块健康检查。"""
    return grouped_catalog()


@router.get("/api/plugin-access-map")
def plugin_access_map():
    """返回已注册插件的页面/API 权限规则，供门户鉴权中间件缓存。"""
    return {"rules": plugin_access_rules()}


@router.get("/api/search")
def search(
    q: str = Query(default="", max_length=100),
    limit: int = Query(default=30, ge=1, le=100),
):
    """搜索模块、页面和任务目录。"""
    return {
        "query": q,
        "results": search_catalog(q, limit=limit),
    }


@router.get("/api/plugin-registry")
def plugin_registry():
    return {
        "modules": [
            {
                key: value
                for key, value in module.items()
                if key not in {"service_url", "token_env", "url_env"}
            }
            for module in all_modules()
            if module.get("external")
        ]
    }


@router.get("/api/plugin-sources")
def plugin_sources():
    """列出 services/*-service 中可安装的源码模块。"""
    return {"modules": list_source_modules()}


@router.get("/api/plugin-releases/{module_id}")
def plugin_release_history(module_id: str):
    """查看插件的不可变版本、活动版本和退役记录。"""
    try:
        return list_releases(module_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/api/plugin-details/{module_id}")
def plugin_details(module_id: str):
    try:
        return get_plugin_detail(module_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.patch("/api/plugin-details/{module_id}")
def patch_plugin_details(
    module_id: str,
    payload: dict[str, Any],
    _: None = Depends(require_module_admin),
):
    try:
        return update_plugin_metadata(module_id, payload)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/api/plugin-marketplaces")
def plugin_marketplaces():
    return {"marketplaces": list_marketplaces()}


@router.get("/api/plugin-git-proxy")
def plugin_git_proxy():
    return public_proxy_config()


@router.put("/api/plugin-git-proxy")
def save_plugin_git_proxy(
    payload: dict[str, Any],
    _: None = Depends(require_module_admin),
):
    try:
        return update_proxy_config(payload)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.post("/api/plugin-intake/git")
def install_plugin_from_git(
    payload: dict[str, Any],
    _: None = Depends(require_module_admin),
):
    try:
        return import_git(
            source=str(payload.get("source") or ""),
            git_ref=str(payload.get("git_ref") or "main"),
            sparse_paths=payload.get("sparse_paths") or "",
            overwrite=bool(payload.get("overwrite")),
            marketplace_name=str(payload.get("name") or ""),
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.post("/api/plugin-intake/upload")
async def upload_plugin_source(
    files: list[UploadFile] = File(...),
    paths: list[str] = Form(default=[]),
    overwrite: bool = Form(default=False),
    _: None = Depends(require_module_admin),
):
    if not files:
        raise HTTPException(status_code=400, detail="请选择插件 ZIP 或文件夹")
    first_name = files[0].filename or ""
    try:
        if len(files) == 1 and first_name.lower().endswith(".zip"):
            content = await files[0].read(MAX_IMPORT_BYTES + 1)
            imported = await run_in_threadpool(
                import_zip,
                content,
                overwrite=overwrite,
            )
        else:
            entries: list[tuple[str, bytes]] = []
            total = 0
            for index, upload in enumerate(files):
                content = await upload.read(MAX_IMPORT_BYTES + 1)
                total += len(content)
                if total > MAX_IMPORT_BYTES:
                    raise ValueError("插件文件夹超过大小限制")
                relative = (
                    paths[index]
                    if index < len(paths) and paths[index]
                    else upload.filename or ""
                )
                entries.append((relative, content))
            imported = await run_in_threadpool(
                import_file_map,
                entries,
                overwrite=overwrite,
            )
        return {"ok": True, "imported": imported}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    finally:
        for upload in files:
            await upload.close()


@router.post("/api/plugin-sources/{module_id}/install")
def install_plugin_source(
    module_id: str,
    _: None = Depends(require_module_admin),
):
    """从源码构建、启动并热注册一个模块。"""
    try:
        return install_source_module(module_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=f"模块安装失败: {exc}") from exc


@router.delete("/api/plugin-sources/{module_id}")
def uninstall_plugin_source(
    module_id: str,
    _: None = Depends(require_module_admin),
):
    """停止并删除模块容器，同时撤销注册；默认保留数据库。"""
    try:
        return uninstall_source_module(module_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/api/plugin-releases/{module_id}/rollback")
def rollback_plugin_release(
    module_id: str,
    payload: dict[str, Any],
    _: None = Depends(require_module_admin),
):
    """将活动指针切回一个已有的不可变版本，不重新构建镜像。"""
    release_id = str(payload.get("release_id") or "").strip()
    if not release_id:
        raise HTTPException(status_code=400, detail="release_id 不能为空")
    try:
        return rollback_release(module_id, release_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=f"插件回滚失败: {exc}") from exc


@router.post("/api/plugin-releases/{module_id}/cleanup")
def cleanup_plugin_releases(
    module_id: str,
    _: None = Depends(require_module_admin),
):
    """清理已超过宽限期且不再承载活动流量的旧版本容器。"""
    try:
        return cleanup_releases(module_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/api/plugin-releases/{module_id}/{release_id}/retire")
def retire_plugin_release(
    module_id: str,
    release_id: str,
    _: None = Depends(require_module_admin),
):
    """停止一个非活动版本容器，保留版本记录和镜像。"""
    try:
        return retire_release(module_id, release_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/api/plugin-registry")
def register_plugin(
    payload: dict[str, Any],
    skip_check: bool = False,
    _: None = Depends(require_module_admin),
):
    """注册 Docker 内网中的第三方模块。"""
    try:
        module_id = str(payload.get("id") or "").strip()
        service_url = str(payload.get("service_url") or "").strip()
        expected_host = f"{module_id}-service"
        if not service_url.startswith(f"http://{expected_host}:"):
            raise ValueError(
                f"service_url 必须为 http://{expected_host}:<端口>"
            )
        if not skip_check:
            token_env = str(
                payload.get("token_env")
                or f"{module_id.upper().replace('-', '_')}_SERVICE_TOKEN"
            )
            client = ModuleClient(
                name=str(payload.get("name") or module_id),
                base_url=service_url,
                token=os.getenv(token_env, ""),
                timeout=5,
            )
            client.get("/health")
        module = register_external_module(payload)
        return {"ok": True, "module": module}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except HTTPException:
        raise
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=502, detail=f"模块健康检查失败: {exc}") from exc


@router.delete("/api/plugin-registry/{module_id}")
def delete_plugin(
    module_id: str,
    _: None = Depends(require_module_admin),
):
    try:
        deleted = unregister_external_module(module_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if not deleted:
        raise HTTPException(status_code=404, detail="模块未注册")
    return {"ok": True}


def _plugin(module_id: str) -> dict[str, Any]:
    module = get_catalog_module(module_id)
    if not module or not module.get("external"):
        raise HTTPException(status_code=404, detail="第三方模块未注册")
    return module


def _token(module: dict[str, Any]) -> str:
    return os.getenv(str(module.get("token_env") or ""), "")


@router.api_route(
    "/api/{module_id}/{path:path}",
    methods=METHODS,
    include_in_schema=False,
)
async def proxy_plugin_api(module_id: str, path: str, request: Request):
    """通用第三方 API 代理，仅允许已注册的 Docker 内网模块。"""
    module = _plugin(module_id)
    target = f"{module['service_url']}/api/{module_id}/{path.lstrip('/')}"
    headers = {"X-Request-ID": uuid.uuid4().hex}
    token = _token(module)
    if token:
        headers["Authorization"] = f"Bearer {token}"
    for name in ("accept", "content-type"):
        value = request.headers.get(name)
        if value:
            headers[name.title()] = value
    body = await request.body()
    try:
        upstream = await run_in_threadpool(
            requests.request,
            request.method,
            target,
            headers=headers,
            params=list(request.query_params.multi_items()),
            data=body or None,
            timeout=float(os.getenv("PLUGIN_PROXY_TIMEOUT", "120")),
            allow_redirects=False,
        )
    except requests.Timeout as exc:
        raise HTTPException(status_code=504, detail="第三方模块响应超时") from exc
    except requests.RequestException as exc:
        raise HTTPException(status_code=502, detail=f"第三方模块不可用: {exc}") from exc
    response_headers = {}
    for name in ("content-type", "content-disposition", "cache-control"):
        value = upstream.headers.get(name)
        if value:
            response_headers[name] = value
    return Response(
        content=upstream.content,
        status_code=upstream.status_code,
        headers=response_headers,
    )


@router.api_route(
    "/module-ui/{module_id}",
    methods=METHODS,
    include_in_schema=False,
)
@router.api_route(
    "/module-ui/{module_id}/{path:path}",
    methods=METHODS,
    include_in_schema=False,
)
async def proxy_plugin_ui(module_id: str, request: Request, path: str = ""):
    """代理第三方模块自带 UI；iframe 必须使用相对资源路径。"""
    module = _plugin(module_id)
    ui = module.get("ui") or {"mode": "iframe", "entry": "/ui/"}
    if ui.get("mode") == "external" and ui.get("external_url"):
        return Response(status_code=307, headers={"Location": str(ui["external_url"])})
    if ui.get("mode") != "iframe":
        raise HTTPException(status_code=404, detail="该模块未提供 iframe 页面")
    entry = "/" + str(ui.get("entry") or "/ui/").strip("/") + "/"
    target = urljoin(f"{module['service_url']}{entry}", path.lstrip("/"))
    headers = {}
    for name in ("accept", "content-type"):
        value = request.headers.get(name)
        if value:
            headers[name.title()] = value
    body = await request.body()
    try:
        upstream = await run_in_threadpool(
            requests.request,
            request.method,
            target,
            headers=headers,
            params=list(request.query_params.multi_items()),
            data=body or None,
            timeout=float(os.getenv("PLUGIN_PROXY_TIMEOUT", "120")),
            allow_redirects=False,
        )
    except requests.Timeout as exc:
        raise HTTPException(status_code=504, detail="第三方模块 UI 响应超时") from exc
    except requests.RequestException as exc:
        raise HTTPException(status_code=502, detail=f"第三方模块 UI 不可用: {exc}") from exc
    response_headers = {}
    for name in ("content-type", "content-disposition", "cache-control", "etag"):
        value = upstream.headers.get(name)
        if value:
            response_headers[name] = value
    return Response(
        content=upstream.content,
        status_code=upstream.status_code,
        headers=response_headers,
    )
