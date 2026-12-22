#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
AI提醒-产品采购进度
====================

定时扫描飞书多维表「产品采购进度表」，提醒采购负责人补齐未填字段；
预计样品完成时间 / 预计下单时间 到期当天 09:30 汇总成一条群消息 @ 负责人跟进。

依赖：
    pip install requests

用法：
    python cgjd_main.py                    # 常驻调度模式（默认）
    python cgjd_main.py --time 09:00       # 立即执行一次指定时间点的填表提醒
    python cgjd_main.py --time 09:00 --preview  # 仅打印卡片 JSON（不发送）
    python cgjd_main.py --due              # 立即执行一次到期提醒
    python cgjd_main.py --time 09:30 --preview  # 到期提醒试算（只打印不发送）
    python cgjd_main.py --nightly          # 立即执行一次 23:00 夜间任务（同步汇总表 → 历史清理）
    python cgjd_main.py --nightly --preview  # 夜间任务试算（不写表）
    python cgjd_main.py --sync-archive     # 立即执行一次汇总表增量同步
    python cgjd_main.py --sync-archive --preview  # 仅打印待新增/待更新清单
    python cgjd_main.py --dump-records     # 额外把读取到的每条记录明细打进日志
    python cgjd_main.py --config path/to/config.json

调度规则（见 config.json）：
    周一/三/五 09:00、17:00 ：群发卡片到产品采购进度群，@ 相关负责人
    每天 09:30              ：到期提醒（样品/下单到期当天汇总成一条群消息）
    每天 23:00              ：汇总表增量同步 → 已下单历史清理（每月第一个周一才跑）
"""
import argparse
import datetime
import json
import logging
import pathlib
import random
import time
from urllib.parse import parse_qs, urlparse

import requests
from ordered_cleanup import run_cleanup
from sync_archive import run_sync

log = logging.getLogger("proc-reminder")

BASE_DIR = pathlib.Path(__file__).resolve().parent
DEFAULT_CONFIG = BASE_DIR / "config.json"
API_BASE = "https://open.feishu.cn/open-apis"
# 可重试的 HTTP 状态码：限流 + 服务端临时错误（对齐 feishu client.py）
_RETRYABLE_STATUS = {429, 500, 502, 503, 504}
# 可重试的飞书业务码：限流 / 写冲突 / 数据未就绪（瞬时错误，退避后重试）
_RETRYABLE_CODES = {1254290, 1254291, 1254607}
_REQUEST_TIMEOUT = 30   # 单次请求超时（秒）；飞书表被大量编辑时响应会慢


class _RetryableError(requests.exceptions.RequestException):
    """标记可重试的请求异常（429/5xx 与瞬时的飞书业务码）。"""


# --------------------------------------------------------------------------- #
# 配置
# --------------------------------------------------------------------------- #
def load_config(path):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def save_config(cfg, path):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)


def parse_bitable_url(url):
    """解析飞书多维表格分享链接，提取 app_token / table_id / view_id。
    链接形如：https://xxx.feishu.cn/base/{app_token}?table={table_id}&view={view_id}
    """
    text = str(url or "").strip()
    if not text:
        raise ValueError("飞书多维表格链接为空")
    parsed = urlparse(text)
    path_parts = [part for part in parsed.path.split("/") if part]
    if len(path_parts) < 2 or path_parts[0] != "base":
        raise ValueError(f"飞书多维表格链接格式不正确：{url}")
    query = parse_qs(parsed.query)
    app_token = path_parts[1]
    table_id = (query.get("table") or [""])[0]
    view_id = (query.get("view") or [""])[0]
    if not app_token or not table_id:
        raise ValueError(f"飞书多维表格链接缺少 app_token 或 table_id：{url}")
    return {"app_token": app_token, "table_id": table_id,
            "view_id": view_id, "url": text}


def bitable_meta(cfg):
    """从 feishu.bitable_url 解析多维表定位信息（结果缓存在 cfg）。"""
    meta = cfg.setdefault("_bitable_meta", {})
    if not meta:
        meta.update(parse_bitable_url(cfg["feishu"]["bitable_url"]))
    return meta


# --------------------------------------------------------------------------- #
# 飞书客户端
# --------------------------------------------------------------------------- #
class FeishuClient:
    """封装飞书开放平台：token、多维表读取、发消息、按姓名查成员。"""

    def __init__(self, app_id, app_secret, retry_times=3, retry_interval=2):
        self.app_id = app_id
        self.app_secret = app_secret
        self.retry_times = retry_times
        self.retry_interval = retry_interval
        self._token = None
        self.session = requests.Session()

    # -- 鉴权 ------------------------------------------------------------ #
    def _tenant_access_token(self):
        if self._token:
            return self._token
        r = self.session.post(
            f"{API_BASE}/auth/v3/tenant_access_token/internal",
            json={"app_id": self.app_id, "app_secret": self.app_secret},
            timeout=15,
        )
        r.raise_for_status()
        data = r.json()
        if data.get("code") != 0:
            raise RuntimeError(f"获取 tenant_access_token 失败: {data}")
        self._token = data["tenant_access_token"]
        return self._token

    def _headers(self):
        return {"Authorization": f"Bearer {self._tenant_access_token()}"}

    def _request(self, method, path, params=None, body=None):
        """带指数退避重试的请求：429/5xx、瞬时业务码与网络异常重试，其余直接抛。"""
        url = f"{API_BASE}{path}"
        headers = self._headers()
        last_exc = None
        for attempt in range(self.retry_times + 1):
            try:
                resp = self.session.request(method, url, headers=headers,
                                            params=params, json=body,
                                            timeout=_REQUEST_TIMEOUT)
                if resp.status_code in _RETRYABLE_STATUS:
                    raise _RetryableError(f"HTTP {resp.status_code} {resp.text[:200]}")
                resp.raise_for_status()
                data = resp.json()
                code = data.get("code")
                if code != 0:
                    if code in _RETRYABLE_CODES:
                        raise _RetryableError(
                            f"飞书业务码 {code}: {data.get('msg')}")
                    raise RuntimeError(f"飞书 API {path} 失败: {data}")
                return data
            except _RetryableError as exc:
                last_exc = exc
            except requests.exceptions.HTTPError as exc:
                # 非可重试的 4xx：直接抛，并附带飞书返回的 code/msg 便于排查
                status = exc.response.status_code if exc.response is not None else "?"
                body = exc.response.text if exc.response is not None else ""
                raise RuntimeError(f"飞书 API {path} HTTP {status}: {body}") from exc
            except requests.exceptions.RequestException as exc:
                last_exc = exc  # 网络异常/超时：重试
            except RuntimeError as exc:
                raise exc  # 业务错误：直接抛
            if attempt >= self.retry_times:
                break
            wait = self.retry_interval * (2 ** attempt)
            time.sleep(wait * random.uniform(0.8, 1.2))
            log.warning("飞书请求失败（第%d/%d次），约%.1fs后重试: %s",
                        attempt + 1, self.retry_times + 1, wait, last_exc)
        raise last_exc

    def _get(self, path, params=None):
        return self._request("GET", path, params=params)

    def _post(self, path, params=None, body=None):
        return self._request("POST", path, params=params, body=body)

    def _put(self, path, params=None, body=None):
        return self._request("PUT", path, params=params, body=body)

    # -- 多维表 ---------------------------------------------------------- #
    def list_bitable_records(self, app_token, table_id, view_id=None, page_size=100):
        """读取多维表全部记录（自动翻页）。"""
        records = []
        page_token = ""
        while True:
            params = {"page_size": page_size}
            if view_id:
                params["view_id"] = view_id
            if page_token:
                params["page_token"] = page_token
            data = self._get(
                f"/bitable/v1/apps/{app_token}/tables/{table_id}/records", params)
            items = data["data"].get("items") or data["data"].get("records") or []
            records.extend(items)
            if not data["data"].get("has_more"):
                break
            page_token = data["data"].get("page_token") or ""
        return records

    def update_bitable_record(self, app_token, table_id, record_id, fields):
        """更新多维表某条记录指定字段（用于写回给需求时间等）。"""
        self._put(
            f"/bitable/v1/apps/{app_token}/tables/{table_id}/records/{record_id}",
            body={"fields": fields})

    def delete_bitable_records(self, app_token, table_id, record_ids):
        """批量删除多维表记录（飞书单次上限 500 条）。"""
        self._post(
            f"/bitable/v1/apps/{app_token}/tables/{table_id}/records/batch_delete",
            body={"records": list(record_ids)})

    def batch_create_bitable_records(self, app_token, table_id, records):
        """批量新增多维表记录（records 为字段 dict 列表；飞书单次上限 500 条）。"""
        self._post(
            f"/bitable/v1/apps/{app_token}/tables/{table_id}/records/batch_create",
            body={"records": [{"fields": fields} for fields in records]})

    def batch_update_bitable_records(self, app_token, table_id, records):
        """批量更新多维表记录（records 为 {"record_id": ..., "fields": {...}} 列表）。"""
        self._post(
            f"/bitable/v1/apps/{app_token}/tables/{table_id}/records/batch_update",
            body={"records": list(records)})

    # -- 消息 ------------------------------------------------------------ #
    def send_text(self, receive_id, receive_id_type, text):
        body = {
            "receive_id": receive_id,
            "msg_type": "text",
            "content": json.dumps({"text": text}, ensure_ascii=False),
        }
        self._post("/im/v1/messages",
                   params={"receive_id_type": receive_id_type}, body=body)
        log.info("[text -> %s] %s", receive_id_type, text[:50])

    def send_card(self, receive_id, receive_id_type, card):
        body = {
            "receive_id": receive_id,
            "msg_type": "interactive",
            "content": json.dumps(card, ensure_ascii=False),
        }
        self._post("/im/v1/messages",
                   params={"receive_id_type": receive_id_type}, body=body)
        log.info("[card -> %s] %s", receive_id_type,
                 card.get("header", {}).get("title", {}).get("content", ""))

    # -- 通讯录（兜底：按姓名解析成员 ID） -------------------------------- #
    def find_user_id_by_name(self, name):
        try:
            data = self._get("/contact/v3/users/find_by_department",
                             params={"query": name, "user_id_type": "open_id",
                                     "page_size": 50})
            users = data.get("data", {}).get("user_list", [])
            return [u.get("user_id") or u.get("open_id")
                    for u in users if u.get("user_id") or u.get("open_id")]
        except Exception as exc:  # noqa: BLE001
            log.warning("按姓名查询成员失败 name=%s: %s", name, exc)
            return []


# --------------------------------------------------------------------------- #
# 字段工具
# --------------------------------------------------------------------------- #
def is_empty(value):
    """判断多维表字段值是否为空。"""
    if value is None:
        return True
    if isinstance(value, str):
        return value.strip() == ""
    if isinstance(value, (list, dict)):
        return len(value) == 0
    return False


def field_text(value):
    """把字段值转成可展示的文本（去除首尾空白/换行）。"""
    if value is None:
        return ""
    if isinstance(value, list):
        return "、".join(field_text(v) for v in value)
    if isinstance(value, dict):
        return str(value.get("text") or value.get("name") or value).strip()
    return str(value).strip()


def truncate(text, length=20):
    """超长文本截断，用于卡片产品名列显示（先去除首尾空白/换行）。"""
    text = str(text or "").strip()
    return text if len(text) <= length else text[:length] + "…"


def fmt_date(value):
    """多维表日期字段为毫秒时间戳，转成 YYYY-MM-DD。"""
    if isinstance(value, (int, float)):
        ts = value / 1000 if value > 10 ** 11 else value
        return datetime.datetime.fromtimestamp(ts).strftime("%Y-%m-%d")
    if isinstance(value, str):
        return value[:10]
    return ""


def extract_owner(fields, owner_field):
    """提取采购负责人 -> (姓名列表, 成员ID列表)。
    人员字段值为 [{"id": "ou_xxx", "name": "..."}, ...]；纯文本为字符串。"""
    value = fields.get(owner_field)
    names, ids = [], []
    if isinstance(value, list):
        for item in value:
            if isinstance(item, dict):
                names.append(item.get("name") or item.get("en_name") or "")
                ids.append(item.get("id") or item.get("open_id") or "")
            elif item:
                names.append(str(item))
    elif isinstance(value, str) and value.strip():
        names.append(value)
    return [n for n in names if n], [i for i in ids if i]


def resolve_owner_ids(cfg, client, name, config_path):
    """兜底：按姓名解析成员 ID，并写回 owner_mapping 作为缓存。"""
    mapping = cfg.setdefault("owner_mapping", {})
    if name in mapping and mapping.get(name):
        return [mapping[name]]
    ids = client.find_user_id_by_name(name)
    if ids:
        mapping[name] = ids[0]
        try:
            save_config(cfg, config_path)
        except OSError as exc:
            log.warning("写回 config 失败: %s", exc)
        return ids
    return []


def is_no_sample(cfg, fields):
    """「打样进度/寄样状态」命中「不用打样」等选项 → 无需打样（可配置）。"""
    status_field = cfg["fields"].get("sample_status_field")
    options = [str(o).strip() for o in cfg["fields"].get("no_sample_options", [])
               if o and str(o).strip()]
    if not status_field or not options:
        return False
    value = fields.get(status_field)
    values = value if isinstance(value, list) else ([value] if value is not None else [])
    return any(field_text(v).strip() in options for v in values)


def row_ordered(cfg, fields):
    """「已下单」已有数据 → 整行视为已完成，不再提醒。"""
    ordered_field = cfg["fields"].get("ordered_field")
    return bool(ordered_field) and not is_empty(fields.get(ordered_field))


# --------------------------------------------------------------------------- #
# 消息卡片
# --------------------------------------------------------------------------- #
def _row_element(left, right, header=False):
    """卡片中的一行两列表格（column_set 实现，兼容性好）。"""
    def col(elem):
        return {"tag": "column", "width": "weighted", "weight": 1,
                "vertical_align": "center", "elements": [elem]}

    row = {
        "tag": "column_set",
        "flex_mode": "stretch",
        "horizontal_spacing": "12px",
        "columns": [
            col({"tag": "markdown", "content": f"**{left}**" if header else left}),
            col({"tag": "markdown", "content": f"**{right}**" if header else right}),
        ],
    }
    if header:
        row["background_style"] = "grey"
    return row


def build_card(cfg, time_str, rows):
    """rows: [(左列内容, 右列内容), ...]，两列即「采购负责人 | 产品名」。"""
    msgs = cfg["messages"]
    title = msgs["group_incomplete_title"].format(time=time_str.lstrip("0"))
    headers = msgs["card_table_headers"]

    elements = [_row_element(headers[0], headers[1], header=True)]
    for left, right in rows:
        elements.append(_row_element(left or "—", right or "—"))

    elements.append({"tag": "markdown", "content": msgs["card_note"]})
    elements.append({
        "tag": "action",
        "actions": [{
            "tag": "button",
            "text": {"tag": "plain_text", "content": msgs["card_detail_button"]},
            "type": "primary",
            "url": cfg["feishu"]["bitable_url"],
        }],
    })

    return {
        "config": {"wide_screen_mode": True},
        "header": {"title": {"tag": "plain_text", "content": title},
                   "template": "blue"},
        "elements": elements,
    }


def _owner_at(cfg, client, names, ids, config_path):
    """把负责人渲染成卡片可 @ 的内容；无 ID 时退回纯文本。"""
    cells = []
    for i, name in enumerate(names):
        oid = ids[i] if i < len(ids) else None
        if not oid:
            resolved = resolve_owner_ids(cfg, client, name, config_path)
            oid = resolved[0] if resolved else None
        cells.append(f"<at id={oid}>{name}</at>" if oid else name)
    return "、".join(cells)


def _owner_at_text(cfg, client, names, ids, config_path):
    """把负责人渲染成纯文本消息的 @ 语法：<at user_id="ou_xxx">名字</at>。"""
    cells = []
    for i, name in enumerate(names):
        oid = ids[i] if i < len(ids) else None
        if not oid:
            resolved = resolve_owner_ids(cfg, client, name, config_path)
            oid = resolved[0] if resolved else None
        cells.append(f'<at user_id="{oid}">{name}</at>' if oid else name)
    return "、".join(cells) if cells else "—"


def _summarize_card(payload):
    """把卡片 JSON 压成可读的多行文本，便于日志查看。"""
    lines = []
    title = payload.get("header", {}).get("title", {}).get("content", "")
    lines.append(f"标题: {title}")
    for elem in payload.get("elements", []):
        tag = elem.get("tag")
        if tag == "column_set":
            cols = []
            for col in elem.get("columns", []):
                text = "".join(el.get("content", "") for el in col.get("elements", []))
                cols.append(text)
            lines.append(" | ".join(cols))
        elif tag == "markdown":
            lines.append(elem.get("content", ""))
        elif tag == "action":
            for act in elem.get("actions", []):
                btn = act.get("text", {}).get("content", "")
                lines.append(f"[{btn}] {act.get('url', '')}")
    return "\n".join(lines)


def _emit(cfg, client, kind, receive_id, receive_id_type, payload):
    """发送（enabled=False 时不真正发送，仅记日志）。"""
    if kind == "card":
        log.info("[发送内容] 卡片 -> %s(%s)\n%s",
                 receive_id_type, receive_id, _summarize_card(payload))
    else:
        log.info("[发送内容] 文本 -> %s(%s)\n%s",
                 receive_id_type, receive_id, payload)
    if not cfg["feishu"].get("enabled", True):
        log.info("[已关闭发送 enabled=False] %s -> %s(%s)",
                 kind, receive_id_type, receive_id)
        return
    if kind == "card":
        client.send_card(receive_id, receive_id_type, payload)
    else:
        client.send_text(receive_id, receive_id_type, payload)


# --------------------------------------------------------------------------- #
# 提醒任务
# --------------------------------------------------------------------------- #
def _log_records(records):
    """把读取到的表格内容逐条打印到日志（需 config.log_records=true 或 --dump-records）。"""
    log.info("记录明细（%d 条）：", len(records))
    for rec in records:
        row = {k: field_text(v) for k, v in rec.get("fields", {}).items()}
        log.info("  [记录] %s %s", rec.get("record_id", ""),
                 json.dumps(row, ensure_ascii=False))


def _load_records(cfg, client):
    meta = bitable_meta(cfg)
    records = client.list_bitable_records(meta["app_token"], meta["table_id"],
                                          view_id=meta.get("view_id"))
    log.info("读取到 %d 条记录", len(records))
    if cfg.get("log_records"):
        _log_records(records)
    return records


def _incomplete_records(cfg, records, time_str):
    """按时间点的判空字段，返回未完成记录列表。

    豁免规则：
    1. 「打样进度/寄样状态」为「不用打样」→「预计样品完成时间」视为非空，不必填；
    2. 「已下单」已有数据 → 整行视为已完成，直接排除（不再提醒）。
    """
    check_fields = cfg["fields"]["check_fields_by_time"].get(time_str, [])
    if not check_fields:
        raise ValueError(
            f"未配置时间点 {time_str} 的判空字段"
            f"（可用填表时间点：{list(cfg['fields']['check_fields_by_time'].keys())}；"
            f"到期提醒请用 --due）")
    owner_field = cfg["fields"]["owner_field"]
    seq_field = cfg["fields"]["seq_field"]
    product_field = cfg["fields"].get("product_field", "产品名")
    sample_field = cfg.get("due_fields", {}).get("sample_due_field")
    out = []
    for rec in records:
        fields = rec.get("fields", {})
        if row_ordered(cfg, fields):
            continue
        skip_sample = is_no_sample(cfg, fields)
        if any(is_empty(fields.get(f))
               and not (skip_sample and f == sample_field)
               for f in check_fields):
            owners, ids = extract_owner(fields, owner_field)
            out.append({"record_id": rec.get("record_id"),
                        "owners": owners, "ids": ids,
                        "seq": field_text(fields.get(seq_field)),
                        "product": field_text(fields.get(product_field))})
    return out


def _stamp_requirement_time(cfg, client, incomplete, field_name):
    """把未完成记录的「给需求时间」写成今天（提醒时间戳，毫秒格式）。"""
    if not cfg["feishu"].get("write_back", True):
        log.info("write_back 已关闭，跳过写回 %s", field_name)
        return
    meta = bitable_meta(cfg)
    now_ms = int(time.time() * 1000)
    for rec in incomplete:
        if not rec.get("record_id"):
            continue
        try:
            client.update_bitable_record(meta["app_token"], meta["table_id"],
                                         rec["record_id"], {field_name: now_ms})
            log.info("  写回 %s=%s -> 序号 %s", field_name, now_ms, rec["seq"])
        except Exception as exc:  # noqa: BLE001
            log.warning("写回 %s 失败 序号 %s: %s", field_name, rec["seq"], exc)


def run_fill_reminder(cfg, client, time_str, config_path):
    """09:00 / 17:00 填表提醒：未完成发卡片，全部已填发纯文本，均群发。"""
    msgs = cfg["messages"]
    chat_id = cfg["feishu"]["group_chat_id"]
    records = _load_records(cfg, client)
    incomplete = _incomplete_records(cfg, records, time_str)
    log.info("%s 填表提醒：未完成 %d 条（共 %d 条）", time_str, len(incomplete), len(records))
    for i, rec in enumerate(incomplete, 1):
        log.info("  未完成[%d] 采购序号=%s 产品名=%s 负责人=%s",
                 i, rec["seq"], rec.get("product") or "—",
                 "、".join(rec["owners"]) or "—")
    # 写回：给本次未完成记录的「给需求时间」打上今天的时间戳
    _stamp_requirement_time(cfg, client, incomplete,
                            cfg["fields"].get("stamp_field", "给需求时间"))

    if not incomplete:
        # 全部已填：纯文本（09:00 换成「提醒所有人填表」）
        text = (msgs["group_remind_fill_text"] if time_str == "09:00"
                else msgs["group_all_filled_text"])
        _emit(cfg, client, "text", chat_id, "chat_id", text)
        return

    # 群发卡片，@ 相关负责人（产品名列超 20 字截断）
    rows = [(_owner_at(cfg, client, rec["owners"], rec["ids"], config_path),
             truncate(rec.get("product"), 20)) for rec in incomplete]
    card = build_card(cfg, time_str, rows)
    _emit(cfg, client, "card", chat_id, "chat_id", card)


def run_due_reminders(cfg, client, config_path, preview=False):
    """每天 09:30：样品完成时间 / 下单时间到期提醒，当天所有到期记录汇总成 1 条群消息。"""
    due = cfg.get("due_fields", {})
    sample_field = due.get("sample_due_field", "预计样品完成时间")
    order_field = due.get("order_due_field", "预计下单时间")
    owner_field = cfg["fields"]["owner_field"]
    product_field = cfg["fields"].get("product_field", "产品名")
    msgs = cfg["messages"]
    today = datetime.date.today().isoformat()
    link = cfg["feishu"].get("bitable_url", "")

    records = _load_records(cfg, client)
    log.info("到期提醒扫描 %d 条记录（日期=%s）", len(records), today)
    lines = []
    for rec in records:
        fields = rec.get("fields", {})
        # 「已下单」已有数据 → 整行已完成，样品/下单到期均不再提醒
        if row_ordered(cfg, fields):
            continue
        owners, ids = extract_owner(fields, owner_field)
        product = field_text(fields.get(product_field))
        mention = _owner_at_text(cfg, client, owners, ids, config_path)

        sample_due = fmt_date(fields.get(sample_field))
        if sample_due == today:
            log.info("  到期[样品] 产品名=%s 日期=%s", product or "—", sample_due)
            lines.append(mention + " " + msgs["sample_due_text"].format(
                link=link, product=product, date=sample_due))

        order_due = fmt_date(fields.get(order_field))
        if order_due == today:
            log.info("  到期[下单] 产品名=%s 日期=%s", product or "—", order_due)
            lines.append(mention + " " + msgs["order_due_text"].format(
                link=link, product=product, date=order_due))

    if not lines:
        log.info("到期提醒：今天没有到期记录，不发送")
        return
    if preview:
        log.info("preview 模式：仅打印到期提醒，未发送\n%s", "\n".join(lines))
        return
    _emit(cfg, client, "text", cfg["feishu"]["group_chat_id"], "chat_id",
          "\n".join(lines))
    log.info("到期提醒已群发：共 %d 条", len(lines))


# --------------------------------------------------------------------------- #
# 调度与命令行
# --------------------------------------------------------------------------- #
def is_nth_weekday(day, weekday, nth):
    """判断 day 是否为当月第 nth 个 weekday（weekday：0=周一，6=周日）。"""
    return day.weekday() == weekday and (day.day - 1) // 7 + 1 == nth


def run_clean_ordered(cfg, client, preview=False):
    """读取表格 → 按「已下单」月份清理历史记录；preview=True 只打印清单。"""
    records = _load_records(cfg, client)
    return run_cleanup(cfg, client, records, bitable_meta(cfg), preview=preview)


def maybe_run_clean_ordered(cfg, client, time_str, preview=False):
    """单次模式（--time）搭车执行清理：当天是该月第 N 个指定星期几、且时点匹配才跑。

    用命令行传入的 time_str 与配置比对（不看墙上时钟），任务稍晚启动也不会漏跑。
    清理失败只记日志，不打断后续的填表提醒。
    """
    clean = cfg.get("clean_ordered", {})
    if not clean.get("enabled") or time_str != clean.get("time", "23:00"):
        return None
    weekday = clean.get("weekday", 0)
    nth = clean.get("nth", 1)
    if not is_nth_weekday(datetime.date.today(), weekday, nth):
        log.info("不是清理日（每月第 %d 个星期%s），跳过已下单清理",
                 nth, "一二三四五六日"[weekday])
        return None
    log.info(">>> 命中「已下单」历史清理条件（每月第 %d 个星期%s）",
             nth, "一二三四五六日"[weekday])
    try:
        return run_clean_ordered(cfg, client, preview=preview)
    except Exception as exc:  # noqa: BLE001
        log.exception("历史数据清理执行失败（不影响后续提醒）: %s", exc)
        return None


def run_archive_sync(cfg, client, preview=False):
    """把源表记录增量同步到汇总表（只新增/更新，不删除汇总表记录）。"""
    url = cfg.get("sync_archive", {}).get("bitable_url")
    if not url:
        raise ValueError("未配置 sync_archive.bitable_url")
    records = _load_records(cfg, client)
    return run_sync(cfg, client, records, parse_bitable_url(url), preview=preview)


def _maybe_sync_archive(cfg, client, preview=False):
    """夜间任务搭车同步汇总表；失败只记日志，不打断后续步骤。"""
    if not cfg.get("sync_archive", {}).get("enabled", True):
        log.info("sync_archive 已关闭，跳过汇总表同步")
        return None
    try:
        return run_archive_sync(cfg, client, preview=preview)
    except Exception as exc:  # noqa: BLE001
        log.exception("汇总表同步执行失败（不影响后续任务）: %s", exc)
        return None


def run_nightly_jobs(cfg, client, time_str, preview=False):
    """23:00 夜间任务：汇总表增量同步 → 已下单历史清理（命中才跑）。"""
    log.info(">>> 23:00 夜间任务开始（%s）", time_str)
    _maybe_sync_archive(cfg, client, preview=preview)
    maybe_run_clean_ordered(cfg, client, time_str, preview=preview)


def scheduler_loop(cfg, client, config_path):
    weekdays = cfg["schedule"]["weekdays"]
    times = cfg["schedule"]["times"]
    due_time = cfg["schedule"]["due_reminder_time"]
    nightly_time = cfg["schedule"].get("nightly_time", "23:00")
    log.info("调度器启动：%s 的 %s，到期提醒 %s，夜间任务 %s",
             weekdays, times, due_time, nightly_time)
    last = {}  # 记录某任务在某天是否已跑，避免重复

    while True:
        now = datetime.datetime.now()
        today = now.date().isoformat()
        hhmm = now.strftime("%H:%M")
        wd = now.weekday()

        # 已下单历史清理已并入 nightly_time（23:00）的 run_nightly_jobs 里执行
        for t in times:
            key = ("fill", t, today)
            if hhmm == t and wd in weekdays and key not in last:
                log.info(">>> 触发填表提醒 %s", t)
                try:
                    run_fill_reminder(cfg, client, t, config_path)
                except Exception as exc:  # noqa: BLE001
                    log.exception("填表提醒 %s 执行失败: %s", t, exc)
                last[key] = True

        key = ("due", today)
        if hhmm == due_time and key not in last:
            log.info(">>> 触发 %s 到期提醒", due_time)
            try:
                run_due_reminders(cfg, client, config_path)
            except Exception as exc:  # noqa: BLE001
                log.exception("到期提醒执行失败: %s", exc)
            last[key] = True

        key = ("nightly", today)
        if hhmm == nightly_time and key not in last:
            log.info(">>> 触发 %s 夜间任务（同步汇总表 / 历史清理）", nightly_time)
            try:
                run_nightly_jobs(cfg, client, nightly_time)
            except Exception as exc:  # noqa: BLE001
                log.exception("夜间任务执行失败: %s", exc)
            last[key] = True

        # 清理 3 天前的记录，防止内存增长
        if len(last) > 60:
            old = [k for k in last
                   if k[-1] < (datetime.date.today() - datetime.timedelta(days=3)).isoformat()]
            for k in old:
                last.pop(k, None)

        time.sleep(30)


def preview_card(cfg, client, time_str, config_path):
    records = _load_records(cfg, client)
    incomplete = _incomplete_records(cfg, records, time_str)
    if not incomplete:
        print("当前无未完成记录")
        return
    rows = [(_owner_at(cfg, client, rec["owners"], rec["ids"], config_path),
             truncate(rec.get("product"), 20)) for rec in incomplete]
    card = build_card(cfg, time_str, rows)
    print(json.dumps(card, ensure_ascii=False, indent=2))


def main():
    parser = argparse.ArgumentParser(description="AI提醒-产品采购进度")
    parser.add_argument("--config", default=str(DEFAULT_CONFIG),
                        help="配置文件路径")
    parser.add_argument("--time",
                        help="立即执行一次指定时间点的填表提醒，如 09:00 / 17:00")
    parser.add_argument("--due", action="store_true", help="立即执行一次到期提醒")
    parser.add_argument("--clean-ordered", action="store_true",
                        help="立即执行一次「已下单」历史月份清理（配合 --preview 只打印清单）")
    parser.add_argument("--sync-archive", action="store_true",
                        help="立即执行一次汇总表增量同步（配合 --preview 只打印差异）")
    parser.add_argument("--nightly", action="store_true",
                        help="立即执行一次 23:00 夜间任务：汇总表同步 → 已下单清理（配合 --preview 试算）")
    parser.add_argument("--preview", action="store_true",
                        help="仅打印卡片 JSON（配合 --time），不发送")
    parser.add_argument("--dump-records", action="store_true",
                        help="把读取到的每条记录明细打印到日志（默认只打印条数）")
    args = parser.parse_args()
    if args.time:
        # 兼容中文输入法打出的全角冒号（：），并把时/分补零对齐配置键（如 9:00 → 09:00）
        t = args.time.replace("：", ":").strip()
        parts = t.split(":")
        if len(parts) == 2:
            try:
                t = f"{int(parts[0]):02d}:{int(parts[1]):02d}"
            except ValueError:
                pass
        args.time = t

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    cfg = load_config(args.config)
    if args.dump_records:
        cfg["log_records"] = True
    client = FeishuClient(
        cfg["feishu"]["lark_app_id"],
        cfg["feishu"]["lark_app_secret"],
        retry_times=cfg.get("lark_retry_times", 3),
        retry_interval=cfg.get("lark_retry_interval", 2),
    )

    due_time = cfg["schedule"].get("due_reminder_time", "09:30")
    nightly_time = cfg["schedule"].get("nightly_time", "23:00")
    # 若 --time 指定的是到期提醒时间点（如 09:30），走到期提醒
    if args.time and args.time == due_time:
        args.due = True
        args.time = None

    if args.clean_ordered:
        run_clean_ordered(cfg, client, preview=args.preview)
        return
    if args.sync_archive:
        run_archive_sync(cfg, client, preview=args.preview)
        return
    if args.nightly:
        run_nightly_jobs(cfg, client, nightly_time, preview=args.preview)
        return
    if args.preview and args.due:
        run_due_reminders(cfg, client, args.config, preview=True)
        return
    if args.preview:
        preview_card(cfg, client, args.time or "09:00", args.config)
        return
    if args.time:
        maybe_run_clean_ordered(cfg, client, args.time)
        run_fill_reminder(cfg, client, args.time, args.config)
        return
    if args.due:
        run_due_reminders(cfg, client, args.config)
        return
    scheduler_loop(cfg, client, args.config)


if __name__ == "__main__":
    main()
