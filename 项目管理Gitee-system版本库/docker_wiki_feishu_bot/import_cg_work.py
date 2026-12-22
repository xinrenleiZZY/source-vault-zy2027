"""
从 JSON 文件导入数据到飞书电子表格（全量替换模式）

JSON 格式（cg_wiki_sheet.json）:
    {"name": "产品", "type": "sheet", "data": {"headers": [...], "rows": [...]}}

流程：
  1. 写入表头（第1行）
  2. 写入数据行（从第2行开始）
  3. 清空剩余所有行（避免旧数据残留）

用法:
    python import_cg_work.py
"""

import json
import os
import sys

import jxspace_storage
from feishu_client import FeishuClient


def resolve_wiki_node_token() -> str:
    """优先使用调用方参数，其次读取采购部当前配置，最后使用环境变量。"""
    if len(sys.argv) > 1 and sys.argv[1].strip():
        return sys.argv[1].strip()

    settings_path = jxspace_storage.path(
        "framework",
        "settings.json",
        local_root=os.path.join(os.path.dirname(__file__), "jxspace-framework"),
    )
    try:
        settings = json.loads(settings_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        settings = {}
    token = str(settings.get("wiki_node_token", "")).strip()
    if token:
        return token
    return os.getenv("WIKI_NODE_TOKEN", "").strip()


def main():
    wiki_node_token = resolve_wiki_node_token()
    if not wiki_node_token:
        print("[ERR] 未配置 Wiki 节点 Token（WIKI_NODE_TOKEN）")
        raise SystemExit(1)

    data_dir = os.getenv("MONITOR_DATA_DIR", os.path.dirname(__file__))
    json_path = jxspace_storage.path(
        "monitor",
        "cg_wiki_sheet.json",
        local_root=data_dir,
    )
    with json_path.open("r", encoding="utf-8") as f:
        payload = json.load(f)

    sheet_name = payload["name"]
    headers = payload["data"]["headers"]
    rows = payload["data"]["rows"]

    print(f"目标工作表: {sheet_name}")
    print(f"表头: {headers}")
    print(f"数据行数: {len(rows)}")

    client = FeishuClient()

    spreadsheet_token, _ = client.resolve_wiki_sheet(wiki_node_token)

    meta = client.get_sheet_meta(spreadsheet_token)
    sheets = meta.get("data", {}).get("sheets", [])
    target_sheet = None
    for sh in sheets:
        if sh["title"] == sheet_name:
            target_sheet = sh
            break

    if not target_sheet:
        print(f"[ERR] 未找到名为 '{sheet_name}' 的工作表")
        return

    sheet_id = target_sheet["sheetId"]
    row_count = target_sheet.get("rowCount", 200)
    col_count = len(headers)
    end_col = chr(min(col_count - 1, 25) + 65)

    # 1. 写入表头（第1行）
    header_range = f"A1:{end_col}1"
    client.update_sheet_values(spreadsheet_token, sheet_id, header_range, [headers])
    print(f"  表头已写入: {header_range}")

    # 2. 写入数据行（从第2行开始）
    if rows:
        data_end_row = 1 + len(rows)
        data_range = f"A2:{end_col}{data_end_row}"
        client.update_sheet_values(spreadsheet_token, sheet_id, data_range, rows)
        print(f"  数据已写入: A2 → {end_col}{data_end_row} ({len(rows)} 行)")
    else:
        data_end_row = 1

    # 3. 清空剩余行（从 data_end_row+1 到 sheet 最大行）
    clear_start = data_end_row + 1
    if clear_start <= row_count:
        # 生成空行数据
        empty_row = [""] * col_count
        empty_rows = [empty_row] * (row_count - data_end_row)
        clear_range = f"A{clear_start}:{end_col}{row_count}"
        client.update_sheet_values(spreadsheet_token, sheet_id, clear_range, empty_rows)
        print(f"  已清空多余行: A{clear_start} → {end_col}{row_count} ({(row_count - data_end_row)} 行)")

    print(f"[OK] 成功导入 {len(rows)} 行数据到「{sheet_name}」工作表（先清空后写入）")


if __name__ == "__main__":
    main()
