"""Excel 文件读写工具"""

import os
import re
import shutil
from datetime import datetime
from pathlib import Path
from typing import List, Dict, Optional

import openpyxl
from openpyxl import Workbook
from openpyxl.utils import get_column_letter

from config.settings import (
    TEMPLATES_DIR, OUTPUT_DIR, OUTPUT_2_DIR, OUTPUT_3_DIR,
    REQUIREMENTS_DIR, MODE_FILE_DIR,
)


def resolve_template_path(template_name: str) -> Path:
    """解析模板文件路径：优先需求目录，其次备用目录 mode_file

    Args:
        template_name: 模板文件名（如 ProductOnboardingTemplate模板.xlsm）

    Returns:
        模板文件完整路径；两处均不存在时返回需求目录下的路径（由调用方兜底处理）
    """
    primary = REQUIREMENTS_DIR / template_name
    if primary.exists():
        return primary
    backup = MODE_FILE_DIR / template_name
    if backup.exists():
        print(f"[Excel] 需求目录未找到模板 {template_name}，使用备用目录: {backup}")
        return backup
    return primary


def copy_template(template_name: str, output_name: str = None) -> str:
    """从需求目录（或备用目录 mode_file）复制模板到 data/templates

    Args:
        template_name: 模板文件名（如 ProductOnboardingTemplate模板.xlsm）
        output_name: 输出文件名（可选）

    Returns:
        复制后的文件路径
    """
    src = resolve_template_path(template_name)
    if not src.exists():
        raise FileNotFoundError(f"模板文件不存在（需求目录/备用目录均无）: {src}")

    dst_name = output_name or template_name
    dst = TEMPLATES_DIR / dst_name
    shutil.copy2(str(src), str(dst))
    print(f"[Excel] 模板已复制: {dst}")
    return str(dst)


def open_workbook(filepath: str, data_only: bool = True) -> Workbook:
    """打开 Excel 工作簿"""
    return openpyxl.load_workbook(filepath, data_only=data_only)


def save_workbook(wb: Workbook, filepath: str) -> str:
    """保存工作簿"""
    wb.save(filepath)
    print(f"[Excel] 已保存: {filepath}")
    return filepath


def generate_output_filename(prefix: str, store_name: str, suffix: str = ".xlsx",
                             output_dir: Path = None) -> str:
    """生成输出文件名: {prefix}-{store_name}-{date}{suffix}

    Args:
        prefix: 文件名前缀（如 "ProductOnboardingTemplate"）
        store_name: 店铺名
        suffix: 文件后缀
        output_dir: 产物目录，默认 OUTPUT_DIR（data/output）

    Returns:
        完整的输出文件路径
    """
    date_str = datetime.now().strftime("%Y%m%d")
    filename = f"{prefix}-{store_name}-{date_str}{suffix}"
    return str((output_dir or OUTPUT_DIR) / filename)


def generate_opr_filename(store_name: str, output_dir: Path = None) -> str:
    """生成 OPR 文件名: 开启OPR-{store_name}-{date}.xlsm

    Empty_Template 模板为 .xlsm（含 VBA/校验），须保持 .xlsm 后缀上传，
    否则亚马逊前端校验拒绝（实测 "File not uploaded"）。
    """
    return generate_output_filename("开启OPR", store_name, suffix=".xlsm", output_dir=output_dir)


def generate_onboarding_filename(store_name: str) -> str:
    """生成加入透明计划文件名: ProductOnboardingTemplate-{store_name}-{date}.xlsm"""
    return generate_output_filename("ProductOnboardingTemplate", store_name, suffix=".xlsm")


def generate_import_filename(store_name: str, output_dir: Path = None) -> str:
    """生成导入透明计划文件名: 导入透明计划商品-{store_name}-{date}.xlsx

    Args:
        store_name: 店铺名
        output_dir: 产物目录，默认阶段一 OUTPUT_DIR（data/output）；
                    阶段二传入 OUTPUT_2_DIR（data/output_2）
    """
    return generate_output_filename("导入透明计划商品", store_name, output_dir=output_dir)


def generate_sync_filename(store_name: str, suffix: str = "") -> str:
    """生成同步文件名: {store_name}-{date}{suffix}

    Args:
        store_name: 店铺名
        suffix: 后缀（如 ".xlsx"、"_download.xlsx"），默认 ".xlsx"
    """
    if not suffix:
        suffix = ".xlsx"
    date_str = datetime.now().strftime("%Y%m%d")
    return str(OUTPUT_DIR / f"{store_name}-{date_str}{suffix}")


def format_opr_date(value) -> str:
    """把 OPR 开启日期统一转为亚马逊要求的 MM/DD/YYYY 格式

    兼容输入：YYYY-MM-DD、MM/DD/YYYY、datetime/date 对象、时间戳字符串
    """
    if value is None or str(value).strip() == "":
        return ""
    if isinstance(value, datetime):
        return value.strftime("%m/%d/%Y")
    text = str(value).strip()
    # 已符合 MM/DD/YYYY
    if len(text) == 10 and text[2] == "/" and text[5] == "/":
        return text
    # YYYY-MM-DD / YYYY/M/D / M/D/YYYY（如 9/10/2026）等
    for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%Y.%m.%d", "%Y%m%d", "%m/%d/%Y"):
        try:
            return datetime.strptime(text, fmt).strftime("%m/%d/%Y")
        except ValueError:
            continue
    # 最后兜底：原样返回并提示
    print(f"[Excel] 无法解析 OPR 日期: {value!r}，按原样写入")
    return text


def clean_transparency_status(status: str) -> str:
    """透明标签状态二次清洗（需求：A-透明标签手动同步自动化需求）

    Enrolled / OPR Pending            -> Enrolled
    OPR Scheduled for + 日期          -> In OPR
    Protected                         -> Protected（不变）
    """
    text = (status or "").strip()
    if not text:
        return ""
    lower = text.lower()
    if "opr scheduled for" in lower:
        return "In OPR"
    if "opr pending" in lower or "enrolled" in lower:
        return "Enrolled"
    if "protected" in lower:
        return "Protected"
    return text


def parse_transparency_file(file_path: str) -> List[dict]:
    """解析透明计划网站下载的 products 表（transparency product xlsx）

    表头支持中英文别名（Brand / Product Name / Product Status / GTIN / ASIN / FNSKU / Seller SKU），
    并应用状态二次清洗规则：
        Enrolled / OPR Pending            -> Enrolled
        OPR Scheduled for + 日期          -> In OPR
        Protected                         -> Protected（不变）

    Args:
        file_path: 从透明计划网站下载的 xlsx 路径

    Returns:
        产品列表，每项含 asin/title/msku/fnsku/label_type/gtin/brand/status
    """
    products: List[dict] = []
    alias = {
        "asin": ["asin"],
        "title": ["productname", "title", "producttitle"],
        "msku": ["sellersku", "sku", "msku"],
        "fnsku": ["fnsku"],
        "label_type": ["labeltype", "标签类型"],
        "gtin": ["gtin", "upc", "ean"],
        "brand": ["brand", "brandname", "品牌名"],
        "status": ["productstatus", "status", "状态"],
    }

    def norm(v) -> str:
        if v is None:
            return ""
        s = str(v).strip().lower().replace("*", "")
        return re.sub(r"[^a-z0-9\u4e00-\u9fff]", "", s)

    wb = None
    try:
        # 普通模式加载（下载表数据量小），避免 read_only 在 Windows 上句柄释放不及时
        wb = openpyxl.load_workbook(file_path)
        ws = wb.active

        # 解析表头（前 6 行内查找），字段 -> 列索引；记录表头所在行，数据从表头下一行开始
        headers = {}
        header_row = 1
        for row_idx, row in enumerate(ws.iter_rows(min_row=1, max_row=6, values_only=True), start=1):
            for col_idx, val in enumerate(row):
                if val:
                    key = norm(val)
                    if key and key not in headers:
                        headers[key] = col_idx
            # 表头已含 asin 字段，则认为表头行确定
            if any(norm(k) in headers for k in ("asin",)):
                header_row = row_idx
                break

        col_of = {}
        for field, keys in alias.items():
            for k in keys:
                if norm(k) in headers:
                    col_of[field] = headers[norm(k)]
                    break

        def cell(row, field) -> str:
            idx = col_of.get(field)
            if idx is None or idx >= len(row):
                return ""
            return str(row[idx]).strip() if row[idx] is not None else ""

        # 读取数据行（表头下一行起）
        for row in ws.iter_rows(min_row=header_row + 1, values_only=True):
            if not any(row):
                continue
            asin = cell(row, "asin")
            if not asin:
                continue
            products.append({
                "asin": asin,
                "title": cell(row, "title"),
                "msku": cell(row, "msku"),
                "fnsku": cell(row, "fnsku"),
                "label_type": cell(row, "label_type") or "Label4",
                "gtin": cell(row, "gtin"),
                "brand": cell(row, "brand"),
                "status": clean_transparency_status(cell(row, "status")),
            })
    except Exception as e:
        print(f"[解析] 读取文件失败: {e}")
    finally:
        if wb is not None:
            try:
                wb.close()
            except Exception:
                pass

    return products


def _normalize_label_type(value) -> str:
    """把标签类型归一化为官方模板校验值（1-6 数字）

    官方 ProductOnboardingTemplate 的 Label type 列下拉仅接受 1,2,3,4,5,6，
    兼容 "Label4" / "Label 4" / 4 等写法，默认 Label4 -> "4"。
    """
    if value is None or str(value).strip() == "":
        return "4"
    s = str(value).strip().lower().replace("label", "").replace(" ", "")
    if s.isdigit() and 1 <= int(s) <= 6:
        return s
    return "4"


def _normalize_product_identifier(value) -> str:
    """把产品标识符归一化为官方模板校验值（GTIN/SKU/FNSKU）"""
    if value is None or str(value).strip() == "":
        return "GTIN"
    s = str(value).strip().upper()
    return s if s in ("GTIN", "SKU", "FNSKU") else "GTIN"


def _parse_data_start_row(ws) -> Optional[int]:
    """解析官方模板数据起始行：优先 P1 元数据 dataStartRowIndex，其次定位 "Brand Name" 表头行下一行"""
    data_start = None
    meta = ws.cell(1, 16).value
    if isinstance(meta, str) and "dataStartRowIndex=" in meta:
        try:
            data_start = int(meta.split("dataStartRowIndex=")[1].split(";")[0]) + 1
        except (ValueError, IndexError):
            data_start = None
    if not data_start:
        for r in range(1, 20):
            head_val = ws.cell(r, 1).value
            if head_val and "brand name" in str(head_val).lower():
                data_start = r + 1
                break
    return data_start


def validate_gtin_checksum(gtin) -> bool:
    """校验 GTIN 家族校验位（GTIN-8 / UPC-A 12 / EAN-13 / GTIN-14）

    UPC/EAN 校验算法：从右往左第 1 位是校验位，其余数字从第 2 位起按 3,1,3,1... 加权求和。
    """
    s = re.sub(r"\D", "", str(gtin or ""))
    if len(s) not in (8, 12, 13, 14):
        return False
    total = 0
    for i in range(len(s) - 1):
        pos = len(s) - i  # 从右往左从 1 开始（校验位占第 1 位）
        total += int(s[i]) * (3 if pos % 2 == 0 else 1)
    return (10 - total % 10) % 10 == int(s[-1])


def verify_onboarding_excel(file_path: str, expected_products: List[Dict] = None):
    """读回校验已生成的 ProductOnboardingTemplate（交付锁，R7）

    断言规则：
    - GTIN(UPC) 唯一且校验位合法（GTIN-8/UPC-A/EAN-13/GTIN-14）
    - ASIN 非空、唯一
    - Brand / Product Title 非空
    - Label Type == "4"、Product Identifier == "GTIN"
    - 与 expected_products（写入前数据）逐 ASIN 比对 GTIN/Brand 完全一致，且无预期外 ASIN

    Args:
        file_path: 生成的 xlsm 文件
        expected_products: 写入该文件用的产品列表（含 asin/gtin/upc/brand-name/brand）

    Returns:
        (ok, errors)；errors 每项 {row, field, msg}
    """
    errors: List[dict] = []
    wb = None
    try:
        wb = openpyxl.load_workbook(file_path, data_only=True)
    except Exception as e:
        return False, [{"row": "-", "field": "file", "msg": f"无法打开文件校验: {e}"}]
    try:
        ws = wb["Enroll your products"] if "Enroll your products" in wb.sheetnames else wb.active
        data_start = _parse_data_start_row(ws) or 8
        seen_gtin: Dict[str, int] = {}
        seen_asin: Dict[str, int] = {}
        rows_read: List[int] = []
        for r in range(data_start, data_start + 1000):
            asin = str(ws.cell(r, 5).value or "").strip()
            gtin = str(ws.cell(r, 4).value or "").strip()
            if not asin and not gtin:
                if rows_read:  # 数据区后连续空行视为结束
                    break
                continue
            brand = str(ws.cell(r, 1).value or "").strip()
            title = str(ws.cell(r, 2).value or "").strip()
            label = str(ws.cell(r, 9).value or "").strip()
            identifier = str(ws.cell(r, 10).value or "").strip()
            rows_read.append(r)

            if not asin:
                errors.append({"row": r, "field": "ASIN", "msg": "ASIN 为空（可能行列错位）"})
            elif asin in seen_asin:
                errors.append({"row": r, "field": "ASIN", "msg": f"ASIN 重复: {asin}（上行 {seen_asin[asin]}）"})
            seen_asin[asin] = r

            if not gtin:
                errors.append({"row": r, "field": "GTIN", "msg": "GTIN(UPC) 为空"})
            elif gtin in seen_gtin:
                errors.append({"row": r, "field": "GTIN", "msg": f"GTIN(UPC) 重复: {gtin}（上行 {seen_gtin[gtin]}）"})
            else:
                seen_gtin[gtin] = r
                if not validate_gtin_checksum(gtin):
                    errors.append({"row": r, "field": "GTIN", "msg": f"GTIN 校验位不合法: {gtin}"})

            if not brand:
                errors.append({"row": r, "field": "Brand", "msg": "Brand 为空"})
            if not title:
                errors.append({"row": r, "field": "Title", "msg": "Product Title 为空"})
            if label != "4":
                errors.append({"row": r, "field": "LabelType", "msg": f"Label Type 应为 4，实际 {label!r}"})
            if identifier != "GTIN":
                errors.append({"row": r, "field": "Identifier", "msg": f"Product Identifier 应为 GTIN，实际 {identifier!r}"})

            if expected_products:
                exp = next((p for p in expected_products if str(p.get("asin", "")).strip() == asin), None)
                if exp is None:
                    errors.append({"row": r, "field": "ASIN", "msg": f"文件出现预期外的 ASIN: {asin}"})
                else:
                    exp_gtin = str(exp.get("gtin") or exp.get("upc") or "").strip()
                    if exp_gtin and exp_gtin != gtin:
                        errors.append({"row": r, "field": "GTIN", "msg": f"GTIN 与数据源不一致: 文件={gtin} 预期={exp_gtin}"})
                    exp_brand = str(exp.get("brand-name") or exp.get("brand") or "").strip()
                    if exp_brand and exp_brand != brand:
                        errors.append({"row": r, "field": "Brand", "msg": f"Brand 与数据源不一致: 文件={brand} 预期={exp_brand}"})

        if expected_products:
            for p in expected_products:
                if str(p.get("asin", "")).strip() not in seen_asin:
                    errors.append({"row": "-", "field": "ASIN", "msg": f"数据源 ASIN 未写入文件: {p.get('asin')}"})
        return len(errors) == 0, errors
    finally:
        if wb is not None:
            try:
                wb.close()
            except Exception:
                pass


def read_onboarding_rows(file_path: str) -> List[dict]:
    """读取已生成模板的数据行：ASIN(E 列) 与 GTIN(D 列，即 UPC)

    供 build 生成文件后调 UPC 实时库审核时使用（逐行读回表格列，校验 GTIN=UPC / ASIN 原样）。
    """
    rows: List[dict] = []
    wb = None
    try:
        wb = openpyxl.load_workbook(file_path, data_only=True)
        ws = wb["Enroll your products"] if "Enroll your products" in wb.sheetnames else wb.active
        data_start = _parse_data_start_row(ws) or 8
        for r in range(data_start, data_start + 1000):
            asin = str(ws.cell(r, 5).value or "").strip()
            gtin = str(ws.cell(r, 4).value or "").strip()
            if not asin and not gtin:
                if rows:
                    break
                continue
            rows.append({"row": r, "asin": asin, "gtin": gtin})
        return rows
    finally:
        if wb is not None:
            try:
                wb.close()
            except Exception:
                pass


def create_onboarding_excel(products: List[Dict], output_path: str, brand_name: str = "") -> str:
    """创建 ProductOnboardingTemplate 格式的 Excel

    Args:
        products: 产品信息列表，每项包含 brand-name, product-title, sku, gtin, asin 等
        output_path: 输出路径
        brand_name: 品牌名

    Returns:
        输出文件路径

    注意：官方模板表头/校验区位于前几行，真实数据区从模板元数据
    dataStartRowIndex（0 基索引，示例数据行在第 8 行）开始，不可从第 1 行写入。
    """
    wb = None
    try:
        try:
            wb = openpyxl.load_workbook(resolve_template_path("ProductOnboardingTemplate模板.xlsm"), keep_vba=True)
        except:
            wb = Workbook()

        if "Enroll your products" in wb.sheetnames:
            ws = wb["Enroll your products"]
        else:
            ws = wb.active
            ws.title = "Enroll your products"

        # 数据起始行：优先模板元数据 dataStartRowIndex，其次表头定位，兜底第 8 行
        data_start = _parse_data_start_row(ws) or 8

        if not products:
            wb.save(output_path)
            print(f"[Excel] 无产品数据，仅保留模板: {output_path}")
            return output_path

        # 清空旧数据区（最多 1000 行，官方模板上限），避免残留上次写入
        for r in range(data_start, data_start + 1000):
            for c in range(1, 16):
                ws.cell(r, c).value = None

        # 写入数据（列顺序与官方模板一致：A-O）
        for row_idx, prod in enumerate(products, 2):
            r = data_start + row_idx - 2
            ws.cell(r, 1, prod.get("brand-name") or brand_name)
            ws.cell(r, 2, prod.get("product-title") or prod.get("title", ""))
            ws.cell(r, 3, prod.get("sku") or prod.get("msku", ""))
            ws.cell(r, 4, prod.get("gtin") or prod.get("upc", ""))
            ws.cell(r, 5, prod.get("asin", ""))
            ws.cell(r, 6, prod.get("man-country") or "China")
            ws.cell(r, 7, prod.get("man-state", ""))
            ws.cell(r, 8, prod.get("man-city", ""))
            ws.cell(r, 9, _normalize_label_type(prod.get("label-type") or prod.get("label_type")))
            ws.cell(r, 10, _normalize_product_identifier(prod.get("product-identifier") or "GTIN"))
            ws.cell(r, 11, prod.get("fnsku", ""))
            ws.cell(r, 12, prod.get("use-brand-logo") or "No")
            ws.cell(r, 13, prod.get("label-call-to-action", ""))
            ws.cell(r, 14, prod.get("ipp-lang", ""))
            ws.cell(r, 15, prod.get("dual-codes-type", ""))

        # 格式修复：调整数据区行高与关键列列宽，避免长标题过度换行导致行高/列宽不适
        # 官方模板列: A=brand B=product-title C=sku D=gtin E=asin F=man-country ... O=dual-codes-type
        width_map = {
            "B": 48,   # Product Title：放宽，减少换行（约每行 46 字符）
            "C": 22,   # Product SKU (Optional except for labels with SKU identifier)
            "D": 16,   # GTIN (UPC/EAN)
            "E": 16,   # ASIN
            "F": 13,   # Manufacturing Country
            "O": 16,   # Dual codes type
        }
        for col, w in width_map.items():
            ws.column_dimensions[col].width = w

        # 行高按 B 列标题长度估算换行行数（列宽 48 约每行 46 字符，每行 15 磅，留少量余量）
        for row_idx, prod in enumerate(products, 2):
            r = data_start + row_idx - 2
            title = str(prod.get("product-title") or prod.get("title") or "")
            lines = max(1, (len(title) + 45) // 46)
            ws.row_dimensions[r].height = 15 * lines + 3

        wb.save(output_path)
        print(f"[Excel] 已创建加入透明计划表格: {output_path}")
        return output_path
    finally:
        if wb is not None:
            wb.close()


def create_opr_excel(products: List[Dict], output_path: str, mandatory_info: str = "") -> str:
    """创建 OPR 开启表格（Empty_Template 格式）

    Args:
        products: 产品信息，每项包含 gtin, opr_date
        output_path: 输出路径
        mandatory_info: Mandatory Information

    Returns:
        输出文件路径
    """
    wb = None
    try:
        try:
            wb = openpyxl.load_workbook(resolve_template_path("Empty_Template模板.xlsm"), keep_vba=True)
        except:
            wb = Workbook()

        # ---- Sheet: Add products and OPR dates ----
        sheet_name = "Add products and OPR dates"
        if sheet_name in wb.sheetnames:
            ws = wb[sheet_name]
        else:
            ws = wb.active
            ws.title = sheet_name

        # 官方模板第 3 行已是表头（GTIN / OPR turn on date），第 4 行为示例行，保留不动；
        # 数据从第 5 行开始写入，日期统一转为 MM/DD/YYYY
        if not products:
            wb.save(output_path)
            print(f"[Excel] 无产品数据，仅保留模板: {output_path}")
            return output_path

        for r in range(5, 5 + 500):
            ws.cell(r, 1).value = None
            ws.cell(r, 2).value = None

        for row_idx, prod in enumerate(products, 5):
            ws.cell(row_idx, 1, prod.get("gtin", ""))
            ws.cell(row_idx, 2, format_opr_date(prod.get("opr_date", "")))

        # ---- Sheet: Add distributors ----
        dist_sheet_name = "Add distributors"
        if dist_sheet_name in wb.sheetnames:
            ws2 = wb[dist_sheet_name]
            ws2.cell(3, 1, mandatory_info)  # Merchant Token

        wb.save(output_path)
        print(f"[Excel] 已创建 OPR 表格: {output_path}")
        return output_path
    finally:
        if wb is not None:
            wb.close()


def create_import_excel(products: List[Dict], output_path: str, lingxing_account: str = "") -> str:
    """创建导入透明计划商品模板（拷贝官方模板后填写）

    Args:
        products: 产品信息，每项含 asin, msku, fnsku, title, label_type, gtin, brand
        output_path: 输出路径
        lingxing_account: 领星透明计划账号

    Returns:
        输出文件路径
    """
    wb = None
    try:
        try:
            wb = openpyxl.load_workbook(resolve_template_path("导入透明计划商品模板.xlsx"))
            ws = wb.active
        except Exception:
            wb = Workbook()
            ws = wb.active
            ws.title = "Sheet1"
            headers = ["*透明计划账号", "*ASIN", "MSKU", "FNSKU", "*标题", "状态", "*标签类型", "*GTIN", "品牌名"]
            for col, h in enumerate(headers, 1):
                ws.cell(1, col, h)

        for row_idx, prod in enumerate(products, 2):
            ws.cell(row_idx, 1, prod.get("account", lingxing_account))
            ws.cell(row_idx, 2, prod.get("asin", ""))
            # 第 3/4 列（MSKU / FNSKU）不需要填，留空
            ws.cell(row_idx, 5, prod.get("title", ""))
            ws.cell(row_idx, 6, prod.get("status") or "Enrolled")
            ws.cell(row_idx, 7, prod.get("label_type") or "Label4")
            ws.cell(row_idx, 8, prod.get("gtin", ""))
            ws.cell(row_idx, 9, prod.get("brand", ""))

        wb.save(output_path)
        print(f"[Excel] 已创建导入透明计划表格: {output_path}")
        return output_path
    finally:
        if wb is not None:
            wb.close()


def export_errors_excel(rows: List[Dict], output_path: str) -> str:
    """导出错误汇总：透明计划报错-日期.xlsx

    Args:
        rows: StateStore.list_errors() 的结果，每项含 store/asin/step/error/error_date
        output_path: 输出路径
    """
    wb = Workbook()
    try:
        ws = wb.active
        ws.title = "报错汇总"
        headers = ["店铺", "ASIN", "步骤", "错误原因", "时间"]
        for col, h in enumerate(headers, 1):
            ws.cell(1, col, h)

        for row_idx, err in enumerate(rows, 2):
            ws.cell(row_idx, 1, err.get("store", ""))
            ws.cell(row_idx, 2, err.get("asin", ""))
            ws.cell(row_idx, 3, err.get("step", ""))
            ws.cell(row_idx, 4, err.get("error", ""))
            ws.cell(row_idx, 5, err.get("error_date", ""))

        wb.save(output_path)
        print(f"[Excel] 已导出报错汇总: {output_path}")
        return output_path
    finally:
        wb.close()
