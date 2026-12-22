"""HZX 调度器与飞书关键 API 实时监控采集端。

接口：
- POST /collect               接收实时心跳和原有一次性排查结果
- GET  /api/monitor           实时监控 JSON
- GET  /monitor               实时监控页面
- GET  /scan                  原有一次性扫描结果页
- GET  /results               原有扫描结果 JSON
- GET  /health                健康检查

实时快照和启停事件保存在 DATA_DIR，采集端重启后仍可继续比较状态。
"""
import glob
import html
import json
import os
import re
import threading
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

DATA_DIR = os.environ.get("DATA_DIR", "/data")
PORT = int(os.environ.get("PORT", "6100"))
COLLECTOR_TOKEN = os.environ.get("COLLECTOR_TOKEN", "").strip()
STATE_FILE = os.path.join(DATA_DIR, "monitor-state.json")
EVENT_LOG = os.path.join(DATA_DIR, "monitor-events.jsonl")
MAX_BODY_BYTES = 2 * 1024 * 1024
MAX_EVENTS = 1000
MAX_REQUEST_EVENTS = 5000
REQUEST_DUPLICATE_WINDOW_SECONDS = 300
TOKEN_ENDPOINT = "/open-apis/auth/v3/tenant_access_token/internal"
MESSAGES_ENDPOINT = "/open-apis/im/v1/messages"
TOOLS_DIR = os.path.dirname(os.path.abspath(__file__))
DOWNLOAD_FILES = {
    "/download/install-hzx-monitor-tray.ps1": "install-hzx-monitor-tray.ps1",
    "/download/hzx-monitor-agent.ps1": "hzx-monitor-agent.ps1",
    "/download/uninstall-hzx-monitor-tray.ps1": "uninstall-hzx-monitor-tray.ps1",
    "/download/MONITOR_README.md": "MONITOR_README.md",
}

os.makedirs(DATA_DIR, exist_ok=True)

_state_lock = threading.Lock()
_secret_key = re.compile(r"(secret|password|passwd|token|webhook|credential)", re.I)


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _parse_time(value) -> datetime | None:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed.astimezone(timezone.utc)
    except (TypeError, ValueError):
        return None


def _safe_text(value, limit: int = 300) -> str:
    return str(value or "").replace("\x00", "")[:limit]


def _redact_secrets(value):
    """代理端已经避免上报密钥，这里再做一层服务端兜底。"""
    if isinstance(value, dict):
        return {
            str(key): _redact_secrets(item)
            for key, item in value.items()
            if not _secret_key.search(str(key))
        }
    if isinstance(value, list):
        return [_redact_secrets(item) for item in value[:100]]
    if isinstance(value, str):
        return value[:4000]
    return value


def _load_state() -> dict:
    try:
        with open(STATE_FILE, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        if isinstance(data, dict) and isinstance(data.get("agents"), dict):
            data["events"] = data.get("events") if isinstance(data.get("events"), list) else []
            data["requests"] = data.get("requests") if isinstance(data.get("requests"), list) else []
            return data
    except (OSError, ValueError, TypeError):
        pass
    return {"version": 2, "agents": {}, "events": [], "requests": []}


STATE = _load_state()


def _save_state_locked() -> None:
    temp = STATE_FILE + ".tmp"
    with open(temp, "w", encoding="utf-8") as fh:
        json.dump(STATE, fh, ensure_ascii=False, indent=2)
    os.replace(temp, STATE_FILE)


def _add_event_locked(event: str, agent: dict, detail: str = "") -> None:
    item = {
        "ts": _utc_now().isoformat(timespec="seconds"),
        "event": event,
        "agent_id": agent.get("_agent_id", ""),
        "tag": agent.get("tag", ""),
        "hostname": agent.get("hostname", ""),
        "primary_ip": agent.get("primary_ip", ""),
        "running": bool(agent.get("running")),
        "detail": detail,
    }
    STATE["events"].append(item)
    if len(STATE["events"]) > MAX_EVENTS:
        del STATE["events"][:-MAX_EVENTS]
    try:
        with open(EVENT_LOG, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(item, ensure_ascii=False) + "\n")
    except OSError:
        pass


def _instance_keys(agent: dict) -> set[str]:
    keys: set[str] = set()
    for item in agent.get("instances") or []:
        if not isinstance(item, dict):
            continue
        key = item.get("key")
        if not key:
            key = "{0}:{1}".format(
                item.get("kind", "instance"),
                item.get("id") or item.get("name") or item.get("pid") or "unknown",
            )
        keys.add(str(key))
    return keys


def _store_feishu_requests_locked(agent: dict) -> None:
    incoming = agent.get("feishu_requests")
    if not isinstance(incoming, list):
        return

    source_agent_id = agent.get("_agent_id") or agent.get("agent_id") or ""
    existing_ids = {
        "{0}|{1}".format(item.get("_agent_id", ""), item.get("id", ""))
        for item in STATE.get("requests", [])
        if isinstance(item, dict)
    }
    stored = STATE.setdefault("requests", [])
    for raw in incoming[:300]:
        if not isinstance(raw, dict):
            continue
        endpoint = _safe_text(raw.get("endpoint"), 512)
        if not (
            endpoint == TOKEN_ENDPOINT
            or endpoint.startswith(MESSAGES_ENDPOINT + "?receive_id_type=")
        ):
            continue
        request_id = _safe_text(raw.get("id"), 128)
        if not request_id:
            continue
        unique_key = "{0}|{1}".format(source_agent_id, request_id)
        if unique_key in existing_ids:
            continue
        existing_ids.add(unique_key)
        item = _redact_secrets(raw)
        item.update(
            {
                "id": request_id,
                "endpoint": endpoint,
                "method": _safe_text(raw.get("method") or "POST", 16),
                "called_at": _safe_text(raw.get("called_at"), 64),
                "app_id": _safe_text(raw.get("app_id"), 128),
                "receive_id_type": _safe_text(raw.get("receive_id_type"), 32),
                "task_id": _safe_text(raw.get("task_id"), 64),
                "task_name": _safe_text(raw.get("task_name"), 255),
                "trigger": _safe_text(raw.get("trigger"), 32),
                "ok": bool(raw.get("ok")),
                "status_code": raw.get("status_code"),
                "response_code": raw.get("response_code"),
                "error": _safe_text(raw.get("error"), 500),
                "source_kind": _safe_text(raw.get("source_kind"), 32),
                "source_container": _safe_text(raw.get("source_container"), 128),
                "_agent_id": source_agent_id,
                "_tag": agent.get("tag", ""),
                "_hostname": agent.get("hostname", ""),
                "_primary_ip": agent.get("primary_ip", ""),
                "_received_at": agent.get("_received_at", ""),
            }
        )
        stored.append(item)

    stored.sort(key=lambda item: str(item.get("called_at") or item.get("_received_at") or ""))
    if len(stored) > MAX_REQUEST_EVENTS:
        del stored[:-MAX_REQUEST_EVENTS]


def _heartbeat_offline_seconds(agent: dict) -> int:
    try:
        interval = int(agent.get("heartbeat_interval") or 10)
    except (TypeError, ValueError):
        interval = 10
    return max(30, min(300, interval * 3 + 10))


def process_heartbeat(data: dict, client_ip: str) -> dict:
    now = _utc_now()
    clean = _redact_secrets(data)
    host = _safe_text(clean.get("hostname") or "unknown", 128)
    primary_ip = _safe_text(clean.get("primary_ip") or client_ip, 64)
    raw_id = str(clean.get("agent_id") or "{0}|{1}".format(host, primary_ip))
    agent_id = re.sub(r"[^0-9A-Za-z._|:-]+", "-", raw_id)[:160]
    clean["agent_id"] = agent_id
    clean["hostname"] = host
    clean["primary_ip"] = primary_ip
    clean["tag"] = _safe_text(clean.get("tag") or host, 128)
    clean["running"] = bool(clean.get("running"))
    clean["_received_at"] = now.isoformat(timespec="seconds")
    clean["_client_ip"] = _safe_text(client_ip, 64)

    with _state_lock:
        previous = STATE["agents"].get(agent_id)
        previous_running = bool(previous and previous.get("running"))
        previous_seen = _parse_time(previous.get("_received_at")) if previous else None
        previous_keys = _instance_keys(previous) if previous else set()
        current_keys = _instance_keys(clean)
        offline_after = _heartbeat_offline_seconds(clean)

        if not previous:
            _add_event_locked("agent_online", clean, "监控代理首次上线")
            if clean["running"]:
                _add_event_locked("bot_started", clean, "发现调度器正在运行")
        else:
            was_offline = bool(
                previous_seen and (now - previous_seen).total_seconds() > offline_after
            )
            if was_offline:
                _add_event_locked("agent_reconnected", clean, "监控代理恢复心跳")
            if not previous_running and clean["running"]:
                _add_event_locked("bot_started", clean, "发现调度器已启动")
            elif previous_running and not clean["running"]:
                _add_event_locked("bot_stopped", clean, "调度器已停止或不可见")
            elif clean["running"] and previous_keys != current_keys:
                _add_event_locked("bot_instance_changed", clean, "运行实例发生变化")

        _store_feishu_requests_locked(clean)
        STATE["agents"][agent_id] = clean
        STATE["updated_at"] = now.isoformat(timespec="seconds")
        _save_state_locked()

    return {
        "ok": True,
        "agent_id": agent_id,
        "received_at": clean["_received_at"],
        "running": clean["running"],
    }


def _compact_agent(agent: dict, now: datetime) -> dict:
    seen = _parse_time(agent.get("_received_at"))
    offline_after = _heartbeat_offline_seconds(agent)
    online = bool(seen and (now - seen).total_seconds() <= offline_after)
    running = bool(agent.get("running"))
    if online and running:
        state = "running"
    elif online:
        state = "online_idle"
    elif running:
        state = "stale_running"
    else:
        state = "offline"

    bots = []
    for bot in agent.get("bot_accounts") or []:
        if not isinstance(bot, dict):
            continue
        bots.append(
            {
                "name": _safe_text(bot.get("name"), 255),
                "app_id": _safe_text(bot.get("app_id"), 255),
                "open_id": _safe_text(bot.get("open_id"), 255),
            }
        )

    instances = []
    for item in agent.get("instances") or []:
        if not isinstance(item, dict):
            continue
        instances.append(_redact_secrets(item))

    return {
        "agent_id": agent.get("agent_id", ""),
        "tag": agent.get("tag", ""),
        "hostname": agent.get("hostname", ""),
        "primary_ip": agent.get("primary_ip", ""),
        "ips": agent.get("ips") or [],
        "os": agent.get("os", ""),
        "timezone": agent.get("timezone", ""),
        "agent_version": agent.get("agent_version", ""),
        "online": online,
        "running": running,
        "state": state,
        "heartbeat_interval": agent.get("heartbeat_interval", 10),
        "last_seen": agent.get("_received_at", ""),
        "client_ip": agent.get("_client_ip", ""),
        "app_info": agent.get("app_info") or [],
        "bot_accounts": bots,
        "instances": instances,
        "running_since": agent.get("running_since", ""),
        "agent_started_at": agent.get("agent_started_at", ""),
    }


def build_monitor_view() -> dict:
    with _state_lock:
        raw_agents = list(STATE["agents"].values())
        events = list(STATE["events"])
        raw_requests = list(STATE.get("requests", []))
        updated_at = STATE.get("updated_at", "")

    now = _utc_now()
    agents = [_compact_agent(agent, now) for agent in raw_agents]
    agents.sort(
        key=lambda item: (
            0 if item["state"] == "running" else 1,
            0 if item["online"] else 1,
            item["tag"].lower(),
        )
    )

    active_running = [item for item in agents if item["online"] and item["running"]]
    online = [item for item in agents if item["online"]]

    # 以 App ID 为主识别同一机器人；没有数据库信息时再用应用名兜底。
    groups: dict[str, dict] = {}
    for agent in active_running:
        keys = []
        for bot in agent["bot_accounts"]:
            if bot["app_id"]:
                keys.append(
                    (
                        "app_id:" + bot["app_id"],
                        bot["name"] or bot["app_id"],
                    )
                )
        for info in agent["app_info"]:
            app_name = _safe_text(info.get("app_name"), 255)
            if app_name:
                keys.append(("app:" + app_name, app_name))
        if not keys:
            keys.append(("app:HZX-定时唤醒", "HZX-定时唤醒"))

        for key, label in keys:
            group = groups.setdefault(
                key,
                {"key": key, "label": label, "agents": []},
            )
            if agent["agent_id"] not in {item["agent_id"] for item in group["agents"]}:
                group["agents"].append(
                    {
                        "agent_id": agent["agent_id"],
                        "tag": agent["tag"],
                        "hostname": agent["hostname"],
                        "primary_ip": agent["primary_ip"],
                    }
                )

    # 同一组机器可能同时命中 App ID 和应用名。优先保留先加入的 App ID 组，
    # 再按“涉及机器集合”去重，避免页面重复告警。
    duplicate_groups = []
    seen_machine_sets: set[tuple[str, ...]] = set()
    for group in groups.values():
        if len(group["agents"]) <= 1:
            continue
        signature = tuple(sorted(item["agent_id"] for item in group["agents"]))
        if signature not in seen_machine_sets:
            seen_machine_sets.add(signature)
            duplicate_groups.append(group)

    request_rows = []
    for item in raw_requests:
        called_at = _parse_time(item.get("called_at"))
        received_at = _parse_time(item.get("_received_at"))
        timestamp = called_at or received_at
        if not timestamp or (now - timestamp).total_seconds() > 24 * 3600:
            continue
        request_rows.append(
            {
                "id": _safe_text(item.get("id"), 128),
                "called_at": (
                    called_at.isoformat(timespec="milliseconds") if called_at else ""
                ),
                "received_at": (
                    received_at.isoformat(timespec="seconds") if received_at else ""
                ),
                "agent_id": _safe_text(item.get("_agent_id"), 160),
                "tag": _safe_text(item.get("_tag"), 128),
                "hostname": _safe_text(item.get("_hostname"), 128),
                "primary_ip": _safe_text(item.get("_primary_ip"), 64),
                "endpoint": _safe_text(item.get("endpoint"), 512),
                "method": _safe_text(item.get("method") or "POST", 16),
                "app_id": _safe_text(item.get("app_id"), 128),
                "receive_id_type": _safe_text(item.get("receive_id_type"), 32),
                "task_id": _safe_text(item.get("task_id"), 64),
                "task_name": _safe_text(item.get("task_name"), 255),
                "trigger": _safe_text(item.get("trigger"), 32),
                "ok": bool(item.get("ok")),
                "status_code": item.get("status_code"),
                "response_code": item.get("response_code"),
                "error": _safe_text(item.get("error"), 500),
                "source_kind": _safe_text(item.get("source_kind"), 32),
                "source_container": _safe_text(item.get("source_container"), 128),
            }
        )
    request_rows.sort(key=lambda item: item["called_at"], reverse=True)
    visible_requests = request_rows[:200]

    online_ids = {item["agent_id"] for item in online}
    request_groups: dict[str, dict] = {}
    for item in request_rows:
        if item["agent_id"] not in online_ids:
            continue
        called_at = _parse_time(item["called_at"])
        if not called_at or (now - called_at).total_seconds() > REQUEST_DUPLICATE_WINDOW_SECONDS:
            continue
        if item["endpoint"] == TOKEN_ENDPOINT:
            group_key = "token:{0}".format(item["app_id"] or "unknown")
            title = "tenant_access_token"
        elif (
            item["endpoint"].startswith(MESSAGES_ENDPOINT + "?receive_id_type=chat_id")
            and item["task_id"]
        ):
            group_key = "messages:{0}:{1}".format(
                item["app_id"] or "unknown", item["task_id"]
            )
            title = "messages / chat_id"
        else:
            continue
        group = request_groups.setdefault(
            group_key,
            {
                "key": group_key,
                "title": title,
                "app_id": item["app_id"],
                "task_id": item["task_id"],
                "task_name": item["task_name"],
                "agents": [],
            },
        )
        if item["agent_id"] not in {entry["agent_id"] for entry in group["agents"]}:
            group["agents"].append(
                {
                    "agent_id": item["agent_id"],
                    "tag": item["tag"],
                    "hostname": item["hostname"],
                    "primary_ip": item["primary_ip"],
                }
            )

    duplicate_request_groups = [
        group for group in request_groups.values() if len(group["agents"]) > 1
    ]
    duplicate_request_groups.sort(
        key=lambda item: (0 if item["key"].startswith("messages:") else 1, item["key"])
    )
    one_hour_ago = now.timestamp() - 3600
    messages_chat_count = 0
    for item in request_rows:
        called_at = _parse_time(item["called_at"])
        if (
            called_at
            and called_at.timestamp() >= one_hour_ago
            and item["ok"]
            and item["endpoint"].startswith(
                MESSAGES_ENDPOINT + "?receive_id_type=chat_id"
            )
        ):
            messages_chat_count += 1

    return {
        "ok": True,
        "updated_at": updated_at,
        "summary": {
            "agents": len(agents),
            "online": len(online),
            "bot_running": len(active_running),
            "duplicate_groups": len(duplicate_groups),
            "duplicate_request_groups": len(duplicate_request_groups),
            "messages_chat_1h": messages_chat_count,
        },
        "duplicate_groups": duplicate_groups,
        "duplicate_request_groups": duplicate_request_groups,
        "agents": agents,
        "events": list(reversed(events[-200:])),
        "requests": visible_requests,
    }


def load_scan_results() -> list[dict]:
    """读取所有一次性扫描结果，每台机器只保留最新一条。"""
    latest = {}
    for path in glob.glob(os.path.join(DATA_DIR, "*.json")):
        try:
            with open(path, "r", encoding="utf-8") as fh:
                data = json.load(fh)
        except (OSError, ValueError):
            continue
        if data.get("type") != "result":
            continue
        if str(data.get("tag") or "").startswith("self-test"):
            continue
        findings = data.get("findings") or []
        counts = {"critical": 0, "high": 0, "medium": 0, "low": 0}
        for item in findings:
            severity = str(item.get("severity") or "")
            if severity in counts:
                counts[severity] += 1
        finished = data.get("_received_at") or data.get("finished_at") or ""
        host = data.get("hostname") or os.path.basename(path)
        primary_ip = data.get("primary_ip") or ""
        key = "{0}|{1}".format(host, primary_ip)
        row = {
            "host": host,
            "tag": data.get("tag") or "",
            "ips": data.get("ips") or [],
            "primary_ip": primary_ip,
            "timezone": data.get("timezone") or "",
            "hits": data.get("hit_count", len(findings)),
            "critical": counts["critical"],
            "high": counts["high"],
            "medium": counts["medium"],
            "low": counts["low"],
            "kinds": sorted(
                {str(x.get("kind") or "") for x in findings if x.get("kind")}
            ),
            "finished_at": finished,
            "file": os.path.basename(path),
        }
        if key not in latest or finished >= latest[key]["finished_at"]:
            latest[key] = row
    return sorted(latest.values(), key=lambda item: item["finished_at"], reverse=True)


def render_scan_page(rows: list[dict]) -> str:
    total = len(rows)
    hit_hosts = sum(1 for row in rows if row["hits"])
    critical_hosts = sum(1 for row in rows if row["critical"])
    body = []
    for row in rows:
        cls = "crit" if row["critical"] else ("warn" if row["hits"] else "")
        kinds = ", ".join(row["kinds"][:6])
        body.append(
            "<tr class='{cls}'>"
            "<td>{tag}</td><td>{host}</td><td>{ip}</td>"
            "<td class='num'>{hits}</td><td class='num'>{crit}</td><td class='num'>{high}</td>"
            "<td>{kinds}</td><td>{finished}</td></tr>".format(
                cls=cls,
                tag=html.escape(row["tag"]),
                host=html.escape(row["host"]),
                ip=html.escape(row["primary_ip"] or ", ".join(row["ips"])),
                hits=row["hits"],
                crit=row["critical"],
                high=row["high"],
                kinds=html.escape(kinds),
                finished=html.escape(row["finished_at"]),
            )
        )
    if not body:
        body.append("<tr><td colspan='8' class='empty'>还没有收到一次性扫描结果</td></tr>")
    page = """<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta http-equiv="refresh" content="30">
<title>HZX 历史扫描结果</title>
<style>
body{font-family:'Microsoft YaHei',Arial,sans-serif;background:#f3f5f9;color:#1d2331;margin:0;padding:24px}
h1{font-size:22px;margin:0 0 6px}.sub{color:#667085;font-size:13px;margin-bottom:16px}
table{width:100%;border-collapse:collapse;background:#fff;border-radius:12px;overflow:hidden;box-shadow:0 6px 20px -12px rgba(20,30,60,.3);font-size:13px}
th,td{padding:10px 12px;border-bottom:1px solid #e7ebf2;text-align:left;vertical-align:top}
th{background:#f7f9fc;color:#4b5565;font-weight:600}
tr.crit td{background:#fff2f0}tr.warn td{background:#fffaf0}
.num{text-align:right;font-variant-numeric:tabular-nums}.empty{text-align:center;color:#98a2b3;padding:30px}
a{color:#2457c5}
</style></head><body>
<h1>HZX 历史扫描结果</h1>
<div class="sub">机器 <b>__TOTAL__</b> 台 · 有命中 <b>__HITS__</b> 台 · 有 critical <b>__CRIT__</b> 台 · 每 30 秒刷新</div>
<table><thead><tr><th>自动名称</th><th>主机名</th><th>主 IP</th><th>命中</th><th>Critical</th><th>High</th><th>发现类型</th><th>完成时间</th></tr></thead>
<tbody>__BODY__</tbody></table>
<p class="sub" style="margin-top:14px"><a href="/monitor">返回实时监控</a> · JSON: <a href="/results">/results</a> · 健康检查: <a href="/health">/health</a></p>
</body></html>"""
    return (
        page.replace("__TOTAL__", str(total))
        .replace("__HITS__", str(hit_hosts))
        .replace("__CRIT__", str(critical_hosts))
        .replace("__BODY__", "\n".join(body))
    )


def render_monitor_page() -> str:
    return """<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>HZX 机器人实时监控</title>
<style>
:root{--ink:#172033;--muted:#667085;--line:#e4e9f1;--green:#087a55;--red:#b42318;--amber:#9a6700;--blue:#2457c5}
*{box-sizing:border-box}body{font-family:'Microsoft YaHei',Arial,sans-serif;background:#f3f5f9;color:var(--ink);margin:0;padding:24px}
.wrap{max-width:1500px;margin:auto}.head{display:flex;justify-content:space-between;align-items:end;gap:16px;margin-bottom:18px}
h1{font-size:24px;margin:0 0 5px}.sub{color:var(--muted);font-size:13px}.dot{display:inline-block;width:8px;height:8px;border-radius:50%;background:#98a2b3;margin-right:7px}
.dot.live{background:#12b76a;box-shadow:0 0 0 4px #d1fadf}.cards{display:grid;grid-template-columns:repeat(5,minmax(135px,1fr));gap:12px;margin-bottom:14px}
.card{background:#fff;border:1px solid var(--line);border-radius:12px;padding:16px;box-shadow:0 7px 22px -20px #101828}
.value{font-size:28px;font-weight:700;line-height:1.1}.label{font-size:12px;color:var(--muted);margin-top:6px}
.alert{display:none;background:#fff1f0;border:1px solid #ffccc7;color:#8e1b13;border-radius:12px;padding:14px 16px;margin-bottom:14px;line-height:1.7}
.alert.show{display:block}.alert b{font-size:16px}.panel{background:#fff;border:1px solid var(--line);border-radius:12px;overflow:hidden;margin-bottom:16px}
.panel-title{font-weight:700;padding:14px 16px;border-bottom:1px solid var(--line);display:flex;justify-content:space-between;align-items:center}
.panel-title small{font-weight:400;color:var(--muted)}table{width:100%;border-collapse:collapse;font-size:13px}
th,td{text-align:left;vertical-align:top;padding:11px 12px;border-bottom:1px solid #edf0f5}th{background:#f8fafc;color:#475467;font-size:12px;white-space:nowrap}
tr:last-child td{border-bottom:0}.state{display:inline-block;border-radius:999px;padding:3px 9px;font-size:12px;white-space:nowrap}
.running{background:#dcfae6;color:var(--green)}.idle{background:#eef4ff;color:var(--blue)}.offline{background:#f2f4f7;color:#667085}.stale{background:#fff7e6;color:var(--amber)}
.mono{font-family:Consolas,monospace;font-size:12px;overflow-wrap:anywhere}.muted{color:var(--muted)}.line{display:block;margin:2px 0}
.empty{text-align:center;color:var(--muted);padding:35px}.event-started{color:var(--green);font-weight:600}.event-stopped{color:var(--red);font-weight:600}
@media(max-width:800px){body{padding:12px}.cards{grid-template-columns:repeat(2,1fr)}.panel{overflow-x:auto}table{min-width:900px}.head{align-items:start;flex-direction:column}}
</style></head><body><div class="wrap">
<div class="head"><div><h1>HZX 机器人实时监控</h1><div class="sub"><span id="liveDot" class="dot"></span><span id="refreshText">正在连接采集端...</span></div></div><div class="sub">页面每 5 秒刷新 · <a href="/scan">历史扫描</a> · <a href="/api/monitor">JSON</a></div></div>
<div id="duplicate" class="alert"></div>
<div class="cards">
<div class="card"><div id="cAgents" class="value">0</div><div class="label">已登记机器</div></div>
<div class="card"><div id="cOnline" class="value">0</div><div class="label">心跳在线</div></div>
<div class="card"><div id="cRunning" class="value">0</div><div class="label">机器人正在运行</div></div>
<div class="card"><div id="cRequests" class="value">0</div><div class="label">最近 1 小时 messages</div></div>
<div class="card"><div id="cDuplicateRequests" class="value">0</div><div class="label">重复 API 请求组</div></div>
</div>
<div class="panel"><div class="panel-title"><span>飞书关键 API 实时请求</span><small>精确路径 · 最近 24 小时 · 页面每 5 秒刷新</small></div>
<table><thead><tr><th>时间</th><th>来源机器</th><th>请求</th><th>App ID</th><th>任务 / 触发</th><th>结果</th><th>来源实例</th></tr></thead><tbody id="requestRows"><tr><td colspan="7" class="empty">正在读取请求审计...</td></tr></tbody></table></div>
<div class="panel"><div class="panel-title"><span>机器与机器人状态</span><small id="updated">—</small></div>
<table><thead><tr><th>状态</th><th>机器 / 别名</th><th>主 IP</th><th>启动方式与实例</th><th>机器人 / App ID</th><th>最后心跳</th></tr></thead><tbody id="agentRows"><tr><td colspan="6" class="empty">正在读取...</td></tr></tbody></table></div>
<div class="panel"><div class="panel-title"><span>最近状态变化</span><small>上线、启动、停止和实例变化</small></div>
<table><thead><tr><th>时间</th><th>事件</th><th>机器</th><th>说明</th></tr></thead><tbody id="eventRows"><tr><td colspan="4" class="empty">暂无事件</td></tr></tbody></table></div>
</div>
<script>
const esc = (v) => String(v ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const fmt = (v) => { if (!v) return '—'; const d = new Date(v); return isNaN(d.getTime()) ? esc(v) : d.toLocaleString('zh-CN', {hour12:false}); };
const statusMap = {
  running:['运行中','running'], online_idle:['在线 / 未运行','idle'],
  stale_running:['心跳超时 / 上次运行','stale'], offline:['离线','offline']
};
const eventMap = {
  agent_online:'代理上线', agent_reconnected:'代理恢复', bot_started:'机器人启动',
  bot_stopped:'机器人停止', bot_instance_changed:'运行实例变化'
};
function instanceHtml(list) {
  if (!list || !list.length) return '<span class="muted">未发现调度器实例</span>';
  return list.map(x => {
    const kind = x.kind === 'docker' ? 'Docker' : (x.kind === 'process' ? '进程' : esc(x.kind));
    const name = x.name || x.pid || x.id || 'unknown';
    const port = x.host_ports && x.host_ports.length ? ' · 端口 ' + esc(x.host_ports.join(', ')) : '';
    const status = x.status || x.state || '';
    const image = x.image ? ' · ' + esc(x.image) : '';
    const proxy = x.forwarded_to ? ' · 转发到 ' + esc(x.forwarded_to) : '';
    const owner = x.listener_process ? ' · 监听进程 ' + esc(x.listener_process) : '';
    const source = x.working_dir ? '<span class="line muted">' + esc(x.working_dir) + '</span>' : '';
    return '<span class="line">' + kind + ': <b>' + esc(name) + '</b>' + image + port + (status ? ' · ' + esc(status) : '') + owner + proxy + '</span>' + source;
  }).join('');
}
function botHtml(agent) {
  if (agent.bot_accounts && agent.bot_accounts.length) {
    return agent.bot_accounts.map(x => '<span class="line"><b>' + esc(x.name || '未命名机器人') + '</b><span class="mono muted"> ' + esc(x.app_id) + '</span></span>').join('');
  }
  if (agent.app_info && agent.app_info.length) {
    return agent.app_info.map(x => '<span class="line"><b>' + esc(x.app_name || 'HZX') + '</b><span class="muted"> ' + esc(x.version || '') + '</span></span>').join('');
  }
  return '<span class="muted">未识别到机器人身份</span>';
}
function requestLabel(item) {
  if (item.endpoint === '/open-apis/auth/v3/tenant_access_token/internal') {
    return '<b>tenant_access_token</b><span class="line mono muted">' + esc(item.endpoint) + '</span>';
  }
  return '<b>messages / ' + esc(item.receive_id_type || 'unknown') + '</b><span class="line mono muted">' + esc(item.endpoint) + '</span>';
}
function render(data) {
  document.getElementById('cAgents').textContent = data.summary.agents;
  document.getElementById('cOnline').textContent = data.summary.online;
  document.getElementById('cRunning').textContent = data.summary.bot_running;
  document.getElementById('cRequests').textContent = data.summary.messages_chat_1h || 0;
  document.getElementById('cDuplicateRequests').textContent = data.summary.duplicate_request_groups || 0;
  document.getElementById('updated').textContent = '采集端更新 ' + fmt(data.updated_at);
  const dot = document.getElementById('liveDot'); dot.className = 'dot live';
  document.getElementById('refreshText').textContent = '采集端连接正常';

  const dup = document.getElementById('duplicate');
  const processDuplicates = data.duplicate_groups || [];
  const requestDuplicates = data.duplicate_request_groups || [];
  if (processDuplicates.length || requestDuplicates.length) {
    dup.className = 'alert show';
    const processHtml = processDuplicates.length
      ? '<b>同一机器人被多台机器同时启动</b><br>' + processDuplicates.map(g =>
          esc(g.label) + '：' + g.agents.map(a => esc(a.tag || a.hostname) + ' (' + esc(a.primary_ip) + ')').join('、')
        ).join('<br>')
      : '';
    const requestHtml = requestDuplicates.length
      ? '<b>同一机器人短时间内在多台机器发出关键 API 请求</b><br>' + requestDuplicates.map(g =>
          esc(g.title) + ' · ' + esc(g.task_name || g.task_id || g.app_id) + '：' +
          g.agents.map(a => esc(a.tag || a.hostname) + ' (' + esc(a.primary_ip) + ')').join('、')
        ).join('<br>')
      : '';
    dup.innerHTML = [processHtml, requestHtml].filter(Boolean).join('<br><br>') + '<br><br>请登录对应机器停止多余实例，避免飞书消息重复发送。';
  } else { dup.className = 'alert'; dup.innerHTML = ''; }

  const requests = (data.requests || []).map(x => {
    const stateClass = x.ok ? 'running' : 'stale';
    const stateText = x.ok ? '成功' : '失败';
    const code = x.status_code != null ? 'HTTP ' + esc(x.status_code) : '';
    const feishuCode = x.response_code != null ? ' · code ' + esc(x.response_code) : '';
    const error = x.error ? '<span class="line muted" title="' + esc(x.error) + '">' + esc(x.error) + '</span>' : '';
    return '<tr><td>' + fmt(x.called_at) + '</td>' +
      '<td><b>' + esc(x.tag || x.hostname) + '</b><span class="line mono muted">' + esc(x.primary_ip) + '</span></td>' +
      '<td>' + requestLabel(x) + '</td><td class="mono">' + esc(x.app_id) + '</td>' +
      '<td>' + esc(x.task_name || x.task_id || '—') + '<span class="line muted">' + esc(x.trigger || '') + '</span></td>' +
      '<td><span class="state ' + stateClass + '">' + stateText + '</span><span class="line muted">' + code + feishuCode + '</span>' + error + '</td>' +
      '<td>' + esc(x.source_kind || '') + '<span class="line mono muted">' + esc(x.source_container || '') + '</span></td></tr>';
  });
  document.getElementById('requestRows').innerHTML = requests.length ? requests.join('') : '<tr><td colspan="7" class="empty">还没有关键 API 请求。请确认机器人已部署本次审计版本，并且监控代理正在运行。</td></tr>';

  const rows = data.agents.map(a => {
    const s = statusMap[a.state] || [a.state, 'offline'];
    return '<tr><td><span class="state ' + s[1] + '">' + esc(s[0]) + '</span></td>' +
      '<td><b>' + esc(a.tag || a.hostname) + '</b><span class="line muted">' + esc(a.hostname) + '</span></td>' +
      '<td class="mono">' + esc(a.primary_ip) + '</td><td>' + instanceHtml(a.instances) + '</td>' +
      '<td>' + botHtml(a) + '</td><td>' + fmt(a.last_seen) + '<span class="line muted">代理 ' + esc(a.agent_version || '') + '</span></td></tr>';
  });
  document.getElementById('agentRows').innerHTML = rows.length ? rows.join('') : '<tr><td colspan="6" class="empty">还没有收到心跳。请在其他机器运行托盘一键安装命令。</td></tr>';

  const events = data.events.map(e => {
    const cls = e.event === 'bot_started' ? 'event-started' : (e.event === 'bot_stopped' ? 'event-stopped' : '');
    return '<tr><td>' + fmt(e.ts) + '</td><td class="' + cls + '">' + esc(eventMap[e.event] || e.event) + '</td>' +
      '<td><b>' + esc(e.tag || e.hostname) + '</b><span class="line mono muted">' + esc(e.primary_ip) + '</span></td><td>' + esc(e.detail || '') + '</td></tr>';
  });
  document.getElementById('eventRows').innerHTML = events.length ? events.join('') : '<tr><td colspan="4" class="empty">暂无事件</td></tr>';
}
async function refresh() {
  try {
    const resp = await fetch('/api/monitor', {cache:'no-store'});
    if (!resp.ok) throw new Error('HTTP ' + resp.status);
    render(await resp.json());
  } catch (err) {
    document.getElementById('liveDot').className = 'dot';
    document.getElementById('refreshText').textContent = '采集端连接失败：' + err.message;
  }
}
refresh(); setInterval(refresh, 5000);
</script></body></html>"""


class Handler(BaseHTTPRequestHandler):
    server_version = "HZXCollector/2.2"

    def _json(self, code, obj):
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _html(self, code, text):
        body = text.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _download(self, filename: str):
        path = os.path.join(TOOLS_DIR, os.path.basename(filename))
        if not os.path.isfile(path):
            self._json(404, {"ok": False, "error": "download file not found"})
            return
        with open(path, "rb") as fh:
            body = fh.read()
        is_bootstrap = filename == "install-hzx-monitor-tray.ps1"
        if is_bootstrap and body.startswith(b"\xef\xbb\xbf"):
            body = body[3:]
        self.send_response(200)
        self.send_header(
            "Content-Type",
            "text/plain; charset=utf-8"
            if is_bootstrap or filename.endswith(".md")
            else "application/octet-stream",
        )
        self.send_header("Content-Length", str(len(body)))
        self.send_header(
            "Content-Disposition",
            "{0}; filename={1}".format(
                "inline" if is_bootstrap or filename.endswith(".md") else "attachment",
                os.path.basename(filename),
            ),
        )
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _authorized(self) -> bool:
        if not COLLECTOR_TOKEN:
            return True
        supplied = self.headers.get("X-Collector-Token", "")
        return supplied == COLLECTOR_TOKEN

    def do_GET(self):  # noqa: N802
        path = self.path.split("?")[0].rstrip("/") or "/"
        if path in ("/health", "/api/health"):
            self._json(
                200,
                {
                    "ok": True,
                    "service": "hzx-collector",
                    "version": "2.2",
                    "auth_required": bool(COLLECTOR_TOKEN),
                },
            )
        elif path in DOWNLOAD_FILES:
            self._download(DOWNLOAD_FILES[path])
        elif path == "/download":
            self._json(
                200,
                {
                    "ok": True,
                    "files": [
                        {"path": key, "url": key}
                        for key in sorted(DOWNLOAD_FILES)
                    ],
                },
            )
        elif path == "/api/monitor":
            self._json(200, build_monitor_view())
        elif path in ("/", "/monitor"):
            self._html(200, render_monitor_page())
        elif path == "/scan":
            self._html(200, render_scan_page(load_scan_results()))
        elif path == "/results":
            rows = load_scan_results()
            self._json(200, {"ok": True, "count": len(rows), "results": rows})
        elif path == "/collect":
            self._json(
                405,
                {"ok": False, "error": "use POST", "hint": "实时页面请访问 /monitor"},
            )
        else:
            self._json(404, {"ok": False, "error": "not found"})

    def do_POST(self):  # noqa: N802
        if not self.path.startswith("/collect"):
            self._json(404, {"ok": False, "error": "not found"})
            return
        if not self._authorized():
            self._json(401, {"ok": False, "error": "invalid collector token"})
            return
        try:
            length = int(self.headers.get("Content-Length") or 0)
            if length < 0 or length > MAX_BODY_BYTES:
                self._json(413, {"ok": False, "error": "payload too large"})
                return
            raw = self.rfile.read(length) if length else b""
            data = json.loads(raw.decode("utf-8")) if raw else {}
            if not isinstance(data, dict):
                raise ValueError("JSON root must be an object")
        except Exception as exc:  # noqa: BLE001
            self._json(400, {"ok": False, "error": "bad json: {0}".format(exc)})
            return

        now = _utc_now()
        if data.get("type") in ("monitor", "heartbeat"):
            try:
                result = process_heartbeat(data, self.client_address[0])
            except Exception as exc:  # noqa: BLE001
                self._json(500, {"ok": False, "error": str(exc)})
                return
            print(
                "[{0:%H:%M:%S}] heartbeat host={1} ip={2} tag={3} running={4}".format(
                    now.astimezone(),
                    _safe_text(data.get("hostname"), 128),
                    self.client_address[0],
                    _safe_text(data.get("tag"), 128),
                    bool(data.get("running")),
                ),
                flush=True,
            )
            self._json(200, result)
            return

        data["_received_at"] = now.astimezone().strftime("%Y-%m-%d %H:%M:%S")
        data["_client_ip"] = self.client_address[0]
        host = re.sub(
            r"[^0-9A-Za-z._-]+",
            "_",
            str(data.get("hostname") or "unknown"),
        )
        filename = "{0}-{1:%Y%m%d-%H%M%S-%f}.json".format(
            host, now.astimezone()
        )
        path = os.path.join(DATA_DIR, filename)
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(data, fh, ensure_ascii=False, indent=2)

        kind = data.get("type", "?")
        tag = data.get("tag", "")
        hits = data.get("hit_count", "")
        print(
            "[{0:%H:%M:%S}] {1} host={2} ip={3} tag={4} hits={5} -> {6}".format(
                now.astimezone(),
                kind,
                host,
                self.client_address[0],
                tag,
                hits,
                filename,
            ),
            flush=True,
        )
        self._json(200, {"ok": True, "saved": filename})

    def log_message(self, fmt, *args):  # noqa: A003
        pass


class CollectorServer(ThreadingHTTPServer):
    daemon_threads = True


if __name__ == "__main__":
    print(
        "collector listening on 0.0.0.0:{0}, data={1}, auth={2}".format(
            PORT, DATA_DIR, "on" if COLLECTOR_TOKEN else "off"
        ),
        flush=True,
    )
    server = CollectorServer(("0.0.0.0", PORT), Handler)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("collector stopped", flush=True)
    finally:
        server.server_close()
