"""领星 ERP 网页端内部 API 客户端

说明：
- 与 LingXingClient（开放平台 OpenAPI，需 MD5/AES 签名）不同，本客户端直接调用
  领星 ERP 网页内部接口（huizhixin.lingxing.com / gw.lingxingerp.com）。
- 认证信息（auth-token、company_id、uid、env_key 等）**运行时从浏览器会话读取**，
  不写死、不入库、不落盘，避免 token 泄露到代码/配置里。
- 已实现：
  * UPC 管理：getList 读取、editRemarkInfo 写备注、按 ASIN 反查已绑定 UPC
  * Listing：showOnline 按 ASIN 获取标题/品牌/店铺/FNSKU
"""

import asyncio
from typing import List, Optional, Tuple

import requests

from config.settings import LINGXING


def _is_ok(data: dict) -> bool:
    """领星网页接口成功码：0 或 1"""
    return str(data.get("code")) in ("0", "1")


def find_first_unused_upc(
    items: List[dict],
    used_key: str = "is_used_desc",
    unused_value: str = "未使用",
    upc_key: str = "commodity_code",
    remark_key: str = "remark",
) -> Tuple[Optional[str], Optional[dict]]:
    """从 UPC 列表数据中筛选第一个"未使用且备注空白"的 UPC

    Args:
        items: getList 返回的列表项

    Returns:
        (upc, item)；没有符合条件的返回 (None, None)
    """
    if not items:
        return None, None
    for item in items:
        if not isinstance(item, dict):
            continue
        if item.get(used_key) != unused_value:
            continue
        remark = str(item.get(remark_key) or "").strip()
        if remark:
            continue
        upc = str(item.get(upc_key) or "").strip()
        if upc:
            return upc, item
    return None, None


class LingxingWebAPI:
    """领星 ERP 网页端 API（基于浏览器会话认证）"""

    STATIC_HEADERS = {
        "accept": "application/json, text/plain, */*",
        "ak-client-type": "web",
        "ak-origin": "https://huizhixin.lingxing.com",
        "x-ak-language": "zh",
        "x-ak-platform": "1",
        "x-ak-request-source": "erp",
        "x-ak-version": "3.8.9.3.0.005",
    }

    def __init__(self, page):
        self.page = page

    async def _session_headers(self, referer: str = "/erp/upcManage") -> dict:
        """从浏览器会话 cookie 读取认证信息，构造请求头（不落盘）"""
        headers = dict(self.STATIC_HEADERS)
        cookie_parts = []
        try:
            cookies = await self.page.context.cookies("https://huizhixin.lingxing.com")
            cookie_map = {c["name"]: c["value"] for c in cookies}
            token = cookie_map.get("auth-token") or cookie_map.get("token")
            company_id = cookie_map.get("company_id")
            uid = cookie_map.get("uid")
            env_key = cookie_map.get("env_key")
            for c in cookies:
                cookie_parts.append(f"{c['name']}={c['value']}")
            if token:
                headers["auth-token"] = token
            if company_id:
                headers["x-ak-company-id"] = company_id
            if uid:
                headers["x-ak-uid"] = uid
            headers["x-ak-env-key"] = env_key or "huizhixin"
            if cookie_parts:
                headers["Cookie"] = "; ".join(cookie_parts)
            headers["referer"] = f"https://huizhixin.lingxing.com{referer}"
        except Exception as e:
            print(f"[领星WebAPI] 读取会话头失败: {e}")
        return headers

    async def get_upc_list(self, offset: int = 0, length: int = 100, **kwargs) -> dict:
        """分页读取 UPC 列表（只读 GET）"""
        url = LINGXING.get("upc_list_url")
        if not url:
            raise RuntimeError("未配置 LINGXING.upc_list_url")
        params = {
            "offset": offset,
            "length": length,
            "search_date_type": 1,
            "sort_field": "gmt_create",
            "sort_type": "desc",
            "req_time_sequence": "/api/module/listingPublish/upc.manager/getList$$7",
        }
        params.update(kwargs)
        data = await asyncio.to_thread(
            _requests_get, url, params=params, headers=await self._session_headers()
        )
        if not _is_ok(data):
            print(f"[领星WebAPI] getList 返回异常: code={data.get('code')} msg={data.get('msg')}")
        return data

    @staticmethod
    def _extract_items(data: dict) -> List[dict]:
        """容错提取列表项：兼容 data.list / data.page_list / data.records / data.rows / data.data / 纯列表"""
        if isinstance(data, list):
            return data
        if not isinstance(data, dict):
            return []
        d = data.get("data")
        if isinstance(d, dict):
            for key in ("list", "page_list", "records", "rows", "items", "data"):
                if isinstance(d.get(key), list):
                    return d[key]
        if isinstance(d, list):
            return d
        return []

    async def select_first_unused_upc(self, max_items: int = 2000, page_size: int = 100) -> Optional[str]:
        """分页拉取 UPC 列表，返回第一个"未使用且备注空白"的 UPC；找不到返回 None"""
        offset = 0
        fetched = 0
        while fetched < max_items:
            data = await self.get_upc_list(offset=offset, length=page_size)
            items = self._extract_items(data)
            if not items:
                break
            fetched += len(items)
            upc, _ = find_first_unused_upc(items)
            if upc:
                return upc
            if len(items) < page_size:
                break
            offset += page_size
        return None

    async def find_binding_by_asin(self, asin: str, max_items: int = 2000) -> Optional[str]:
        """按 ASIN 反查已绑定的 UPC（UPC 备注 == ASIN），用于幂等复用

        Returns:
            UPC 编码，或 None
        """
        offset = 0
        fetched = 0
        while fetched < max_items:
            data = await self.get_upc_list(offset=offset, length=100)
            items = self._extract_items(data)
            if not items:
                break
            fetched += len(items)
            for item in items:
                if not isinstance(item, dict):
                    continue
                if str(item.get("remark") or "").strip() == asin:
                    upc = str(item.get("commodity_code") or "").strip()
                    if upc:
                        return upc
            if len(items) < 100:
                break
            offset += 100
        return None

    async def find_upc_id(self, upc: str) -> Optional[int]:
        """分页查 getList，反查指定 UPC 的 id（用于写备注）"""
        offset = 0
        while offset < 2000:
            data = await self.get_upc_list(offset=offset, length=100)
            items = self._extract_items(data)
            if not items:
                break
            for item in items:
                if isinstance(item, dict) and item.get("commodity_code") == upc:
                    return item.get("id")
            if len(items) < 100:
                break
            offset += 100
        return None

    async def update_upc_remark(self, upc: str, asin: str, upc_id: int = None) -> bool:
        """通过 API 把 UPC 备注写入 ASIN（需配置 LINGXING.upc_update_url）

        payload 优先 {id, remark}；id 未提供时先反查。
        """
        url = LINGXING.get("upc_update_url")
        if not url:
            print("[领星WebAPI] 未配置 upc_update_url，无法通过 API 写备注")
            return False
        if upc_id is None:
            upc_id = await self.find_upc_id(upc)
        payload = {
            "id": upc_id,
            "remark": asin,
            "req_time_sequence": "/api/module/listingPublish/upc.manager/editRemarkInfo$$1",
        } if upc_id else {"commodity_code": upc, "remark": asin}
        data = await asyncio.to_thread(
            _requests_post, url, payload=payload, headers=await self._session_headers()
        )
        if _is_ok(data):
            return True
        print(f"[领星WebAPI] 写备注失败: {data.get('msg')}")
        return False

    # ─────────────── Listing 数据（showOnline）───────────────
    LISTING_API_URL = "https://gw.lingxingerp.com/listing-api/api/product/showOnline"

    async def fetch_listing(self, asin: str) -> Optional[dict]:
        """按 ASIN 获取 Listing 信息（标题/品牌/店铺/FNSKU 等）

        调用领星 Listing 页真实接口 showOnline：
        search_field=asin, search_value=[ASIN]

        Returns:
            dict: asin/item_name/seller_brand/shop/seller_name/store_id/msku/fnsku/parent_asin，
            或 None
        """
        payload = {
            "offset": 0,
            "length": 50,
            "search_field": "asin",
            "search_value": [asin],
            "pvi_ids": "",
            "exact_search": 0,
            "sids": "",
            "status": "",  # 空=全部状态（不再限定在售，R3）
            "is_pair": "",
            "fulfillment_channel_type": "",
            "global_tag_ids": "",
            "req_time_sequence": "/listing-api/api/product/showOnline$$1",
        }
        try:
            data = await asyncio.to_thread(
                _requests_post,
                self.LISTING_API_URL,
                payload=payload,
                headers=await self._session_headers("/erp/listing"),
            )
        except Exception as e:
            print(f"[领星WebAPI] 获取 Listing 失败: {e}")
            return None
        if not _is_ok(data):
            print(f"[领星WebAPI] showOnline 返回异常: code={data.get('code')} msg={data.get('msg')}")
            return None
        d = data.get("data") or {}
        items = d.get("list") or []
        if not items:
            return None
        item = items[0]
        return {
            "asin": item.get("asin", asin),
            "title": item.get("item_name", ""),
            "brand": item.get("seller_brand", "") or item.get("product_brand_text", ""),
            "shop": item.get("shop", ""),
            "seller_name": item.get("seller_name", ""),
            "store_id": item.get("store_id", ""),
            "msku": item.get("msku", ""),
            "fnsku": item.get("fnsku", ""),
            "parent_asin": item.get("parent_asin", ""),
        }


    # ─────────────── 透明计划商品列表（getTransparencyProductList）───────────────
    async def fetch_transparency_products(
        self,
        asins: List[str] = None,
        ta_ids: List[int] = None,
        product_status: str = "all",
        offset: int = 0,
        length: int = 20,
    ) -> dict:
        """分页读取领星透明计划商品列表（阶段三：纯 API 数据源）

        接口：POST /shipment-service/api/v1/transparencyProduct/getTransparencyProductList
        已抓包确认（2026-08-10，见 data/api_h/transparencyManage结构.md）。
        响应结构：data.total + data.page_list[]，
        字段：asin / gtin / seller_sku / sku / fnsku / title / product_status /
              label_type / brand_name / account_name / tcode_total / tcode_not_used_total 等。

        Args:
            asins: 指定 ASIN 过滤（search_field=asin）
            ta_ids: 领星透明计划账号 id 过滤（如 [2342]），空=全部
            product_status: all / enrolled / opr 等状态筛选
            offset: 分页偏移
            length: 每页条数

        Returns:
            接口原始 JSON dict
        """
        url = LINGXING.get("transparency_list_url")
        if not url:
            raise RuntimeError("未配置 LINGXING.transparency_list_url")
        # search_value 按接口实测：传字符串 ASIN（如 "B0FR99SCSP"）可精确命中；
        # 传列表时部分版本接口不识别，故转成逗号分隔字符串。
        search_value = ",".join(asins) if asins else ""
        payload = {
            "product_status": product_status,
            "offset": offset,
            "length": length,
            "ta_id": ta_ids or [],
            "search_value": search_value,
            "search_field": "asin",
            "senior_search_list": [],
            "is_relate_msku": "",
            "req_time_sequence": "/shipment-service/api/v1/transparencyProduct/getTransparencyProductList$$4",
        }
        data = await asyncio.to_thread(
            _requests_post, url, payload=payload, headers=await self._session_headers("/erp/transparencyManage")
        )
        if not _is_ok(data):
            print(f"[领星WebAPI] getTransparencyProductList 返回异常: code={data.get('code')} msg={data.get('msg')}")
        return data

    async def get_transparency_total(self, ta_ids: List[int] = None) -> int:
        """获取透明计划商品总数（配合分页全量拉取）"""
        data = await self.fetch_transparency_products(ta_ids=ta_ids, offset=0, length=1)
        d = data.get("data") or {}
        return int(d.get("total") or 0)

    async def fetch_transparency_all(self, ta_ids: List[int] = None, max_items: int = 5000, page_size: int = 100) -> List[dict]:
        """分页拉取透明计划商品全量数据（阶段三数据源）

        Returns:
            合并后的 page_list 列表
        """
        items_all: List[dict] = []
        offset = 0
        while offset < max_items:
            data = await self.fetch_transparency_products(ta_ids=ta_ids, offset=offset, length=page_size)
            items = self._extract_items(data)
            if not items:
                break
            items_all.extend(items)
            total = (data.get("data") or {}).get("total") or 0
            if len(items) < page_size or len(items_all) >= total:
                break
            offset += page_size
            await asyncio.sleep(0.3)
        print(f"[领星WebAPI] 透明计划商品全量拉取完成: {len(items_all)} 条")
        return items_all


def _requests_get(url: str, params: dict, headers: dict) -> dict:
    """同步 GET，返回 JSON dict（失败时返回 {}）"""
    try:
        resp = requests.get(url, params=params, headers=headers, timeout=30)
        return resp.json()
    except Exception as e:
        print(f"[领星WebAPI] GET 失败: {e}")
        return {}


def _requests_post(url: str, payload: dict, headers: dict) -> dict:
    """同步 POST JSON，返回 JSON dict（失败时返回 {}）"""
    try:
        resp = requests.post(url, json=payload, headers=headers, timeout=30)
        return resp.json()
    except Exception as e:
        print(f"[领星WebAPI] POST 失败: {e}")
        return {}
