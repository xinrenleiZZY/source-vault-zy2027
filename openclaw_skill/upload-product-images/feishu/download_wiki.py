"""
下载飞书 Wiki 节点内容到本地文件

支持类型：
  - docx  → 导出为 .txt
  - sheet → 导出为 .xlsx（每个工作表一个文件）
  - bitable → 导出为 .csv

用法:
    python feishu/download_wiki.py                          # 使用 .env WIKI_NODE_TOKEN，保存到 idxlsx/
    python feishu/download_wiki.py <wiki_token>              # 指定 token
    python feishu/download_wiki.py <wiki_url>                # 指定完整 URL
    python feishu/download_wiki.py <wiki_url> -o ./自定义目录 # 自定义输出目录
"""

import os
import re
import sys
import argparse

from feishu_client import FeishuClient

# 默认输出到项目的 idxlsx 目录
_DEFAULT_OUTPUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "idxlsx")


def extract_token_info(text: str) -> tuple[str, str]:
    """从 URL / 纯 token 提取 (类型, token)，类型为 'wiki' 或 'sheet'"""
    m = re.search(r"wiki/(\w+)", text)
    if m:
        return "wiki", m.group(1)
    m = re.search(r"sheets/(\w+)", text)
    if m:
        return "sheet", m.group(1)
    if re.fullmatch(r"\w+", text):
        return "wiki", text
    raise ValueError(f"无法从输入中提取 Wiki 节点 token: {text}")


def extract_token(text: str) -> str:
    """从 URL 或 token 字符串中提取 token"""
    return extract_token_info(text)[1]


def main():
    parser = argparse.ArgumentParser(description="下载飞书 Wiki 节点到本地")
    parser.add_argument("input", nargs="?", default=None,
                        help="Wiki token 或完整 URL（不指定则读取 .env WIKI_NODE_TOKEN）")
    parser.add_argument("-o", "--output", default=None,
                        help=f"输出目录（默认: idxlsx/）")
    args = parser.parse_args()

    # 确定输出目录
    output_dir = args.output or _DEFAULT_OUTPUT
    os.makedirs(output_dir, exist_ok=True)

    # 确定 token 与类型
    if args.input:
        kind, token = extract_token_info(args.input)
    else:
        token = os.getenv("WIKI_NODE_TOKEN", "")
        kind = "wiki"
        if not token:
            print("[ERR] 未指定 Wiki 节点 token。")
            print("  用法: python feishu/download_wiki.py <token_or_url>")
            print("  或设置环境变量 WIKI_NODE_TOKEN")
            sys.exit(1)

    print(f"文档 token: {token}（类型: {kind}）")
    print(f"输出目录: {output_dir}")

    client = FeishuClient()
    sheet_data_map = None

    if kind == "sheet":
        # 独立电子表格直链：token 即 spreadsheet_token
        sheet_result = client.read_spreadsheet(token)
        title = sheet_result.get("title") or token
        obj_type = "sheet"
        obj_token = token
        sheet_data_map = sheet_result["data"]
        print(f"文档标题: {title}")
        print("文档类型: sheet")
    else:
        # 读取节点信息
        node = client.get_wiki_node_info(token)
        title = node.get("title", "untitled")
        obj_type = node.get("obj_type", "")
        obj_token = node.get("obj_token", "")
        print(f"节点标题: {title}")
        print(f"节点类型: {obj_type}")

    # 根据类型下载
    if obj_type == "docx":
        content = client.get_document_raw_content(obj_token)
        filename = os.path.join(output_dir, f"{title}.txt")
        with open(filename, "w", encoding="utf-8") as f:
            f.write(content)
        print(f"[OK] {filename}（{len(content)} 字符）")

    elif obj_type == "sheet":
        try:
            import openpyxl
            from openpyxl.utils import get_column_letter
        except ImportError:
            print("[ERR] 生成 xlsx 需要 openpyxl: pip install openpyxl")
            sys.exit(1)

        if sheet_data_map is None:
            sheet_data_map = client.read_spreadsheet(obj_token)["data"]
        for sheet_name, sheet_data in sheet_data_map.items():
            wb = openpyxl.Workbook()
            ws = wb.active
            ws.title = sheet_name
            rows_data = [sheet_data["headers"]] + sheet_data["rows"]
            for row_idx, row in enumerate(rows_data, 1):
                for col_idx, val in enumerate(row, 1):
                    ws.cell(row=row_idx, column=col_idx, value=val)

            # 自动调整列宽
            for col_idx in range(1, len(sheet_data["headers"]) + 1):
                max_len = 0
                for row_idx in range(1, min(len(rows_data) + 1, 200)):
                    val = ws.cell(row=row_idx, column=col_idx).value
                    if val is not None:
                        length = sum(2 if ord(c) > 127 else 1 for c in str(val))
                        max_len = max(max_len, length)
                ws.column_dimensions[get_column_letter(col_idx)].width = min(max_len + 2, 50)

            filename = os.path.join(output_dir, f"{sheet_name}.xlsx")
            wb.save(filename)
            print(f"[OK] {filename}（{len(rows_data)} 行）")

    elif obj_type == "bitable":
        table_id = os.getenv("TABLE_ID", "")
        if not table_id:
            print("[ERR] 下载多维表格需要 TABLE_ID，请在 .env 中设置")
            sys.exit(1)
        records = client.list_records(obj_token, table_id)
        flat = [FeishuClient.flatten_bitable_record(r) for r in records]
        filename = os.path.join(output_dir, f"{title}.csv")
        FeishuClient.records_to_csv(flat, filename)
        print(f"[OK] {filename}（{len(flat)} 条记录）")

    else:
        print(f"[ERR] 不支持的节点类型: {obj_type}")
        sys.exit(1)


if __name__ == "__main__":
    main()
