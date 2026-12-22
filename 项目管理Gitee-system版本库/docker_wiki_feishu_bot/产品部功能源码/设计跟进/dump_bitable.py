"""
读取飞书多维表格「设计跟进表」→ 保存为 JSON

用法:
    python dump_bitable.py                          # 使用 .env 配置
    python dump_bitable.py <wiki_token> <table_id>   # 手动指定参数

输出:
    设计跟进表_20260701.json
"""

import json
import os
import sys
import time
from datetime import datetime

# 依赖：pip install requests python-dotenv
import requests
from dotenv import load_dotenv

load_dotenv()

# ============================================================
# 配置
# ============================================================
FEISHU_APP_ID = os.getenv("FEISHU_APP_ID", "")
FEISHU_APP_SECRET = os.getenv("FEISHU_APP_SECRET", "")
WIKI_NODE_TOKEN = "OTc3w2RkziwncEkdzAccycpqnZg"
TABLE_ID = "tbldcWFnKfqte6xd"
BATCH_SIZE = 8  # 每次搜索的字段数（飞书限制单次不能查太多字段）


# ============================================================
# 飞书 API 工具
# ============================================================

TOKEN_CACHE = {"token": None, "expire_at": 0}
BASE_URL = "https://open.feishu.cn/open-apis"


def get_token() -> str:
    """获取 tenant_access_token（自动缓存）"""
    now = time.time()
    if TOKEN_CACHE["token"] and now < TOKEN_CACHE["expire_at"] - 60:
        return TOKEN_CACHE["token"]

    resp = requests.post(
        f"{BASE_URL}/auth/v3/tenant_access_token/internal",
        headers={"Content-Type": "application/json; charset=utf-8"},
        json={"app_id": FEISHU_APP_ID, "app_secret": FEISHU_APP_SECRET},
    )
    data = resp.json()
    if data.get("code") != 0:
        raise RuntimeError(f"获取 token 失败: {data.get('msg', '')} (code={data.get('code')})")

    TOKEN_CACHE["token"] = data["tenant_access_token"]
    TOKEN_CACHE["expire_at"] = now + data.get("expire", 7200)
    return TOKEN_CACHE["token"]


def _headers() -> dict:
    return {
        "Authorization": f"Bearer {get_token()}",
        "Content-Type": "application/json; charset=utf-8",
    }


def _get(path: str, params: dict = None) -> dict:
    resp = requests.get(f"{BASE_URL}{path}", headers=_headers(), params=params)
    data = resp.json()
    if data.get("code") != 0:
        raise RuntimeError(f"GET {path} 失败: {data.get('msg', '')} (code={data.get('code')})")
    return data


def _post(path: str, payload: dict) -> dict:
    resp = requests.post(f"{BASE_URL}{path}", headers=_headers(), json=payload)
    data = resp.json()
    if data.get("code") != 0:
        raise RuntimeError(f"POST {path} 失败: {data.get('msg', '')} (code={data.get('code')})")
    return data


# ============================================================
# 核心逻辑
# ============================================================

def resolve_bitable_app_token(wiki_node_token: str) -> str:
    """通过 Wiki 节点 token 获取多维表格 app_token"""
    node = _get("/wiki/v2/spaces/get_node", params={"token": wiki_node_token})
    n = node.get("data", {}).get("node", {})
    if n.get("obj_type") != "bitable":
        raise RuntimeError(f"节点类型不是多维表格: {n.get('obj_type')}")
    return n["obj_token"]


def fetch_all_fields(app_token: str, table_id: str) -> list[str]:
    """获取数据表所有字段名"""
    data = _get(f"/bitable/v1/apps/{app_token}/tables/{table_id}/fields")
    return [f["field_name"] for f in data.get("data", {}).get("items", [])]


def search_records(app_token: str, table_id: str, field_names: list[str]) -> list[dict]:
    """用 search API 读取一批字段的数据，返回 [{record_id, fields}, ...]"""
    all_records = []
    page_token = None

    while True:
        payload = {
            "page_size": 500,
            "field_names": field_names,
            "automatic_fields": False,
        }
        if page_token:
            payload["page_token"] = page_token

        data = _post(
            f"/bitable/v1/apps/{app_token}/tables/{table_id}/records/search",
            payload,
        )
        items = data.get("data", {}).get("items", [])
        for item in items:
            all_records.append({
                "record_id": item["record_id"],
                "fields": item.get("fields", {}),
            })

        if not data.get("data", {}).get("has_more", False):
            break
        page_token = data["data"].get("page_token")
        time.sleep(0.2)

    return all_records


def merge_records(batches: list[list[dict]]) -> list[dict]:
    """按 record_id 合并多批字段"""
    merged = {}
    for batch in batches:
        for rec in batch:
            rid = rec["record_id"]
            if rid in merged:
                merged[rid].update(rec["fields"])
            else:
                merged[rid] = rec["fields"]
    # 转回列表
    result = [{"record_id": rid} for rid in merged]
    for r in result:
        r.update(merged[r["record_id"]])
    return result


def flatten_field(value):
    """将字段值转为可 JSON 序列化的简单类型"""
    if isinstance(value, (list, dict)):
        return json.dumps(value, ensure_ascii=False)
    if not isinstance(value, (str, int, float, bool, type(None))):
        return str(value)
    return value


def dump_bitable(wiki_node_token: str, table_id: str) -> str:
    """主流程：读取多维表格全部数据 → 返回 JSON 文件路径"""
    print(f"Wiki 节点: {wiki_node_token}")
    print(f"数据表:   {table_id}")

    # 1. 获取 app_token
    print("\n[1/5] 解析多维表格...")
    app_token = resolve_bitable_app_token(wiki_node_token)
    print(f"  app_token: {app_token}")

    # 2. 获取表格信息
    print("\n[2/5] 获取表格元信息...")
    info = _get(f"/bitable/v1/apps/{app_token}")
    base_name = info.get("data", {}).get("app", {}).get("name", "设计跟进表")
    print(f"  名称: {base_name}")

    # 3. 获取字段列表
    print("\n[3/5] 获取字段列表...")
    all_fields = fetch_all_fields(app_token, table_id)
    print(f"  共 {len(all_fields)} 个字段:")
    for f in all_fields:
        print(f"    - {f}")

    # 4. 分批读取
    print("\n[4/5] 分批读取数据...")
    batches = []
    for i in range(0, len(all_fields), BATCH_SIZE):
        batch_fields = all_fields[i:i + BATCH_SIZE]
        print(f"  批次 {i // BATCH_SIZE + 1}: {batch_fields}")
        records = search_records(app_token, table_id, batch_fields)
        batches.append(records)
        print(f"    → {len(records)} 条")
        time.sleep(0.5)

    # 合并
    records = merge_records(batches)
    print(f"\n  合并后: {len(records)} 条记录")

    # 5. 导出 JSON
    print("\n[5/5] 导出 JSON...")
    flat = []
    for r in records:
        row = {"record_id": r.pop("record_id", "")}
        for k, v in r.items():
            row[k] = flatten_field(v)
        flat.append(row)

    # 日期格式文件名
    date_str = datetime.now().strftime("%Y%m%d")
    output = os.path.join(
        os.path.dirname(os.path.abspath(__file__)),
        f"{base_name}_{date_str}.json",
    )

    with open(output, "w", encoding="utf-8") as f:
        json.dump({
            "meta": {
                "name": base_name,
                "app_token": app_token,
                "record_count": len(records),
                "field_count": len(all_fields),
                "export_time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            },
            "fields": all_fields,
            "records": flat,
        }, f, ensure_ascii=False, indent=2)

    print(f"\n[OK] 已保存 {len(records)} 条记录到: {output}")
    print(f"     字段数: {len(all_fields)}")
    return output


def main():
    # 支持命令行参数覆盖
    wiki_token = sys.argv[1] if len(sys.argv) > 1 else WIKI_NODE_TOKEN
    table_id = sys.argv[2] if len(sys.argv) > 2 else TABLE_ID

    if not all([FEISHU_APP_ID, FEISHU_APP_SECRET]):
        print("[ERROR] 请在 .env 中配置 FEISHU_APP_ID 和 FEISHU_APP_SECRET")
        sys.exit(1)

    try:
        dump_bitable(wiki_token, table_id)
    except Exception as e:
        print(f"\n[ERROR] {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()
