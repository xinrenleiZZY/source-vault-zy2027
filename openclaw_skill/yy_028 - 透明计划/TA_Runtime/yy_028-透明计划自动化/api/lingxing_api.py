"""领星 ERP 开放 API 封装 - 复用自 lingxing-erp/scripts/lingxing_api.py

提供产品、订单、FBA库存等业务接口的调用封装。
"""

from typing import Dict, List, Optional
from .lingxing_client import LingXingClient


class LingXingAPI:
    """领星 ERP API 业务接口"""

    def __init__(self, client: LingXingClient = None):
        self.client = client or LingXingClient()
        self._ensure_token()

    def _ensure_token(self):
        if not self.client.access_token:
            self.client.get_token()

    # ==================== 授权 ====================
    def check_auth(self) -> bool:
        """验证认证是否有效"""
        return bool(self.client.get_token())

    # ==================== 产品管理 ====================
    def get_product_list(self, offset: int = 0, length: int = 1000, **kwargs) -> Dict:
        """查询本地产品列表"""
        body = {"offset": offset, "length": length, **kwargs}
        return self.client.post("/erp/sc/routing/data/local_inventory/productList", body)

    def get_product_detail(self, product_id: int = None, sku: str = None) -> Dict:
        """查询本地产品详情"""
        body = {}
        if product_id:
            body["id"] = product_id
        if sku:
            body["sku"] = sku
        return self.client.post("/erp/sc/routing/data/local_inventory/productInfo", body)

    def batch_get_product_detail(self, product_ids: List[int] = None, skus: List[str] = None) -> Dict:
        """批量查询产品详情"""
        body = {}
        if product_ids:
            body["productIds"] = product_ids
        if skus:
            body["skus"] = skus
        return self.client.post("/erp/sc/routing/data/local_inventory/batchGetProductInfo", body)

    # ==================== FBA库存 ====================
    def get_fba_stock(self, page: int = 1, page_size: int = 50, **kwargs) -> Dict:
        """查询FBA库存（含 ASIN/FNSKU/SKU）"""
        body = {"page": page, "page_size": page_size, **kwargs}
        return self.client.post("/erp/sc/routing/fba/fbaStock/fbaList", body)

    def get_fba_shipment(self, page: int = 1, page_size: int = 50, **kwargs) -> Dict:
        """查询FBA货件"""
        body = {"page": page, "page_size": page_size, **kwargs}
        return self.client.post("/erp/sc/routing/fba/fbaShipment/list", body)

    # ==================== 店铺 ====================
    def get_store_list(self) -> Dict:
        """查询店铺列表"""
        return self.client.post("/erp/sc/data/store/list", {})

    # ==================== 订单 ====================
    def get_orders(self, start_date: str = None, end_date: str = None, page: int = 1, page_size: int = 50, **kwargs) -> Dict:
        """查询亚马逊订单"""
        body = {"page": page, "page_size": page_size, **kwargs}
        if start_date:
            body["start_date"] = start_date
        if end_date:
            body["end_date"] = end_date
        return self.client.post("/erp/sc/data/mws/orders", body)

    def get_fba_orders(self, start_date: str = None, end_date: str = None, page: int = 1, page_size: int = 50) -> Dict:
        """查询FBA销售订单"""
        body = {"page": page, "page_size": page_size}
        if start_date:
            body["start_date"] = start_date
        if end_date:
            body["end_date"] = end_date
        return self.client.post("/erp/sc/data/mws_report/fbaOrders", body)

    # ==================== 库存 ====================
    def get_inventory(self, page: int = 1, page_size: int = 50, **kwargs) -> Dict:
        """查询本地库存"""
        body = {"page": page, "page_size": page_size, **kwargs}
        return self.client.post("/erp/sc/routing/data/local_inventory/inventoryList", body)

    # ==================== 采购 ====================
    def get_purchase_orders(self, start_date: str = None, end_date: str = None, offset: int = 0, length: int = 500, **kwargs) -> Dict:
        """查询采购单列表"""
        body = {"start_date": start_date, "end_date": end_date, "offset": offset, "length": length, **kwargs}
        return self.client.post("/erp/sc/routing/data/local_inventory/purchaseOrderList", body)

    # ==================== Listing 信息 ====================
    def get_listing_info(self, sid: int = None, sku: str = None, asin: str = None) -> Dict:
        """查询 Listing 信息"""
        body = {}
        if sid:
            body["sid"] = sid
        if sku:
            body["sku"] = sku
        if asin:
            body["asin"] = asin
        # 使用产品详情接口获取
        return self.get_product_detail(**body)

    # ==================== UPC 管理（配对加入透明计划） ====================
    # 说明：以下接口路径为占位，需按领星开放平台实际文档确认后替换。
    # 若 OpenAPI 不支持，模块 A 将回退到 UI 操作（领星 UPC 管理页）。

    def upc_list_unused(self, page: int = 1, page_size: int = 100, **kwargs) -> Dict:
        """查询未使用且备注空白的 UPC 池

        TODO(依赖领星开放平台文档确认)：接口路径/参数待替换。
        """
        print("[LingXing] upc_list_unused 为占位实现，接口路径待确认；请改用 UI 通道")
        return {"code": -1, "msg": "接口路径待确认，未调用"}

    def upc_bind(self, upc: str, asin: str, remark: str = "") -> Dict:
        """把 UPC 备注绑定到 ASIN

        TODO(依赖领星开放平台文档确认)：接口路径/参数待替换。
        """
        print("[LingXing] upc_bind 为占位实现，接口路径待确认；请改用 UI 通道")
        return {"code": -1, "msg": "接口路径待确认，未调用"}

    # ==================== 透明计划（领星侧状态/导入） ====================

    def transparency_get_status(self, asin: str = None, sid: int = None) -> Dict:
        """查询领星透明计划中 ASIN 的加入/OPR 状态

        TODO(依赖领星开放平台文档确认)：接口路径/参数待替换。
        板块 B 开启 OPR 前的"路上有无透明标签货"判断，优先基于 FBA 货件/入库数据。
        """
        print("[LingXing] transparency_get_status 为占位实现，接口路径待确认；请改用 UI 通道")
        return {"code": -1, "msg": "接口路径待确认，未调用"}

    def transparency_import(self, file_path: str, account: str = "") -> Dict:
        """通过领星 API 导入透明计划商品（替代 UI 上传）

        TODO(依赖领星开放平台文档确认)：接口路径/参数待替换。
        """
        print("[LingXing] transparency_import 为占位实现，接口路径待确认；请改用 UI 通道")
        return {"code": -1, "msg": "接口路径待确认，未调用"}

    # ==================== 全量拉取 ====================
    def pull_all_products(self, update_time_start: int = None) -> List[Dict]:
        """拉取全量/增量产品列表"""
        all_items = []
        offset = 0
        while True:
            payload = {"offset": offset, "length": 1000}
            if update_time_start:
                payload["update_time_start"] = update_time_start
            data = self.client.post("/erp/sc/routing/data/local_inventory/productList", payload)
            if data.get("code") != 0:
                print(f"[LingXing] productList 失败: {data}")
                break
            items = data.get("data", [])
            all_items.extend(items)
            total = data.get("total", 0)
            print(f"[LingXing] 已拉取 {len(all_items)} / {total} 条")
            if len(all_items) >= total:
                break
            offset += 1000
        return all_items
