"""板块 C：transparency product 下载表解析测试（中英文表头别名 + 状态清洗）"""

import os
import sys
import tempfile
import unittest

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, PROJECT_ROOT)

from openpyxl import Workbook

from utils.excel_util import parse_transparency_file


class TestParseTransparency(unittest.TestCase):
    def _make_fixture(self, tmp: str) -> str:
        """模拟透明计划网站下载表：前 3 行说明/表头，第 4 行起为数据"""
        path = os.path.join(tmp, "transparency_product.xlsx")
        wb = Workbook()
        ws = wb.active
        ws.cell(1, 1, "Amazon Transparency - Product List")
        ws.cell(3, 1, "Brand")
        ws.cell(3, 2, "Product Name")
        ws.cell(3, 3, "Product Status")
        ws.cell(3, 4, "GTIN")
        ws.cell(3, 5, "ASIN")
        ws.cell(3, 6, "FNSKU")
        ws.cell(3, 7, "Seller SKU")

        ws.cell(4, 1, "jollylife")
        ws.cell(4, 2, "Widget A")
        ws.cell(4, 3, "Enrolled")
        ws.cell(4, 4, "730198744584")
        ws.cell(4, 5, "B0G5PQ2B48")
        ws.cell(4, 6, "X001")
        ws.cell(4, 7, "SKU-A")

        ws.cell(5, 1, "jollylife")
        ws.cell(5, 2, "Widget B")
        ws.cell(5, 3, "OPR Scheduled for 8/15/2026")
        ws.cell(5, 4, "730198744585")
        ws.cell(5, 5, "B0G5PQ2B49")

        ws.cell(6, 1, "jollylife")
        ws.cell(6, 2, "Widget C")
        ws.cell(6, 3, "Protected")
        ws.cell(6, 4, "730198744586")
        ws.cell(6, 5, "B0G5PQ2B50")
        wb.save(path)
        return path

    def test_parse_with_aliases_and_cleaning(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = self._make_fixture(tmp)
            products = parse_transparency_file(path)

            self.assertEqual(len(products), 3)

            p1 = products[0]
            self.assertEqual(p1["asin"], "B0G5PQ2B48")
            self.assertEqual(p1["brand"], "jollylife")
            self.assertEqual(p1["title"], "Widget A")       # Product Name 别名
            self.assertEqual(p1["gtin"], "730198744584")
            self.assertEqual(p1["fnsku"], "X001")
            self.assertEqual(p1["msku"], "SKU-A")           # Seller SKU 别名
            self.assertEqual(p1["status"], "Enrolled")

            self.assertEqual(products[1]["status"], "In OPR")   # OPR Scheduled for -> In OPR
            self.assertEqual(products[2]["status"], "Protected")  # Protected 不变

    def test_empty_file_returns_empty_list(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "empty.xlsx")
            wb = Workbook()
            wb.save(path)
            self.assertEqual(parse_transparency_file(path), [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
