"""模板引擎单元测试：onboarding 数据行 / OPR 日期 / 状态清洗 / 导入默认值 / 报错导出"""

import gc
import os
import sys
import tempfile
import unittest
from datetime import datetime

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, PROJECT_ROOT)

import openpyxl

from utils.excel_util import (
    create_onboarding_excel,
    create_opr_excel,
    create_import_excel,
    format_opr_date,
    clean_transparency_status,
    export_errors_excel,
    generate_sync_filename,
)


def _close_all_wb():
    """Windows 下 openpyxl 可能保留 zip 文件句柄，显式 GC 回收后再删临时目录"""
    gc.collect()


class TestOnboardingTemplate(unittest.TestCase):
    """板块 A：ProductOnboardingTemplate 生成"""

    def test_data_written_at_template_data_rows(self):
        products = [
            {"brand-name": "Seagoodbye", "product-title": "Test Widget", "sku": "SKU1",
             "gtin": "730198744584", "asin": "B0G5PQ2B48", "fnsku": "X001"},
            {"brand-name": "Seagoodbye", "product-title": "Test Widget 2", "sku": "SKU2",
             "gtin": "730198744585", "asin": "B0G5PQ2B49"},
        ]
        with tempfile.TemporaryDirectory() as tmp:
            out = os.path.join(tmp, "onboarding.xlsm")
            create_onboarding_excel(products, out, "Seagoodbye")
            wb = openpyxl.load_workbook(out, keep_vba=True)
            ws = wb["Enroll your products"]

            # 模板表头/校验区不被破坏
            self.assertEqual(ws.cell(1, 1).value, "brand-name")
            self.assertEqual(str(ws.cell(7, 1).value).lower(), "brand name")
            self.assertNotEqual(ws.cell(4, 1).value, "Seagoodbye")  # 校验区未写入数据

            # 数据从模板数据区（第 8 行）开始
            self.assertEqual(ws.cell(8, 1).value, "Seagoodbye")
            self.assertEqual(ws.cell(8, 4).value, "730198744584")
            self.assertEqual(ws.cell(8, 5).value, "B0G5PQ2B48")
            self.assertEqual(ws.cell(8, 6).value, "China")
            self.assertEqual(ws.cell(8, 9).value, "4")           # 默认标签类型（官方校验值 1-6）
            self.assertEqual(ws.cell(8, 10).value, "GTIN")       # 默认产品标识（官方校验值 GTIN/SKU/FNSKU）
            self.assertEqual(ws.cell(9, 5).value, "B0G5PQ2B49")
            wb.close()
            _close_all_wb()


class TestOPRTemplate(unittest.TestCase):
    """板块 B：Empty_Template 生成"""

    def test_opr_date_format_and_rows(self):
        products = [
            {"gtin": "730198744584", "opr_date": "2026-08-01"},
            {"gtin": "730198744585", "opr_date": "08/15/2026"},
        ]
        with tempfile.TemporaryDirectory() as tmp:
            out = os.path.join(tmp, "opr.xlsm")
            create_opr_excel(products, out, "A21J3D05PT0Y5T")
            wb = openpyxl.load_workbook(out, keep_vba=True)

            ws = wb["Add products and OPR dates"]
            self.assertEqual(ws.cell(3, 1).value, "GTIN")        # 模板表头保留
            self.assertEqual(ws.cell(5, 1).value, "730198744584")
            self.assertEqual(ws.cell(5, 2).value, "08/01/2026")  # 已转 MM/DD/YYYY
            self.assertEqual(ws.cell(6, 2).value, "08/15/2026")

            ws2 = wb["Add distributors"]
            self.assertEqual(ws2.cell(3, 1).value, "A21J3D05PT0Y5T")  # Mandatory Information
            wb.close()
            _close_all_wb()


class TestDateAndStatus(unittest.TestCase):
    def test_format_opr_date(self):
        self.assertEqual(format_opr_date("2026-08-01"), "08/01/2026")
        self.assertEqual(format_opr_date("2026/8/1"), "08/01/2026")
        self.assertEqual(format_opr_date("08/01/2026"), "08/01/2026")
        self.assertEqual(format_opr_date(datetime(2026, 8, 1)), "08/01/2026")
        self.assertEqual(format_opr_date(""), "")
        self.assertEqual(format_opr_date(None), "")

    def test_clean_transparency_status(self):
        self.assertEqual(clean_transparency_status("Enrolled"), "Enrolled")
        self.assertEqual(clean_transparency_status("OPR Pending"), "Enrolled")
        self.assertEqual(clean_transparency_status("OPR Scheduled for 8/15/2026"), "In OPR")
        self.assertEqual(clean_transparency_status("Protected"), "Protected")
        self.assertEqual(clean_transparency_status(""), "")
        self.assertEqual(clean_transparency_status(None), "")


class TestImportTemplate(unittest.TestCase):
    def test_import_defaults(self):
        products = [{"asin": "B0G5PQ2B48", "title": "T", "gtin": "730198744584"}]
        with tempfile.TemporaryDirectory() as tmp:
            out = os.path.join(tmp, "import.xlsx")
            create_import_excel(products, out, "SE-Seagoodbye")
            wb = openpyxl.load_workbook(out)
            ws = wb.active
            self.assertEqual(ws.cell(1, 1).value, "*透明计划账号")
            self.assertEqual(ws.cell(2, 1).value, "SE-Seagoodbye")
            self.assertEqual(ws.cell(2, 2).value, "B0G5PQ2B48")
            self.assertEqual(ws.cell(2, 6).value, "Enrolled")  # 默认状态
            self.assertEqual(ws.cell(2, 7).value, "Label4")    # 默认标签类型
            wb.close()
            _close_all_wb()


class TestErrorExportAndNames(unittest.TestCase):
    def test_export_errors(self):
        rows = [
            {"store": "jilmart", "asin": "B000", "step": "download", "error": "下载失败", "error_date": "2026-08-01"},
            {"store": "Seagoodbye", "asin": "B001", "step": "import", "error": "导入失败", "error_date": "2026-08-01"},
        ]
        with tempfile.TemporaryDirectory() as tmp:
            out = os.path.join(tmp, "errors.xlsx")
            export_errors_excel(rows, out)
            wb = openpyxl.load_workbook(out)
            ws = wb.active
            self.assertEqual(ws.cell(1, 1).value, "店铺")
            self.assertEqual(ws.cell(2, 1).value, "jilmart")
            self.assertEqual(ws.cell(3, 4).value, "导入失败")
            wb.close()
            _close_all_wb()

    def test_generate_sync_filename(self):
        name = generate_sync_filename("jilmart", suffix="_download.xlsx")
        self.assertTrue(name.endswith("_download.xlsx"))
        self.assertIn("jilmart-", name)


if __name__ == "__main__":
    unittest.main(verbosity=2)
