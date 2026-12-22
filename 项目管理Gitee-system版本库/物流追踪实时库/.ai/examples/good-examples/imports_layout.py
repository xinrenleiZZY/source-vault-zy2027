"""正例：绝对导入 + 分层 + 端口 + 组合根注入（对应 CR-1 / CR-2 / N-4）。

真实项目布局（src-layout，可 pip install -e .）::

    src/example_project/
        __init__.py            # __version__ 来源
        config.py
        exceptions.py
        models/product.py
        services/ports.py      # Protocol 端口：对基础设施的抽象
        services/collect.py    # 只依赖 models + ports
        clients/erp_client.py  # 实现端口，负责第三方异常 → 领域异常
        bootstrap.py           # 组合根：唯一 import 具体实现的地方
        handlers/cli.py

本文件把四层压缩在一个文件里演示"依赖方向"与"注入方式"。
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol


# ── models：领域模型，不依赖任何基础设施 ──────────────────────────────
@dataclass(frozen=True)
class Product:
    product_id: str
    name: str
    category: str = ""


# ── services/ports.py：业务层对基础设施的抽象 ─────────────────────────
class ProductGateway(Protocol):
    """产品数据源端口。实现方在 clients 层；由组合根注入。"""

    def fetch_page(self, offset: int, length: int) -> tuple[list[Product], int]:
        """返回 (本页产品, 总数)。"""
        ...


# ── services：只依赖 models 与 ports，禁止 import clients ─────────────
class CollectService:
    """采集用例：依赖抽象而非实现（可单测，无需真实网络）。"""

    def __init__(self, gateway: ProductGateway, page_size: int = 100) -> None:
        self._gateway = gateway
        self._page_size = page_size

    def run(self) -> list[Product]:
        collected: list[Product] = []
        offset = 0
        while True:
            page, total = self._gateway.fetch_page(offset, self._page_size)
            if not page:
                break
            collected.extend(page)
            offset += len(page)
            if offset >= total:
                break
        return collected


# ── clients：实现端口，承担防腐层职责（第三方字段/异常只出现在这里）──
class ErpProductGateway:
    """真实实现示意：把第三方响应映射为领域对象。"""

    def __init__(self, base_url: str) -> None:
        self._base_url = base_url

    def fetch_page(self, offset: int, length: int) -> tuple[list[Product], int]:
        raw_body = _http_post(self._base_url, {"offset": offset, "length": length})
        items = raw_body.get("data", {}).get("list", [])
        products = [
            Product(product_id=str(item["id"]), name=str(item.get("product_name") or ""),
                    category=str(item.get("category_name") or ""))
            for item in items
        ]
        return products, int(raw_body.get("data", {}).get("total") or 0)


# ── bootstrap：组合根，唯一知道具体实现的地方 ─────────────────────────
def build_collect_service(base_url: str, page_size: int) -> CollectService:
    """装配依赖：业务层不 new 基础设施，改由组合根注入。"""
    return CollectService(gateway=ErpProductGateway(base_url), page_size=page_size)


def _http_post(url: str, payload: dict[str, object]) -> dict[str, object]:
    """此处仅为示例占位；真实实现见 clients 层（带超时与 tenacity 重试）。"""
    raise NotImplementedError


# ── 单测方式：注入假网关，无需网络、无需真实账号（TS-5）───────────────
class FakeGateway:
    def __init__(self, pages: list[list[Product]]) -> None:
        self._pages = pages

    def fetch_page(self, offset: int, length: int) -> tuple[list[Product], int]:
        total = sum(len(page) for page in self._pages)
        index = offset // max(1, length)
        return (self._pages[index] if index < len(self._pages) else []), total
