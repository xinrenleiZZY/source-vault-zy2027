"""产品部 - 飞书 API 服务"""
import json
import os
import sys
from datetime import date

# 项目根目录（docker_wiki_feishu_bot/）
_proj = os.environ.get("JXSPACE_PROJECT_DIR", "")
if not _proj:
    _proj = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))))
if _proj and _proj not in sys.path:
    sys.path.insert(0, _proj)

import jxspace_storage
from feishu_api_bot import send_card
from feishu_client import FeishuClient


def _get_data_dir() -> str:
    """获取数据存储目录（jxspace-api/data/）"""
    # Docker 容器内通过 volume 挂载
    project_dir = os.environ.get("JXSPACE_PROJECT_DIR", "")
    if project_dir and os.path.exists(os.path.join(project_dir, "jxspace-api", "data")):
        return os.path.join(project_dir, "jxspace-api", "data")
    # 本地开发
    d = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "data")
    os.makedirs(d, exist_ok=True)
    return d


def _storage_path(filename: str):
    """Return a product snapshot path in PostgreSQL/file-fallback storage."""
    return jxspace_storage.path(
        "product",
        filename,
        local_root=_get_data_dir(),
    )


def save_bitable_local(records: list[dict], suffix: str = ""):
    """将多维表格数据保存到本地 JSON（覆盖）"""
    try:
        today = date.today().strftime("%Y%m%d")
        filename = f"设计跟进表{suffix}_{today}.json"
        path = _storage_path(filename)
        with path.open("w", encoding="utf-8") as f:
            json.dump({"date": today, "total": len(records), "records": records}, f,
                      ensure_ascii=False, indent=2)
        print(f"  [OK] 已保存多维表格数据 → {path} ({len(records)} 条)")
    except Exception as e:
        print(f"  [WARN] 保存本地数据失败: {e}")


def save_analysis_local(records: list[dict], mode: str):
    """将分析结果（满足条件的任务）保存到本地 JSON（覆盖）"""
    try:
        today = date.today().strftime("%Y%m%d")
        filename = f"分析结果_模式{mode}_{today}.json"
        path = _storage_path(filename)
        with path.open("w", encoding="utf-8") as f:
            json.dump({"date": today, "mode": mode, "total": len(records), "records": records}, f,
                      ensure_ascii=False, indent=2)
        print(f"  [OK] 已保存分析结果 → {path} ({len(records)} 条)")
    except Exception as e:
        print(f"  [WARN] 保存分析结果失败: {e}")


class FeishuReminderService:
    def __init__(self, app_id: str = None, app_secret: str = None):
        self.client = FeishuClient(app_id, app_secret)

    def fetch_bitable(self, wiki_token: str = None, table_id: str = None, view_id: str = None) -> list[dict]:
        wt = wiki_token or os.getenv("WIKI_NODE_TOKEN", "OTc3w2RkziwncEkdzAccycpqnZg")
        tid = table_id or os.getenv("TABLE_ID", "tbldcWFnKfqte6xd")
        vid = view_id or os.getenv("VIEW_ID", "vew1hFbscr")
        app_token = self.client.resolve_wiki_bitable(wt)
        records = self.client.list_records(app_token, tid, vid)
        flattened = [self.client.flatten_bitable_record(r) for r in records]
        # 自动保存到本地
        save_bitable_local(flattened)
        return flattened

    def update_last_remind_time(self, record_id: str, timestamp: int = None) -> dict:
        import time
        wt = os.getenv("WIKI_NODE_TOKEN", "OTc3w2RkziwncEkdzAccycpqnZg")
        tid = os.getenv("TABLE_ID", "tbldcWFnKfqte6xd")
        app_token = self.client.resolve_wiki_bitable(wt)
        ts = timestamp or int(time.time() * 1000)
        return self.client.update_record(app_token, tid, record_id, {"最后提醒时间": ts})

    def send_card(self, open_id: str, header_title: str, elements: list,
                  footer_text: str = None, bot_app_id: str = None, bot_app_secret: str = None) -> tuple:
        return send_card(chat_id=open_id, header_title=header_title, elements=elements,
                         footer_text=footer_text, header_color="indigo",
                         app_id=bot_app_id, app_secret=bot_app_secret)
