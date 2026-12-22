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

from feishu_api_bot import send_card
from feishu_client import FeishuAPIError, FeishuClient

from ..config import PRODUCT_STORAGE_DIR
from .product_settings import get_wiki_node_token


def _get_data_dir() -> str:
    """获取产品部自己的数据目录。"""
    configured = os.environ.get("PRODUCT_DATA_DIR", "")
    if configured:
        os.makedirs(configured, exist_ok=True)
        return configured
    d = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "data")
    os.makedirs(d, exist_ok=True)
    return d


def save_bitable_local(records: list[dict], suffix: str = ""):
    """将多维表格数据保存到本地 JSON（覆盖）"""
    try:
        today = date.today().strftime("%Y%m%d")
        filename = f"设计跟进表{suffix}_{today}.json"
        path = PRODUCT_STORAGE_DIR / filename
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
        path = PRODUCT_STORAGE_DIR / filename
        with path.open("w", encoding="utf-8") as f:
            json.dump({"date": today, "mode": mode, "total": len(records), "records": records}, f,
                      ensure_ascii=False, indent=2)
        print(f"  [OK] 已保存分析结果 → {path} ({len(records)} 条)")
    except Exception as e:
        print(f"  [WARN] 保存分析结果失败: {e}")


class FeishuReminderService:
    def __init__(self, app_id: str = None, app_secret: str = None):
        self.client = FeishuClient(app_id, app_secret)

    def _resolve_table_and_view(
        self,
        app_token: str,
        table_id: str,
        view_id: str,
    ) -> tuple[str, str]:
        """兼容不同的 Bitable 副本；旧表 ID 失效时自动发现总表。"""
        resolved_table_id = table_id
        try:
            self.client.list_fields(app_token, table_id)
        except FeishuAPIError:
            tables = self.client.list_tables(app_token)
            candidates = sorted(
                tables,
                key=lambda item: (
                    0 if str(item.get("name", "")).strip() == "总表" else 1,
                    str(item.get("name", "")),
                ),
            )
            resolved_table_id = ""
            required_fields = {"产品名", "跟进负责人", "要求结束时间", "进度"}
            for table in candidates:
                candidate_id = str(table.get("table_id", "")).strip()
                if not candidate_id:
                    continue
                try:
                    fields = self.client.list_fields(app_token, candidate_id)
                except FeishuAPIError:
                    continue
                field_names = {
                    str(field.get("field_name", "")).strip()
                    for field in fields
                }
                if required_fields.issubset(field_names):
                    resolved_table_id = candidate_id
                    break
            if not resolved_table_id:
                raise RuntimeError(
                    f"未找到包含设计跟进字段的多维表格: {app_token}"
                )

        views = self.client.list_views(app_token, resolved_table_id)
        view_ids = {
            str(view.get("view_id", "")).strip()
            for view in views
        }
        resolved_view_id = view_id if view_id in view_ids else ""
        if not resolved_view_id and views:
            grid_view = next(
                (
                    view
                    for view in views
                    if str(view.get("view_type", "")).lower() == "grid"
                ),
                views[0],
            )
            resolved_view_id = str(grid_view.get("view_id", "")).strip()
        return resolved_table_id, resolved_view_id

    def fetch_bitable(self, wiki_token: str = None, table_id: str = None, view_id: str = None) -> list[dict]:
        wt = wiki_token or get_wiki_node_token()
        tid = table_id or os.getenv("TABLE_ID", "tbltJwWrAxTHmIua")
        vid = view_id or os.getenv("VIEW_ID", "vew1hFbscr")
        app_token = self.client.resolve_wiki_bitable(wt)
        tid, vid = self._resolve_table_and_view(app_token, tid, vid)
        records = self.client.list_records(app_token, tid, vid or None)
        flattened = [self.client.flatten_bitable_record(r) for r in records]
        # 自动保存到本地
        save_bitable_local(flattened)
        return flattened

    def update_last_remind_time(self, record_id: str, timestamp: int = None) -> dict:
        import time
        wt = get_wiki_node_token()
        tid = os.getenv("TABLE_ID", "tbltJwWrAxTHmIua")
        app_token = self.client.resolve_wiki_bitable(wt)
        tid, _ = self._resolve_table_and_view(
            app_token,
            tid,
            os.getenv("VIEW_ID", "vew1hFbscr"),
        )
        ts = timestamp or int(time.time() * 1000)
        return self.client.update_record(app_token, tid, record_id, {"最后提醒时间": ts})

    def send_card(self, open_id: str, header_title: str, elements: list,
                  footer_text: str = None, bot_app_id: str = None, bot_app_secret: str = None) -> tuple:
        return send_card(chat_id=open_id, header_title=header_title, elements=elements,
                         footer_text=footer_text, header_color="indigo",
                         app_id=bot_app_id, app_secret=bot_app_secret)
