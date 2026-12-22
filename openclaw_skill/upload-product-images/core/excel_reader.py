# -*- coding: utf-8 -*-
"""
Excel 读取模块
读取上传图片任务的 xlsx 文件，解析 ASIN、FNSKU、图片地址、是否完成、负责人、说明
同时提供 xlsx 文件复制到 idxlsx 目录的工具函数
"""
import os
import shutil
import openpyxl

from config import DEFAULT_XLSX_PATH


# idxlsx 目录
_IDXLSX_DIR = os.path.dirname(DEFAULT_XLSX_PATH)

# xlsx 列索引（0-based）
COL_ASIN = 0
COL_FNSKU = 1
COL_IMAGE_DIR = 2
COL_DONE = 3        # 是否完成
COL_OWNER = 4       # 负责人
COL_NOTE = 5        # 说明


def read_upload_tasks(xlsx_path: str = None, name_filter: str = None) -> list[dict]:
    """
    读取 xlsx 上传任务列表

    参数:
        xlsx_path: xlsx 文件路径，默认使用 config.DEFAULT_XLSX_PATH
        name_filter: 负责人名字，提供时只处理该负责人的行（不区分大小写）

    返回:
        [{"asin": "B0XXXX", "fnsku": "X00XXXX", "image_dir": "图片处理",
          "done": "是/否", "owner": "张三", "note": ""}, ...]

    跳过条件：
        - ASIN 为空
        - 是否完成 = "是"
        - name_filter 指定时，负责人不等于 name_filter
    """
    path = xlsx_path or DEFAULT_XLSX_PATH
    if not os.path.exists(path):
        raise FileNotFoundError(f"xlsx 文件不存在: {path}")

    wb = openpyxl.load_workbook(path, read_only=True)
    ws = wb.active

    tasks = []
    skipped_done = 0
    skipped_owner = 0

    for row_idx, row in enumerate(ws.iter_rows(min_row=2, values_only=True), start=2):
        if not row or len(row) < 3:
            continue

        # 读取所有列
        vals = [str(r).strip() if r else "" for r in row]
        while len(vals) < 6:
            vals.append("")

        asin = vals[COL_ASIN]
        fnsku = vals[COL_FNSKU]
        image_dir = vals[COL_IMAGE_DIR]
        done = vals[COL_DONE] if len(vals) > COL_DONE else ""
        owner = vals[COL_OWNER] if len(vals) > COL_OWNER else ""
        note = vals[COL_NOTE] if len(vals) > COL_NOTE else ""

        # 跳过空行
        if not asin:
            continue

        # 跳过已完成
        if done in ("是", "yes", "Yes", "YES", "完成", "已完成"):
            skipped_done += 1
            continue

        # 负责人过滤
        if name_filter and owner.lower() != name_filter.lower():
            skipped_owner += 1
            continue

        tasks.append({
            "asin": asin.upper(),
            "fnsku": fnsku.upper(),
            "image_dir": image_dir,
            "done": done,
            "owner": owner,
            "note": note,
        })

    wb.close()

    if skipped_done:
        print(f"  跳过已完成: {skipped_done} 条")
    if skipped_owner:
        print(f"  跳过非负责人[{name_filter}]: {skipped_owner} 条")
    print(f"  有效任务: {len(tasks)} 条")

    return tasks


def copy_xlsx_to_idxlsx(source_path: str, target_name: str = None) -> str:
    """将外部 xlsx 文件复制到 idxlsx 目录"""
    if not os.path.exists(source_path):
        raise FileNotFoundError(f"源文件不存在: {source_path}")

    os.makedirs(_IDXLSX_DIR, exist_ok=True)

    if target_name is None:
        target_name = os.path.basename(source_path)

    dest_path = os.path.join(_IDXLSX_DIR, target_name)

    if os.path.abspath(source_path) == os.path.abspath(dest_path):
        return dest_path

    shutil.copy2(source_path, dest_path)
    return dest_path


def list_idxlsx() -> list[str]:
    """列出 idxlsx 目录下所有 xlsx 文件"""
    if not os.path.isdir(_IDXLSX_DIR):
        return []
    return sorted([
        f for f in os.listdir(_IDXLSX_DIR)
        if f.endswith(".xlsx") and not f.startswith("~$")
    ])


def mark_as_done(xlsx_path: str, asin_list: list[str]):
    """将指定 ASIN 的"是否完成"列标记为"是"

    参数:
        xlsx_path: xlsx 文件路径
        asin_list: 需要标记为已完成的 ASIN 列表
    """
    if not asin_list:
        return
    if not os.path.exists(xlsx_path):
        print(f"[WARN] xlsx 不存在，无法标记完成: {xlsx_path}")
        return

    asin_set = set(a.upper().strip() for a in asin_list)
    wb = openpyxl.load_workbook(xlsx_path)
    ws = wb.active

    updated = 0
    for row in ws.iter_rows(min_row=2):
        cell_as = row[COL_ASIN] if len(row) > COL_ASIN else None
        if cell_as and cell_as.value:
            if str(cell_as.value).strip().upper() in asin_set:
                done_cell = row[COL_DONE] if len(row) > COL_DONE else None
                if done_cell:
                    done_cell.value = "是"
                    updated += 1

    wb.save(xlsx_path)
    wb.close()
    print(f"  已标记完成: {updated} 条 → {os.path.basename(xlsx_path)}")


def generate_template(output_path: str = None):
    """生成上传产品图片任务模板 xlsx"""
    import openpyxl
    path = output_path or os.path.join(_IDXLSX_DIR, "模版文件.xlsx")
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "上传任务"

    headers = ["ASIN", "FNSKU", "图片地址", "是否完成", "负责人", "说明"]
    for col_idx, h in enumerate(headers, 1):
        ws.cell(row=1, column=col_idx, value=h)

    # 示例数据
    ws.cell(row=2, column=1, value="B0H1BYW6XB")
    ws.cell(row=2, column=2, value="X00542D1HJ")
    ws.cell(row=2, column=3, value="")
    ws.cell(row=2, column=4, value="否")
    ws.cell(row=2, column=5, value="张三")
    ws.cell(row=2, column=6, value="示例说明")

    # 调整列宽
    ws.column_dimensions['A'].width = 14
    ws.column_dimensions['B'].width = 14
    ws.column_dimensions['C'].width = 40
    ws.column_dimensions['D'].width = 10
    ws.column_dimensions['E'].width = 10
    ws.column_dimensions['F'].width = 20

    wb.save(path)
    wb.close()
    print(f"模板已生成: {path}")
    return path
