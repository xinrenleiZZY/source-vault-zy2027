# -*- coding: utf-8 -*-
"""
回填飞书云文档（Wiki 链接 / 电子表格直链均可）的"是否完成"列

读取云文档 → 找到已处理 ASIN 所在行 → 将"是否完成"列更新为"是"

支持两种链接:
    - https://xxx.feishu.cn/wiki/<token>        （知识库节点，节点类型须为 sheet）
    - https://xxx.feishu.cn/sheets/<token>      （独立电子表格直链）
    - 纯 token（按 wiki 节点 token 处理，兼容旧用法）

用法:
    python feishu/sync_done_to_wiki.py <wiki_or_sheet_url> B0H1BYW6XB B0GT66GXY1
"""
import sys
import os
import re

sys.path.insert(0, os.path.dirname(__file__))

from feishu_client import FeishuClient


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
    raise ValueError(f"无法提取 token: {text}")


def extract_token(text: str) -> str:
    return extract_token_info(text)[1]


def sync_done_to_wiki(wiki_token_or_url: str, asin_list: list[str]) -> int:
    """
    将云文档中指定 ASIN 的"是否完成"列更新为"是"

    参数:
        wiki_token_or_url: Wiki 链接 / sheets 直链 / 纯 token
        asin_list: 需要标记为已完成的 ASIN 列表

    返回: 成功更新的行数
    """
    asin_set = set(a.upper().strip() for a in asin_list)
    if not asin_set:
        return 0

    kind, token = extract_token_info(wiki_token_or_url)
    client = FeishuClient()

    if kind == "sheet":
        # 独立电子表格直链：token 即 spreadsheet_token
        print(f"文档: (电子表格直链 {token})")
        sheet_result = client.read_spreadsheet(token)
        obj_token = token
        sheets = sheet_result["sheets"]
        data_map = sheet_result["data"]
    else:
        # Wiki 节点：先解析节点类型与真实 obj_token
        node = client.get_wiki_node_info(token)
        obj_type = node.get("obj_type", "")
        obj_token = node.get("obj_token", "")
        title = node.get("title", "")

        if obj_type != "sheet":
            print(f"[ERR] 节点类型为 {obj_type}，仅支持 sheet 类型")
            return 0

        print(f"文档: {title}")

        sheet_result = client.read_spreadsheet(obj_token)
        sheets = sheet_result["sheets"]
        data_map = sheet_result["data"]

    total_updated = 0

    for sh in sheets:
        sid = sh["id"]
        sname = sh["title"]
        sheet_data = data_map.get(sname, {})
        headers = sheet_data.get("headers", [])
        rows = sheet_data.get("rows", [])

        # 找到 ASIN 列和是否完成列的索引
        col_asin = None
        col_done = None
        for idx, h in enumerate(headers):
            h_clean = str(h).strip().upper() if h else ""
            if "ASIN" in h_clean:
                col_asin = idx
            if "是否完成" in h_clean or "完成" in h_clean:
                col_done = idx

        if col_asin is None:
            print(f"  [{sname}] 未找到 ASIN 列，跳过")
            continue
        if col_done is None:
            print(f"  [{sname}] 未找到是否完成列，跳过")
            continue

        # 遍历行，找到匹配的 ASIN
        done_col_letter = chr(col_done + 65)  # 0→A, 3→D
        updated = 0

        for row_idx, row in enumerate(rows):
            if col_asin < len(row):
                cell_asin = str(row[col_asin]).strip().upper()
                if cell_asin in asin_set:
                    # 计算飞书坐标：行号 = header行 + 数据行 + 1
                    feishu_row = 2 + row_idx  # 第1行表头，数据从第2行开始
                    cell_range = f"{done_col_letter}{feishu_row}:{done_col_letter}{feishu_row}"
                    try:
                        client.update_sheet_values(obj_token, sid, cell_range, [["是"]])
                        print(f"  [{sname}] {cell_range} → 是 (ASIN: {cell_asin})")
                        updated += 1
                    except Exception as e:
                        print(f"  [ERR] [{sname}] {cell_range} 更新失败: {e}")

        total_updated += updated

    return total_updated


def main():
    if len(sys.argv) < 3:
        print("用法: python feishu/sync_done_to_wiki.py <wiki_token_or_url> <asin1> [asin2 ...]")
        sys.exit(1)

    wiki_input = sys.argv[1]
    asin_list = sys.argv[2:]

    updated = sync_done_to_wiki(wiki_input, asin_list)
    print(f"\n完成: 已更新 {updated} 行 → 是否完成=是")


if __name__ == "__main__":
    main()
