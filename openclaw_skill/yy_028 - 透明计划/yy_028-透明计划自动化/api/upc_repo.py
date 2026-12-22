"""UPC 使用情况实时库客户端（预分配 allocate / 审核 audit / 手动同步）

文档：项目外《UPC使用情况实时库接口文档.md》
服务器：config.settings.UPC_REPO["base_url"]（默认 http://192.168.0.193:7640，
      可用 config.json 的 upc_repo.base_url 或环境变量 UPC_REPO_BASE_URL 覆盖）
认证：服务端若配置了 API_TOKEN，所有请求需带请求头 X-API-Token。
"""

import requests

from config.settings import UPC_REPO


class UPCRepoError(RuntimeError):
    """UPC 实时库请求/业务错误"""


def _base_url() -> str:
    base = (UPC_REPO.get("base_url") or "").strip().rstrip("/")
    if not base:
        raise UPCRepoError("未配置 UPC 实时库服务器地址（settings.UPC_REPO.base_url）")
    return base


def _headers() -> dict:
    headers = {"Content-Type": "application/json"}
    token = (UPC_REPO.get("api_token") or "").strip()
    if token:
        headers["X-API-Token"] = token
    return headers


def _post(path: str, payload: dict = None, params: dict = None, timeout: int = 60) -> dict:
    try:
        resp = requests.post(
            f"{_base_url()}{path}", json=payload, params=params,
            headers=_headers(), timeout=timeout,
        )
    except requests.RequestException as e:
        raise UPCRepoError(f"UPC 实时库请求失败 {path}: {e}") from e
    try:
        body = resp.json()
    except ValueError:
        raise UPCRepoError(f"UPC 实时库返回非 JSON（HTTP {resp.status_code}）: {resp.text[:200]}")
    if body.get("code") != 0:
        raise UPCRepoError(f"UPC 实时库业务错误 {path}: {body.get('message')} | data={body.get('data')}")
    return body


def allocate(asins, reason: str = "") -> dict:
    """预分配 UPC：服务端从最新"未使用且备注空白"池原子锁定 UPC 并签发 pass_token

    同一 ASIN 存在有效通行证时服务端直接复用（reused=true）；已审核过的返回 status=confirmed；
    池子不足返回 status=no_available_upc（upc/pass_token 为 null）。
    单次最多 200 个 ASIN。
    """
    payload = {"asins": [str(a).strip().upper() for a in asins if str(a).strip()]}
    if reason:
        payload["reason"] = reason
    return _post("/api/v1/allocate", payload)


def audit(payload: dict) -> dict:
    """审核确认 UPC 使用结果（支持单组 / 批量格式，见接口文档第 6 节）

    批量格式：{"batch_token": "...", "items": [{"pass_token","asin","upc","usage_result"?}, ...]}
    """
    return _post("/api/v1/audit", payload)


def manual_sync(reason: str = "manual") -> dict:
    """手动触发一次领星 UPC 同步"""
    return _post("/api/v1/sync", params={"reason": reason or "manual"})


def push_import_errors(payload: dict) -> dict:
    """推送透明计划阶段二「领星导入上传失败」回执到实时库临时接口

    用途：接收领星 importTransparencyProductList 的失败回执（含 error_list /
    request_id / succ_num / fail_num 等），原样提交给服务端入库；服务端按
    `request_id + asin + row` 幂等去重，重复推送不重复插入。

    Args:
        payload: 领星导入接口原始回执 JSON（可直接原样提交）

    Returns:
        服务端返回 dict（通常含 request_id/saved/inserted/updated/rows_in_payload，
        但返回值不做 code 校验，由调用方判断是否成功）

    Raises:
        UPCRepoError: 请求网络异常 / 服务端返回非 JSON
    """
    if not isinstance(payload, dict) or not payload:
        raise UPCRepoError("import-errors 回执 payload 为空")
    try:
        resp = requests.post(
            f"{_base_url()}/api/v1/import-errors",
            json=payload, headers=_headers(), timeout=60,
        )
    except requests.RequestException as e:
        raise UPCRepoError(f"UPC 实时库请求失败 /api/v1/import-errors: {e}") from e
    try:
        body = resp.json()
    except ValueError:
        raise UPCRepoError(
            f"UPC 实时库返回非 JSON（HTTP {resp.status_code}）: {resp.text[:200]}"
        )
    return body
