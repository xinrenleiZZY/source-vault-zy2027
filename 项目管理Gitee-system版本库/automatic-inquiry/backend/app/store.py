"""本系统自己的库（api.db）。

与 im.db 物理隔离：im.db 是 Node 侧的事实库（本系统只读），
配置 / 名单 / 任务 / 审计 全部落在这里，互不干扰。
"""

import base64
import json
import re
import sqlite3
import threading
import time
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterable

from . import (
    TASK_NO_VERSION_CODE, accounts, config, db, db_schema, legacy_migration,
)

_LOCK = threading.RLock()

SCHEMA = """
CREATE TABLE IF NOT EXISTS settings (
    key         TEXT PRIMARY KEY,
    value       TEXT,
    updated_at  INTEGER
);

CREATE TABLE IF NOT EXISTS library_creator (
    resource_type    TEXT NOT NULL,
    resource_key     TEXT NOT NULL,
    created_by       TEXT NOT NULL DEFAULT '',
    created_by_name  TEXT NOT NULL DEFAULT '',
    created_at       INTEGER NOT NULL,
    updated_at       INTEGER NOT NULL,
    PRIMARY KEY (resource_type, resource_key)
);

CREATE TABLE IF NOT EXISTS customer_flags (
    conv_key    TEXT NOT NULL,
    campaign_id INTEGER NOT NULL DEFAULT 0,   -- 0 = 全部（对所有任务生效）；>0 = 只对该任务生效
    conv_name   TEXT,
    list_type   TEXT NOT NULL,                -- whitelist / blacklist / dropped
    note        TEXT,
    updated_at  INTEGER,
    PRIMARY KEY (conv_key, campaign_id)
);

CREATE TABLE IF NOT EXISTS jobs (
    id          TEXT PRIMARY KEY,
    type        TEXT NOT NULL,
    payload     TEXT,
    status      TEXT NOT NULL,          -- queued / running / done / failed / canceled
    progress    TEXT,
    result      TEXT,
    error       TEXT,
    created_by  TEXT,
    priority    INTEGER DEFAULT 10,
    created_at  INTEGER,
    started_at  INTEGER,
    finished_at INTEGER,
    account_id  TEXT NOT NULL DEFAULT 'no1',
    claimed_by  TEXT,
    claimed_at  INTEGER,
    lease_until INTEGER
);
CREATE INDEX IF NOT EXISTS idx_jobs_account_status
  ON jobs(account_id, status, priority, created_at);
CREATE UNIQUE INDEX IF NOT EXISTS uq_jobs_one_running_account
  ON jobs(account_id) WHERE status='running';

CREATE INDEX IF NOT EXISTS idx_jobs_status ON jobs(status);
CREATE INDEX IF NOT EXISTS idx_jobs_created ON jobs(created_at DESC);
CREATE INDEX IF NOT EXISTS idx_jobs_status_created ON jobs(status, created_at DESC);

CREATE TABLE IF NOT EXISTS browser_identity_leases (
    identity_key TEXT PRIMARY KEY,
    account_id   TEXT NOT NULL,
    owner_token  TEXT NOT NULL,
    expires_at   INTEGER NOT NULL,
    updated_at   INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS runtime_leases (
    role        TEXT PRIMARY KEY,
    owner_token TEXT NOT NULL,
    expires_at  INTEGER NOT NULL,
    updated_at  INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS feishu_apps (
    app_id TEXT PRIMARY KEY, name TEXT NOT NULL, secret_enc TEXT NOT NULL,
    enabled INTEGER NOT NULL DEFAULT 1, created_at INTEGER NOT NULL,
    updated_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS feishu_groups (
    chat_id TEXT PRIMARY KEY, name TEXT NOT NULL, description TEXT DEFAULT '',
    enabled INTEGER NOT NULL DEFAULT 1, created_at INTEGER NOT NULL,
    updated_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS feishu_config (
    id INTEGER PRIMARY KEY, default_chat_id TEXT DEFAULT '',
    alert_chat_ids TEXT DEFAULT '[]', group_whitelist TEXT DEFAULT '[]',
    receive_id_type TEXT NOT NULL DEFAULT 'chat_id', updated_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS campaign_feishu_settings (
    campaign_id INTEGER PRIMARY KEY, feishu_app_id TEXT NOT NULL,
    feishu_chat_id TEXT NOT NULL, updated_at INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS feishu_deliveries (
    id              TEXT PRIMARY KEY,
    campaign_id     INTEGER NOT NULL,
    chat_id         TEXT NOT NULL DEFAULT '',
    app_id          TEXT NOT NULL DEFAULT '',
    send_card       INTEGER NOT NULL DEFAULT 1,
    send_file       INTEGER NOT NULL DEFAULT 1,
    card_sent       INTEGER NOT NULL DEFAULT 0,
    file_sent       INTEGER,
    status          TEXT NOT NULL,
    attempts        INTEGER NOT NULL DEFAULT 0,
    max_attempts    INTEGER NOT NULL DEFAULT 3,
    next_attempt_at INTEGER NOT NULL DEFAULT 0,
    retryable       INTEGER NOT NULL DEFAULT 0,
    provider_code   TEXT NOT NULL DEFAULT '',
    last_error      TEXT NOT NULL DEFAULT '',
    result_json     TEXT NOT NULL DEFAULT '{}',
    requested_by    TEXT NOT NULL DEFAULT '',
    created_at      INTEGER NOT NULL,
    updated_at      INTEGER NOT NULL,
    finished_at     INTEGER
);
CREATE INDEX IF NOT EXISTS idx_feishu_delivery_due
    ON feishu_deliveries(status, next_attempt_at);
CREATE INDEX IF NOT EXISTS idx_feishu_delivery_campaign
    ON feishu_deliveries(campaign_id, created_at DESC);

CREATE TABLE IF NOT EXISTS ai_providers (
    provider_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    protocol TEXT NOT NULL DEFAULT 'openai_compatible',
    base_url TEXT NOT NULL,
    api_key_enc TEXT,
    enabled INTEGER NOT NULL DEFAULT 1,
    config_json TEXT NOT NULL DEFAULT '{}',
    created_at INTEGER NOT NULL,
    updated_at INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS ai_models (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    provider_id TEXT NOT NULL,
    model_key TEXT NOT NULL,
    display_name TEXT NOT NULL,
    context_window INTEGER,
    max_output_tokens INTEGER NOT NULL DEFAULT 4096,
    supports_vision INTEGER NOT NULL DEFAULT 0,
    supports_json INTEGER NOT NULL DEFAULT 1,
    input_price REAL,
    output_price REAL,
    currency TEXT NOT NULL DEFAULT 'CNY',
    enabled INTEGER NOT NULL DEFAULT 1,
    is_default INTEGER NOT NULL DEFAULT 0,
    config_json TEXT NOT NULL DEFAULT '{}',
    created_at INTEGER NOT NULL,
    updated_at INTEGER NOT NULL,
    UNIQUE(provider_id, model_key)
);
CREATE UNIQUE INDEX IF NOT EXISTS uq_ai_models_one_default
    ON ai_models(is_default) WHERE is_default = 1;

CREATE TABLE IF NOT EXISTS ai_model_routes (
    route_key TEXT PRIMARY KEY,
    model_id INTEGER,
    updated_at INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS user_preferences (
    username TEXT PRIMARY KEY,
    user_id INTEGER,
    theme TEXT NOT NULL DEFAULT 'system',
    language TEXT NOT NULL DEFAULT 'system',
    timezone TEXT NOT NULL DEFAULT 'Asia/Shanghai',
    task_notifications INTEGER NOT NULL DEFAULT 1,
    recent_event_notifications INTEGER NOT NULL DEFAULT 1,
    updated_at INTEGER NOT NULL
);

/* 全自动流程：父流程 + 小步骤。每一步都是一个短作业，事件任务可以插队。 */
CREATE TABLE IF NOT EXISTS flow_runs (
    id          TEXT PRIMARY KEY,
    campaign_id INTEGER NOT NULL,
    status      TEXT NOT NULL,          -- running / done / failed / canceled
    payload     TEXT,
    created_at  INTEGER,
    updated_at  INTEGER
);

CREATE TABLE IF NOT EXISTS flow_steps (
    id          TEXT PRIMARY KEY,
    flow_id     TEXT NOT NULL,
    campaign_id INTEGER NOT NULL,
    step_no     INTEGER NOT NULL,
    kind        TEXT NOT NULL,
    payload     TEXT,
    status      TEXT NOT NULL,          -- pending / queued / running / done / failed / canceled
    run_after   INTEGER DEFAULT 0,
    attempts    INTEGER DEFAULT 0,
    result      TEXT,
    error       TEXT,
    created_at  INTEGER,
    updated_at  INTEGER
);
CREATE INDEX IF NOT EXISTS idx_flow_steps_due ON flow_steps(status, run_after);
CREATE INDEX IF NOT EXISTS idx_flow_steps_flow ON flow_steps(flow_id, step_no);

/* 每个任务最多一条活动全自动流程。这个表是跨进程的数据库锁，
   不能只靠前端禁用按钮或 Python 进程内 RLock。流程进入终态时自动释放。 */
CREATE TABLE IF NOT EXISTS active_flow_locks (
    campaign_id INTEGER PRIMARY KEY,
    flow_id     TEXT NOT NULL UNIQUE,
    acquired_at INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS audit (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    at          INTEGER,
    username    TEXT,
    action      TEXT,
    params      TEXT,
    result      TEXT,
    ip          TEXT
);

CREATE TABLE IF NOT EXISTS visitor_audit (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    at           INTEGER NOT NULL,
    username     TEXT NOT NULL DEFAULT '',
    display_name TEXT NOT NULL DEFAULT '',
    ip           TEXT NOT NULL DEFAULT '',
    event_type   TEXT NOT NULL DEFAULT 'page_view',
    path         TEXT NOT NULL DEFAULT '',
    page_title   TEXT NOT NULL DEFAULT '',
    target       TEXT NOT NULL DEFAULT '',
    referrer     TEXT NOT NULL DEFAULT '',
    user_agent   TEXT NOT NULL DEFAULT '',
    meta         TEXT NOT NULL DEFAULT '{}'
);
CREATE INDEX IF NOT EXISTS idx_visitor_audit_at ON visitor_audit(at DESC);
CREATE INDEX IF NOT EXISTS idx_visitor_audit_user ON visitor_audit(username, at DESC);
CREATE INDEX IF NOT EXISTS idx_visitor_audit_ip ON visitor_audit(ip, at DESC);
CREATE INDEX IF NOT EXISTS idx_visitor_audit_type ON visitor_audit(event_type, at DESC);

CREATE TABLE IF NOT EXISTS logs (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    at          INTEGER,
    level       TEXT,
    source      TEXT,
    message     TEXT
);

/* 单个比价任务的业务参数覆盖值。
   只存"用户在新建任务时显式填了"的字段，没填的不存 —— 这样全局默认值改了会自然生效。 */
CREATE TABLE IF NOT EXISTS campaign_params (
    campaign_id INTEGER PRIMARY KEY,
    params      TEXT,
    updated_at  INTEGER
);

/* 每个任务固定归属一个浏览器/账户通道。旧任务没有记录时默认 no1。 */
CREATE TABLE IF NOT EXISTS campaign_accounts (
    campaign_id INTEGER PRIMARY KEY,
    account_id  TEXT NOT NULL,
    updated_at  INTEGER NOT NULL
);

/* 任务对外编号元数据。业务库只保存 campaign_id，编号与门户操作人保存在系统库。 */
CREATE TABLE IF NOT EXISTS campaign_task_counters (
    account_id  TEXT NOT NULL,
    last_seq    INTEGER NOT NULL,
    PRIMARY KEY (account_id)
);

CREATE TABLE IF NOT EXISTS campaign_metadata (
    campaign_id       INTEGER PRIMARY KEY,
    task_no           TEXT NOT NULL UNIQUE,
    template_id       INTEGER,
    created_by        TEXT DEFAULT '',
    created_by_name   TEXT DEFAULT '',
    launched_by       TEXT DEFAULT '',
    launched_by_name  TEXT DEFAULT '',
    created_at        INTEGER,
    launched_at       INTEGER
);
CREATE INDEX IF NOT EXISTS idx_campaign_metadata_created_by
    ON campaign_metadata(created_by);
CREATE INDEX IF NOT EXISTS idx_campaign_metadata_launched_by
    ON campaign_metadata(launched_by);

/* AIS 侧 DSH 会话映射与重建依据。权威业务事实仍在任务/报价台账。 */
CREATE TABLE IF NOT EXISTS dsh_sessions (
    campaign_id       INTEGER NOT NULL,
    conv_key          TEXT NOT NULL,
    account_id        TEXT NOT NULL DEFAULT 'no1',
    session_key       TEXT NOT NULL,
    session_id        TEXT,
    title             TEXT NOT NULL DEFAULT '',
    revision          INTEGER NOT NULL DEFAULT 0,
    status            TEXT NOT NULL DEFAULT 'active',
    supplier_ref      TEXT NOT NULL DEFAULT '',
    kb_version        TEXT NOT NULL DEFAULT '',
    sop_version       TEXT NOT NULL DEFAULT '',
    recovery_count    INTEGER NOT NULL DEFAULT 0,
    last_recovery_at  INTEGER,
    created_at        INTEGER,
    updated_at        INTEGER,
    PRIMARY KEY (campaign_id, conv_key)
);
CREATE UNIQUE INDEX IF NOT EXISTS idx_dsh_sessions_session_key
    ON dsh_sessions(session_key);

/* 仅在 AIS 批准 DSH memory proposal 后落库，供重建和审计使用。 */
CREATE TABLE IF NOT EXISTS dsh_approved_facts (
    campaign_id       INTEGER NOT NULL,
    conv_key          TEXT NOT NULL,
    field             TEXT NOT NULL,
    value_json        TEXT NOT NULL,
    evidence_ids_json TEXT NOT NULL DEFAULT '[]',
    confidence        REAL,
    proposal_id       TEXT NOT NULL DEFAULT '',
    analysis_id       TEXT NOT NULL DEFAULT '',
    approved_at       INTEGER NOT NULL,
    updated_at        INTEGER NOT NULL,
    PRIMARY KEY (campaign_id, conv_key, field)
);

/* DSH 调用审计。只保存业务关联、耗时、状态与错误，不保存 token 或请求正文。 */
CREATE TABLE IF NOT EXISTS dsh_calls (
    id                    INTEGER PRIMARY KEY AUTOINCREMENT,
    client_request_id     TEXT NOT NULL UNIQUE,
    request_id            TEXT,
    endpoint              TEXT NOT NULL,
    method                TEXT NOT NULL,
    campaign_id           INTEGER,
    account_id            TEXT NOT NULL DEFAULT '',
    conv_key              TEXT NOT NULL DEFAULT '',
    session_id            TEXT NOT NULL DEFAULT '',
    analysis_id           TEXT NOT NULL DEFAULT '',
    reply_id              TEXT NOT NULL DEFAULT '',
    commit_id             TEXT NOT NULL DEFAULT '',
    kb_version            TEXT NOT NULL DEFAULT '',
    sop_version           TEXT NOT NULL DEFAULT '',
    matched_rule_ids_json TEXT NOT NULL DEFAULT '[]',
    status_code           INTEGER NOT NULL DEFAULT 0,
    error_code            TEXT NOT NULL DEFAULT '',
    error_message         TEXT NOT NULL DEFAULT '',
    retryable             INTEGER NOT NULL DEFAULT 0,
    recovery_recovered    INTEGER NOT NULL DEFAULT 0,
    recovery_code         TEXT NOT NULL DEFAULT '',
    duration_ms           INTEGER NOT NULL DEFAULT 0,
    created_at            INTEGER NOT NULL,
    finished_at           INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_dsh_calls_campaign
    ON dsh_calls(campaign_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_dsh_calls_session
    ON dsh_calls(session_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_dsh_calls_created
    ON dsh_calls(created_at DESC);

/* 消息中心读模型。聊天属于账户事实，不再依赖运行中的询价任务才入库。 */
CREATE TABLE IF NOT EXISTS message_center_sync (
    account_id         TEXT PRIMARY KEY,
    source             TEXT NOT NULL DEFAULT '1688-webim',
    sdk_version        TEXT NOT NULL DEFAULT '',
    status             TEXT NOT NULL DEFAULT 'unknown',
    login_ok           INTEGER NOT NULL DEFAULT 0,
    bound              INTEGER NOT NULL DEFAULT 0,
    queue_size         INTEGER NOT NULL DEFAULT 0,
    last_poll_at       INTEGER,
    last_reconcile_at  INTEGER,
    last_event_at      INTEGER,
    last_error         TEXT NOT NULL DEFAULT '',
    updated_at         INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS message_center_conversations (
    account_id              TEXT NOT NULL,
    conv_key                TEXT NOT NULL,
    conv_name               TEXT NOT NULL DEFAULT '',
    peer_name               TEXT NOT NULL DEFAULT '',
    self_name               TEXT NOT NULL DEFAULT '',
    source_unread_count     INTEGER NOT NULL DEFAULT 0,
    last_message_id         TEXT NOT NULL DEFAULT '',
    last_message_preview    TEXT NOT NULL DEFAULT '',
    last_message_role       TEXT NOT NULL DEFAULT '',
    last_message_at         INTEGER NOT NULL DEFAULT 0,
    history_message_id      TEXT NOT NULL DEFAULT '',
    history_synced_at       INTEGER NOT NULL DEFAULT 0,
    source                  TEXT NOT NULL DEFAULT '1688-webim',
    raw_json                TEXT NOT NULL DEFAULT '{}',
    updated_at              INTEGER NOT NULL,
    PRIMARY KEY (account_id, conv_key)
);
CREATE INDEX IF NOT EXISTS idx_mc_conversations_account_time
    ON message_center_conversations(account_id, last_message_at DESC);
CREATE TABLE IF NOT EXISTS message_center_messages (
    account_id              TEXT NOT NULL,
    conv_key                TEXT NOT NULL,
    message_id              TEXT NOT NULL,
    source_message_id       TEXT NOT NULL DEFAULT '',
    client_message_id       TEXT NOT NULL DEFAULT '',
    source                  TEXT NOT NULL DEFAULT '1688-webim',
    role                    TEXT NOT NULL DEFAULT 'supplier',
    sender_id               TEXT NOT NULL DEFAULT '',
    sender_name             TEXT NOT NULL DEFAULT '',
    receiver_id             TEXT NOT NULL DEFAULT '',
    receiver_name           TEXT NOT NULL DEFAULT '',
    sent_at                 INTEGER NOT NULL DEFAULT 0,
    message_type            TEXT NOT NULL DEFAULT 'text',
    text_content            TEXT NOT NULL DEFAULT '',
    image_url               TEXT NOT NULL DEFAULT '',
    link_url                TEXT NOT NULL DEFAULT '',
    raw_type                TEXT NOT NULL DEFAULT '',
    raw_json                TEXT NOT NULL DEFAULT '{}',
    send_status             TEXT NOT NULL DEFAULT 'received',
    created_at              INTEGER NOT NULL,
    updated_at              INTEGER NOT NULL,
    PRIMARY KEY (account_id, message_id)
);
CREATE INDEX IF NOT EXISTS idx_mc_messages_thread
    ON message_center_messages(account_id, conv_key, sent_at DESC);
CREATE INDEX IF NOT EXISTS idx_mc_messages_source
    ON message_center_messages(account_id, conv_key, source_message_id);
CREATE TABLE IF NOT EXISTS message_center_state (
    account_id            TEXT NOT NULL,
    conv_key              TEXT NOT NULL,
    local_read_at         INTEGER NOT NULL DEFAULT 0,
    last_read_message_id  TEXT NOT NULL DEFAULT '',
    manual_takeover       INTEGER NOT NULL DEFAULT 0,
    manual_takeover_by    TEXT NOT NULL DEFAULT '',
    manual_takeover_at    INTEGER,
    updated_at            INTEGER NOT NULL,
    PRIMARY KEY (account_id, conv_key)
);
CREATE TABLE IF NOT EXISTS message_center_outbox (
    id              TEXT PRIMARY KEY,
    kind            TEXT NOT NULL,
    campaign_id     INTEGER NOT NULL DEFAULT 0,
    account_id      TEXT NOT NULL,
    conv_key        TEXT NOT NULL,
    message_id      TEXT NOT NULL DEFAULT '',
    payload_json    TEXT NOT NULL DEFAULT '{}',
    status          TEXT NOT NULL DEFAULT 'pending',
    attempts        INTEGER NOT NULL DEFAULT 0,
    next_attempt_at INTEGER NOT NULL DEFAULT 0,
    last_error      TEXT NOT NULL DEFAULT '',
    created_at      INTEGER NOT NULL,
    processed_at    INTEGER
);
CREATE INDEX IF NOT EXISTS idx_mc_outbox_due
    ON message_center_outbox(status, next_attempt_at);
CREATE INDEX IF NOT EXISTS idx_mc_outbox_message
    ON message_center_outbox(account_id, message_id);

/* 可复用的比价业务参数方案。任务创建时可一键套用，最多 100 套。 */
CREATE TABLE IF NOT EXISTS pricing_templates (
    id                   INTEGER PRIMARY KEY AUTOINCREMENT,
    name                 TEXT NOT NULL COLLATE NOCASE,
    description          TEXT DEFAULT '',
    search_mode          TEXT NOT NULL DEFAULT 'image_keyword',
    send_mode            TEXT NOT NULL,
    inquiry_count        INTEGER NOT NULL,
    slice_per_round      INTEGER NOT NULL,
    expected_price       REAL,
    expected_price_note  TEXT DEFAULT '',
    max_followups        INTEGER NOT NULL DEFAULT 5,
    duration_sec         INTEGER NOT NULL DEFAULT 0,
    reply_timeout_sec    INTEGER NOT NULL DEFAULT 60,
    created_by           TEXT DEFAULT '',
    updated_by           TEXT DEFAULT '',
    feishu_app_id        TEXT DEFAULT '',
    feishu_chat_id       TEXT DEFAULT '',
    created_at           INTEGER,
    updated_at           INTEGER
);
CREATE UNIQUE INDEX IF NOT EXISTS idx_pricing_templates_name
    ON pricing_templates(name COLLATE NOCASE);

CREATE TABLE IF NOT EXISTS app_user (
    username       TEXT PRIMARY KEY,
    display_name   TEXT,
    roles          TEXT,
    last_seen_at   INTEGER
);

CREATE TABLE IF NOT EXISTS notifications (
    username          TEXT NOT NULL,
    id                TEXT NOT NULL,
    type              TEXT NOT NULL,
    category          TEXT NOT NULL DEFAULT 'general',
    title             TEXT NOT NULL,
    description       TEXT,
    href              TEXT,
    created_at        INTEGER NOT NULL,
    read_at           INTEGER,
    acknowledged_at   INTEGER,
    hidden_at         INTEGER,
    updated_at        INTEGER NOT NULL,
    PRIMARY KEY (username, id)
);

/* 外部事件同步到通知的游标。清理已读通知时保留游标，避免旧事件被再次导入。 */
CREATE TABLE IF NOT EXISTS notification_sync_state (
    username    TEXT NOT NULL,
    source      TEXT NOT NULL,
    cursor      INTEGER NOT NULL DEFAULT 0,
    updated_at  INTEGER NOT NULL,
    PRIMARY KEY (username, source)
);
"""

MAX_PRICING_TEMPLATES = 100

# 允许按任务覆盖的业务参数（键与全局 settings 同名）
#   最多询价客户数量是"跨任务的安全上限"，故意不开放按任务覆盖，避免语义重叠
CAMPAIGN_PARAM_RULES: dict[str, tuple[str, Any, Any]] = {
    "send_mode": ("enum", ("send", "draft", "dry"), None),
    "inquiry_count": ("int", 0, 500),
    "slice_per_round": ("int", 1, 50),
    "expected_price": ("float", 0.0, None),
    "expected_price_note": ("str", None, None),
    "max_followups": ("int", 0, 5),
    "duration_sec": ("int", 0, 86400),
    "reply_timeout_sec": ("int", 1, 86400),
}

CAMPAIGN_PARAM_LABELS: dict[str, str] = {
    "send_mode": "发送模式",
    "inquiry_count": "询价客户数量",
    "slice_per_round": "同时处理会话数（队列轮转粒度）",
    "expected_price": "预期单价上限",
    "expected_price_note": "预期价格说明",
    "max_followups": "超时后最多主动追问",
    "duration_sec": "任务最长运行时长",
    "reply_timeout_sec": "每客户超时判定",
}


def validate_campaign_params(raw: dict[str, Any]) -> dict[str, Any]:
    """校验并规范化任务级参数覆盖值；非法直接抛 ValueError。"""
    if not isinstance(raw, dict):
        raise ValueError("params 必须是对象")
    out: dict[str, Any] = {}
    for key, value in raw.items():
        if key not in CAMPAIGN_PARAM_RULES:
            raise ValueError(f"不支持的参数：{key}（可用：{'、'.join(CAMPAIGN_PARAM_RULES)}）")
        if value is None or value == "":
            continue  # 留空 = 不覆盖
        kind, low, high = CAMPAIGN_PARAM_RULES[key]
        if kind == "enum":
            if value not in low:
                raise ValueError(f"{CAMPAIGN_PARAM_LABELS[key]} 只能是 {'/'.join(low)}")
            out[key] = value
        elif kind == "int":
            try:
                n = int(value)
            except (TypeError, ValueError):
                raise ValueError(f"{CAMPAIGN_PARAM_LABELS[key]} 必须是整数")
            if low is not None and n < low:
                raise ValueError(f"{CAMPAIGN_PARAM_LABELS[key]} 不能小于 {low}")
            if high is not None and n > high:
                raise ValueError(f"{CAMPAIGN_PARAM_LABELS[key]} 不能大于 {high}")
            out[key] = n
        elif kind == "float":
            try:
                f = float(value)
            except (TypeError, ValueError):
                raise ValueError(f"{CAMPAIGN_PARAM_LABELS[key]} 必须是数字")
            if low is not None and f < low:
                raise ValueError(f"{CAMPAIGN_PARAM_LABELS[key]} 不能小于 {low}")
            out[key] = f
        else:
            out[key] = str(value)
    return out

DEFAULT_SETTINGS: dict[str, Any] = {
    # 业务参数
    "send_mode": "send",                 # send / draft / dry
    "inquiry_count": 10,                 # 每个任务联系几家商家
    "max_inquiry_count": 100,            # 全局最多联系商家数（所有任务合计）
    "expected_price": None,              # 预期价格（达标判定用，null = 不判定）
    "expected_price_note": "",           # 预期价格说明（给业务人员看的备注）
    "slice_per_round": 2,                # 每个队列轮转步同时纳入几个会话（客户）
    # 护栏
    "min_interval_ms": 20000,            # 同一客户两条消息最小间隔
    "max_per_hour": 30,                  # 全局每小时最多发几条
    "quiet_hours_start": None,           # 免打扰开始小时（0-23，null = 不启用）
    "quiet_hours_end": None,             # 免打扰结束小时
    # 运行
    "auto_refresh_min": 30,              # 聊天页刷新间隔（分钟，0 = 不刷新）
    "scheduler_round_sec": 180,          # 队列轮转间隔（秒）
    "chrome_exe": "",                    # 调试实例用的 chrome.exe 路径（"" = 自动检测）
    # 1688 登录（「状态监控」页自动登录用；短信验证码仍需人工）
    "login_account": "",                 # 1688 账号（旺旺号 / 子账号）
    "login_password": "",                # 登录密码（★ 敏感：对外返回一律过滤，见 SECRET_SETTINGS）
}

# 绝不外发的配置项：/api/settings 与 /api/system/config 都要过滤掉，
# 否则任何登录用户（甚至前端表单回传）都能拿到明文密码。
SECRET_SETTINGS = {"login_password"}


def _connect():
    config.ensure_dirs()
    if db.enabled():
        return db.connect_pg(config.SYSTEM_DB_SCHEMA)
    return db.sqlite_connect(config.API_DB)


def record_library_creators(
    resource_type: str,
    resource_keys: Iterable[str],
    created_by: str,
    created_by_name: str = "",
) -> int:
    """只记录资源首次创建人；后续编辑不会覆盖创建人。"""
    owner = str(created_by or "").strip()
    keys = list(dict.fromkeys(
        str(key or "").strip() for key in resource_keys if str(key or "").strip()
    ))
    if not owner or not keys:
        return 0
    now = int(time.time() * 1000)
    display_name = str(created_by_name or owner).strip() or owner
    with _LOCK, _connect() as conn:
        for key in keys:
            conn.execute(
                "INSERT INTO library_creator("
                "resource_type, resource_key, created_by, created_by_name, "
                "created_at, updated_at"
                ") VALUES (?,?,?,?,?,?) "
                "ON CONFLICT(resource_type, resource_key) DO NOTHING",
                (str(resource_type), key, owner, display_name, now, now),
            )
    return len(keys)


def get_library_creators(resource_type: str) -> dict[str, dict[str, str]]:
    with _LOCK, _connect() as conn:
        rows = conn.execute(
            "SELECT resource_key, created_by, created_by_name "
            "FROM library_creator WHERE resource_type = ?",
            (str(resource_type),),
        ).fetchall()
    return {
        str(row["resource_key"]): {
            "created_by": str(row["created_by"] or ""),
            "created_by_name": str(row["created_by_name"] or ""),
        }
        for row in rows
    }


def remove_library_creator(resource_type: str, resource_key: str) -> None:
    with _LOCK, _connect() as conn:
        conn.execute(
            "DELETE FROM library_creator "
            "WHERE resource_type = ? AND resource_key = ?",
            (str(resource_type), str(resource_key)),
        )


def init_db() -> None:
    if db.enabled():
        with _LOCK, _connect() as conn:
            db_schema.ensure_system_schema(conn)
        legacy_migration.import_api_once()
        with _LOCK, _connect() as conn:
            now = int(time.time() * 1000)
            for k, v in DEFAULT_SETTINGS.items():
                row = conn.execute("SELECT key FROM settings WHERE key = ?", (k,)).fetchone()
                if row is None:
                    conn.execute(
                        "INSERT INTO settings(key, value, updated_at) VALUES (?,?,?)",
                        (k, json.dumps(v, ensure_ascii=False), now),
                    )
        return
    with _LOCK, _connect() as conn:
        conn.executescript(SCHEMA)
        _migrate_flags(conn)
        _migrate_jobs(conn)
        _migrate_flow_steps(conn)
        _migrate_pricing_templates(conn)
        _migrate_ai_features(conn)
        _migrate_user_preferences(conn)
        _migrate_campaign_task_counters(conn)
        _migrate_campaign_metadata(conn)
        _migrate_dsh_sessions(conn)
        _renumber_campaign_task_numbers(conn)
        now = int(time.time() * 1000)
        for k, v in DEFAULT_SETTINGS.items():
            row = conn.execute("SELECT key FROM settings WHERE key = ?", (k,)).fetchone()
            if row is None:
                conn.execute(
                    "INSERT INTO settings(key, value, updated_at) VALUES (?,?,?)",
                    (k, json.dumps(v, ensure_ascii=False), now),
                )


def _migrate_flags(conn: sqlite3.Connection) -> None:
    """老库的 customer_flags 只有 conv_key 一个主键（名单没有任务维度）。

    这里原地升级成 (conv_key, campaign_id)：老数据全部落到 campaign_id=0（= 对全部任务生效），
    语义和升级前一致，不会改变现有行为。
    """
    cols = {r["name"] for r in conn.execute("PRAGMA table_info(customer_flags)").fetchall()}
    if "campaign_id" in cols:
        return
    conn.executescript("""
        ALTER TABLE customer_flags RENAME TO customer_flags_old;
        CREATE TABLE customer_flags (
            conv_key    TEXT NOT NULL,
            campaign_id INTEGER NOT NULL DEFAULT 0,
            conv_name   TEXT,
            list_type   TEXT NOT NULL,
            note        TEXT,
            updated_at  INTEGER,
            PRIMARY KEY (conv_key, campaign_id)
        );
        INSERT INTO customer_flags (conv_key, campaign_id, conv_name, list_type, note, updated_at)
            SELECT conv_key, 0, conv_name, list_type, note, updated_at FROM customer_flags_old;
        DROP TABLE customer_flags_old;
    """)


def _migrate_jobs(conn: sqlite3.Connection) -> None:
    """老库补 jobs.priority；0=新消息，10=人工，20=全自动步骤。"""
    cols = {r["name"] for r in conn.execute("PRAGMA table_info(jobs)").fetchall()}
    if "priority" not in cols:
        conn.execute("ALTER TABLE jobs ADD COLUMN priority INTEGER DEFAULT 10")


def _migrate_flow_steps(conn: sqlite3.Connection) -> None:
    """老库补 flow_steps.result，保存每一步的执行结果，避免历史结果丢失。"""
    cols = {r["name"] for r in conn.execute("PRAGMA table_info(flow_steps)").fetchall()}
    if "result" not in cols:
        conn.execute("ALTER TABLE flow_steps ADD COLUMN result TEXT")


def _migrate_pricing_templates(conn: sqlite3.Connection) -> None:
    """老库补运行节奏与审计字段；不改已有模板业务值。"""
    cols = {r["name"] for r in conn.execute("PRAGMA table_info(pricing_templates)").fetchall()}
    additions = {
        "search_mode": "TEXT NOT NULL DEFAULT 'image_keyword'",
        "max_followups": "INTEGER NOT NULL DEFAULT 5",
        "duration_sec": "INTEGER NOT NULL DEFAULT 0",
        "reply_timeout_sec": "INTEGER NOT NULL DEFAULT 60",
        "created_by": "TEXT DEFAULT ''",
        "updated_by": "TEXT DEFAULT ''",
        "feishu_app_id": "TEXT DEFAULT ''",
        "feishu_chat_id": "TEXT DEFAULT ''",
    }
    for name, definition in additions.items():
        if name not in cols:
            conn.execute(f"ALTER TABLE pricing_templates ADD COLUMN {name} {definition}")
    conn.execute(
        "UPDATE pricing_templates "
        "SET updated_by = COALESCE(NULLIF(created_by, ''), '') "
        "WHERE updated_by IS NULL OR updated_by = ''"
    )


def _migrate_ai_features(conn: sqlite3.Connection) -> None:
    cols = {
        row["name"]
        for row in conn.execute("PRAGMA table_info(notifications)").fetchall()
    }
    if "category" not in cols:
        conn.execute(
            "ALTER TABLE notifications "
            "ADD COLUMN category TEXT NOT NULL DEFAULT 'general'"
        )
    if "hidden_at" not in cols:
        conn.execute(
            "ALTER TABLE notifications ADD COLUMN hidden_at INTEGER"
        )


def _migrate_user_preferences(conn: sqlite3.Connection) -> None:
    """老库补时区；已有账户统一升级为北京时间。"""
    cols = {
        row["name"]
        for row in conn.execute("PRAGMA table_info(user_preferences)").fetchall()
    }
    if "timezone" not in cols:
        conn.execute(
            "ALTER TABLE user_preferences "
            "ADD COLUMN timezone TEXT NOT NULL DEFAULT 'Asia/Shanghai'"
        )


def _migrate_campaign_task_counters(conn: sqlite3.Connection) -> None:
    """旧 SQLite 计数器按 账户+日期 存储，升级为按账户连续编号。"""
    cols = {
        row["name"]
        for row in conn.execute(
            "PRAGMA table_info(campaign_task_counters)"
        ).fetchall()
    }
    if "task_date" not in cols:
        return
    conn.executescript("""
        ALTER TABLE campaign_task_counters
            RENAME TO campaign_task_counters_by_date;
        CREATE TABLE campaign_task_counters (
            account_id TEXT PRIMARY KEY,
            last_seq   INTEGER NOT NULL
        );
        INSERT INTO campaign_task_counters(account_id, last_seq)
            SELECT account_id, MAX(last_seq)
            FROM campaign_task_counters_by_date
            GROUP BY account_id;
        DROP TABLE campaign_task_counters_by_date;
    """)


def _migrate_campaign_metadata(conn: sqlite3.Connection) -> None:
    """老库补创建任务时保存的业务参数模板 ID。"""
    cols = {
        row["name"]
        for row in conn.execute("PRAGMA table_info(campaign_metadata)").fetchall()
    }
    if "template_id" not in cols:
        conn.execute(
            "ALTER TABLE campaign_metadata ADD COLUMN template_id INTEGER"
        )


def _migrate_dsh_sessions(conn: sqlite3.Connection) -> None:
    """老库补 AIS 侧 DSH 会话展示标题。"""
    cols = {
        row["name"]
        for row in conn.execute("PRAGMA table_info(dsh_sessions)").fetchall()
    }
    if "title" not in cols:
        conn.execute(
            "ALTER TABLE dsh_sessions "
            "ADD COLUMN title TEXT NOT NULL DEFAULT ''"
        )


def _renumber_campaign_task_numbers(conn: sqlite3.Connection) -> None:
    """历史任务按账户并按创建时间重新连续编号，消除跨日重复序号。"""
    rows = conn.execute(
        "SELECT m.campaign_id, m.task_no, m.created_at, "
        "COALESCE(a.account_id, ?) AS account_id "
        "FROM campaign_metadata m "
        "LEFT JOIN campaign_accounts a ON a.campaign_id=m.campaign_id "
        "ORDER BY UPPER(COALESCE(a.account_id, ?)), "
        "COALESCE(m.created_at, 0), m.campaign_id",
        (accounts.default_account_id(), accounts.default_account_id()),
    ).fetchall()
    if not rows:
        return
    counters: dict[str, int] = {}
    planned: list[tuple[int, str, str, int]] = []
    for row in rows:
        account_key = str(
            row["account_id"] or accounts.default_account_id()
        ).strip().upper()
        counters[account_key] = counters.get(account_key, 0) + 1
        seq = counters[account_key]
        if seq > 999:
            raise ValueError(f"{account_key} 的任务序号已超出 001~999")
        parts = str(row["task_no"] or "").split("_")
        date_key = (
            parts[2] if len(parts) >= 4 and len(parts[2]) == 8
            else _task_date(row["created_at"])
        )
        task_no = (
            f"A{TASK_NO_VERSION_CODE}_{account_key}_{date_key}_inquiry{seq:03d}"
        )
        planned.append((int(row["campaign_id"]), account_key, task_no, seq))

    # 先写唯一临时值，避免直接改名时与旧序号触发唯一约束。
    for campaign_id, _account_key, _task_no, _seq in planned:
        conn.execute(
            "UPDATE campaign_metadata SET task_no=? WHERE campaign_id=?",
            (f"__renumber__{campaign_id}", campaign_id),
        )
    for campaign_id, account_key, task_no, seq in planned:
        conn.execute(
            "UPDATE campaign_metadata SET task_no=? WHERE campaign_id=?",
            (task_no, campaign_id),
        )
        conn.execute(
            "INSERT INTO campaign_task_counters(account_id, last_seq) "
            "VALUES (?,?) ON CONFLICT(account_id) DO UPDATE SET "
            "last_seq=MAX(campaign_task_counters.last_seq, excluded.last_seq)",
            (account_key, seq),
        )


# --------------------------------------------------------------------------
# 配置
# --------------------------------------------------------------------------
def get_settings() -> dict[str, Any]:
    with _LOCK, _connect() as conn:
        rows = conn.execute("SELECT key, value FROM settings").fetchall()
    out = dict(DEFAULT_SETTINGS)
    for r in rows:
        try:
            out[r["key"]] = json.loads(r["value"])
        except (TypeError, json.JSONDecodeError):
            out[r["key"]] = r["value"]
    return out


def get_setting(key: str, default: Any = None) -> Any:
    return get_settings().get(key, default)


def public_settings() -> dict[str, Any]:
    """给接口/前端看的配置：剔掉 SECRET_SETTINGS 里的敏感项。"""
    return {k: v for k, v in get_settings().items() if k not in SECRET_SETTINGS}


def update_settings(patch: dict[str, Any]) -> dict[str, Any]:
    now = int(time.time() * 1000)
    unknown = [k for k in patch if k not in DEFAULT_SETTINGS]
    if unknown:
        raise ValueError("未知配置项：" + ", ".join(unknown))
    with _LOCK, _connect() as conn:
        for k, v in patch.items():
            conn.execute(
                "INSERT INTO settings(key, value, updated_at) VALUES (?,?,?) "
                "ON CONFLICT(key) DO UPDATE SET value=excluded.value, updated_at=excluded.updated_at",
                (k, json.dumps(v, ensure_ascii=False), now),
            )
    return get_settings()


# --------------------------------------------------------------------------
# 比价配置方案
# --------------------------------------------------------------------------
def _pricing_template_row(row: sqlite3.Row | None) -> dict[str, Any] | None:
    return dict(row) if row else None


def list_pricing_templates() -> list[dict[str, Any]]:
    with _LOCK, _connect() as conn:
        rows = conn.execute(
            "SELECT * FROM pricing_templates ORDER BY updated_at DESC, id DESC"
        ).fetchall()
    return [dict(row) for row in rows]


def get_pricing_template(template_id: int) -> dict[str, Any] | None:
    with _LOCK, _connect() as conn:
        row = conn.execute(
            "SELECT * FROM pricing_templates WHERE id = ?", (int(template_id),)
        ).fetchone()
    return _pricing_template_row(row)


def create_pricing_template(data: dict[str, Any], created_by: str = "") -> dict[str, Any]:
    now = int(time.time() * 1000)
    clean = validate_campaign_params({
        key: data.get(key) for key in CAMPAIGN_PARAM_RULES if key in data
    })
    required = (
        "send_mode", "inquiry_count", "slice_per_round",
        "max_followups", "duration_sec", "reply_timeout_sec",
    )
    missing = [CAMPAIGN_PARAM_LABELS[key] for key in required if key not in clean]
    if missing:
        raise ValueError("缺少必填参数：" + "、".join(missing))
    with _LOCK, _connect() as conn:
        conn.execute("BEGIN IMMEDIATE")
        total_row = conn.execute(
            "SELECT COUNT(*) AS total FROM pricing_templates"
        ).fetchone()
        total = int(total_row["total"])
        if total >= MAX_PRICING_TEMPLATES:
            raise ValueError(f"最多只能保存 {MAX_PRICING_TEMPLATES} 套比价配置方案")
        insert_sql = """
            INSERT INTO pricing_templates(
                name, description, search_mode, send_mode, inquiry_count, slice_per_round,
                expected_price, expected_price_note, max_followups, duration_sec,
                reply_timeout_sec, created_by, updated_by, feishu_app_id,
                feishu_chat_id, created_at, updated_at
            ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
        """
        if db.enabled():
            insert_sql += " RETURNING id"
        try:
            insert_cursor = conn.execute(
                insert_sql,
                (
                    data["name"], data.get("description") or "",
                    data.get("search_mode") or "image_keyword",
                    clean["send_mode"], clean["inquiry_count"], clean["slice_per_round"],
                    clean.get("expected_price"), clean.get("expected_price_note") or "",
                    clean["max_followups"], clean["duration_sec"], clean["reply_timeout_sec"],
                    created_by, created_by, data.get("feishu_app_id") or "",
                    data.get("feishu_chat_id") or "", now, now,
                ),
            )
        except sqlite3.IntegrityError as exc:
            raise ValueError("方案名称已存在") from exc
        if db.enabled():
            created_row = insert_cursor.fetchone()
        else:
            created_row = conn.execute(
                "SELECT last_insert_rowid() AS id"
            ).fetchone()
        template_id = int(created_row["id"])
    return get_pricing_template(template_id)  # type: ignore[return-value]


def update_pricing_template(
    template_id: int,
    data: dict[str, Any],
    updated_by: str | None = None,
) -> dict[str, Any]:
    current = get_pricing_template(template_id)
    if not current:
        raise LookupError("配置方案不存在")
    clean = validate_campaign_params({
        key: data.get(key) for key in CAMPAIGN_PARAM_RULES if key in data
    })
    required = (
        "send_mode", "inquiry_count", "slice_per_round",
        "max_followups", "duration_sec", "reply_timeout_sec",
    )
    missing = [CAMPAIGN_PARAM_LABELS[key] for key in required if key not in clean]
    if missing:
        raise ValueError("缺少必填参数：" + "、".join(missing))
    now = int(time.time() * 1000)
    with _LOCK, _connect() as conn:
        try:
            conn.execute(
                """
                UPDATE pricing_templates SET
                    name=?, description=?, search_mode=?, send_mode=?, inquiry_count=?,
                    slice_per_round=?, expected_price=?, expected_price_note=?,
                    max_followups=?, duration_sec=?, reply_timeout_sec=?,
                    updated_by=?, feishu_app_id=?, feishu_chat_id=?, updated_at=?
                WHERE id=?
                """,
                (
                    data["name"], data.get("description") or "",
                    data.get("search_mode") or "image_keyword",
                    clean["send_mode"], clean["inquiry_count"], clean["slice_per_round"],
                    clean.get("expected_price"), clean.get("expected_price_note") or "",
                    clean["max_followups"], clean["duration_sec"], clean["reply_timeout_sec"],
                    updated_by if updated_by is not None else current.get("updated_by") or current.get("created_by") or "",
                    data.get("feishu_app_id") or "",
                    data.get("feishu_chat_id") or "",
                    now, int(template_id),
                ),
            )
        except sqlite3.IntegrityError as exc:
            raise ValueError("方案名称已存在") from exc
    return get_pricing_template(template_id)  # type: ignore[return-value]


def delete_pricing_template(template_id: int) -> bool:
    with _LOCK, _connect() as conn:
        cur = conn.execute(
            "DELETE FROM pricing_templates WHERE id = ?", (int(template_id),)
        )
        return cur.rowcount > 0


# --------------------------------------------------------------------------
# 飞书应用机器人、群与路由（PostgreSQL 为准；Secret 使用 pgcrypto 加密）
# --------------------------------------------------------------------------
def list_feishu_apps(include_disabled: bool = False) -> list[dict[str, Any]]:
    where = "" if include_disabled else " WHERE enabled=1"
    with _LOCK, _connect() as conn:
        rows = conn.execute(
            f"SELECT app_id,name,enabled,created_at,updated_at FROM feishu_apps"
            f"{where} ORDER BY name,app_id"
        ).fetchall()
    return [{**dict(row), "has_secret": True} for row in rows]


def create_feishu_app(app_id: str, name: str, secret: str) -> dict[str, Any]:
    app_id = str(app_id or "").strip()
    name = str(name or "").strip() or app_id
    secret = str(secret or "")
    if not app_id or not secret:
        raise ValueError("应用 ID 和 Secret 不能为空")
    now = int(time.time() * 1000)
    with _LOCK, _connect() as conn:
        try:
            if db.enabled():
                conn.execute(
                    "INSERT INTO feishu_apps(app_id,name,secret_enc,enabled,created_at,updated_at) "
                    "VALUES (?,?,pgp_sym_encrypt(?,?),1,?,?)",
                    (app_id, name, secret, config.FEISHU_CONFIG_KEY, now, now),
                )
            else:
                encoded = "local:" + base64.b64encode(secret.encode()).decode()
                conn.execute(
                    "INSERT INTO feishu_apps(app_id,name,secret_enc,enabled,created_at,updated_at) "
                    "VALUES (?,?,?,1,?,?)",
                    (app_id, name, encoded, now, now),
                )
        except sqlite3.IntegrityError as exc:
            raise ValueError("飞书应用 ID 已存在") from exc
    return next(x for x in list_feishu_apps(True) if x["app_id"] == app_id)


def update_feishu_app(
    app_id: str,
    *,
    name: str | None = None,
    secret: str | None = None,
    enabled: bool | None = None,
) -> dict[str, Any]:
    now = int(time.time() * 1000)
    with _LOCK, _connect() as conn:
        row = conn.execute(
            "SELECT * FROM feishu_apps WHERE app_id=?", (app_id,)
        ).fetchone()
        if not row:
            raise LookupError("飞书应用不存在")
        conn.execute(
            "UPDATE feishu_apps SET name=?, enabled=?, updated_at=? WHERE app_id=?",
            (
                str(name).strip() if name is not None else row["name"],
                int(enabled) if enabled is not None else int(row["enabled"]),
                now, app_id,
            ),
        )
        if secret is not None:
            if db.enabled():
                conn.execute(
                    "UPDATE feishu_apps SET secret_enc=pgp_sym_encrypt(?,?) "
                    "WHERE app_id=?",
                    (str(secret), config.FEISHU_CONFIG_KEY, app_id),
                )
            else:
                conn.execute(
                    "UPDATE feishu_apps SET secret_enc=? WHERE app_id=?",
                    ("local:" + base64.b64encode(str(secret).encode()).decode(), app_id),
                )
    return next(x for x in list_feishu_apps(True) if x["app_id"] == app_id)


def delete_feishu_app(app_id: str) -> bool:
    with _LOCK, _connect() as conn:
        cur = conn.execute("DELETE FROM feishu_apps WHERE app_id=?", (app_id,))
        return bool(cur.rowcount)


def get_feishu_app_credentials(app_id: str = "") -> dict[str, str] | None:
    with _LOCK, _connect() as conn:
        if not app_id:
            row = conn.execute(
                "SELECT * FROM feishu_apps WHERE enabled=1 ORDER BY updated_at DESC LIMIT 1"
            ).fetchone()
        else:
            row = conn.execute(
                "SELECT * FROM feishu_apps WHERE app_id=? AND enabled=1", (app_id,)
            ).fetchone()
        if not row:
            return None
        if db.enabled():
            secret_row = conn.execute(
                "SELECT pgp_sym_decrypt(secret_enc,?) AS secret FROM feishu_apps "
                "WHERE app_id=?",
                (config.FEISHU_CONFIG_KEY, row["app_id"]),
            ).fetchone()
            secret = str(secret_row["secret"] or "") if secret_row else ""
        else:
            raw = str(row["secret_enc"] or "")
            secret = base64.b64decode(raw[6:]).decode() if raw.startswith("local:") else raw
    return {"app_id": str(row["app_id"]), "app_secret": secret}


def list_feishu_groups(include_disabled: bool = False) -> list[dict[str, Any]]:
    where = "" if include_disabled else " WHERE enabled=1"
    with _LOCK, _connect() as conn:
        rows = conn.execute(
            f"SELECT * FROM feishu_groups{where} ORDER BY name,chat_id"
        ).fetchall()
    return [dict(row) for row in rows]


def upsert_feishu_group(
    chat_id: str,
    name: str,
    description: str = "",
    enabled: bool = True,
) -> dict[str, Any]:
    chat_id = str(chat_id or "").strip()
    if not chat_id:
        raise ValueError("群 ID 不能为空")
    now = int(time.time() * 1000)
    with _LOCK, _connect() as conn:
        conn.execute(
            "INSERT INTO feishu_groups(chat_id,name,description,enabled,created_at,updated_at) "
            "VALUES (?,?,?,?,?,?) ON CONFLICT(chat_id) DO UPDATE SET "
            "name=excluded.name, description=excluded.description, "
            "enabled=excluded.enabled, updated_at=excluded.updated_at",
            (chat_id, str(name or "").strip() or chat_id, description or "",
             int(enabled), now, now),
        )
    return next(x for x in list_feishu_groups(True) if x["chat_id"] == chat_id)


def delete_feishu_group(chat_id: str) -> bool:
    with _LOCK, _connect() as conn:
        cur = conn.execute("DELETE FROM feishu_groups WHERE chat_id=?", (chat_id,))
        return bool(cur.rowcount)


def get_feishu_config() -> dict[str, Any]:
    with _LOCK, _connect() as conn:
        row = conn.execute("SELECT * FROM feishu_config WHERE id=1").fetchone()
    if not row:
        return {
            "default_chat_id": "",
            "alert_chat_ids": [],
            "group_whitelist": [],
            "receive_id_type": "chat_id",
        }
    out = dict(row)
    for key in ("alert_chat_ids", "group_whitelist"):
        try:
            value = json.loads(out.get(key) or "[]")
        except (TypeError, json.JSONDecodeError):
            value = []
        out[key] = value if isinstance(value, list) else []
    return out


def update_feishu_config(data: dict[str, Any]) -> dict[str, Any]:
    current = get_feishu_config()
    receive_type = str(
        data.get("receive_id_type") or current.get("receive_id_type") or "chat_id"
    ).strip()
    if receive_type not in ("chat_id", "open_id", "user_id", "union_id"):
        raise ValueError("接收 ID 类型非法")
    values = {
        "default_chat_id": str(data.get("default_chat_id", current.get("default_chat_id")) or ""),
        "alert_chat_ids": json.dumps(data.get("alert_chat_ids", current.get("alert_chat_ids", [])), ensure_ascii=False),
        "group_whitelist": json.dumps(data.get("group_whitelist", current.get("group_whitelist", [])), ensure_ascii=False),
        "receive_id_type": receive_type,
    }
    now = int(time.time() * 1000)
    with _LOCK, _connect() as conn:
        conn.execute(
            "INSERT INTO feishu_config(id,default_chat_id,alert_chat_ids,group_whitelist,"
            "receive_id_type,updated_at) VALUES (1,?,?,?,?,?) "
            "ON CONFLICT(id) DO UPDATE SET default_chat_id=excluded.default_chat_id, "
            "alert_chat_ids=excluded.alert_chat_ids, group_whitelist=excluded.group_whitelist, "
            "receive_id_type=excluded.receive_id_type, updated_at=excluded.updated_at",
            (values["default_chat_id"], values["alert_chat_ids"],
             values["group_whitelist"], receive_type, now),
        )
    return get_feishu_config()


def set_campaign_feishu(campaign_id: int, app_id: str, chat_id: str) -> dict[str, Any]:
    now = int(time.time() * 1000)
    with _LOCK, _connect() as conn:
        conn.execute(
            "INSERT INTO campaign_feishu_settings(campaign_id,feishu_app_id,"
            "feishu_chat_id,updated_at) VALUES (?,?,?,?) "
            "ON CONFLICT(campaign_id) DO UPDATE SET feishu_app_id=excluded.feishu_app_id, "
            "feishu_chat_id=excluded.feishu_chat_id, updated_at=excluded.updated_at",
            (int(campaign_id), str(app_id or ""), str(chat_id or ""), now),
        )
    return get_campaign_feishu(campaign_id)


def get_campaign_feishu(campaign_id: int) -> dict[str, Any]:
    with _LOCK, _connect() as conn:
        row = conn.execute(
            "SELECT * FROM campaign_feishu_settings WHERE campaign_id=?",
            (int(campaign_id),),
        ).fetchone()
    return dict(row) if row else {"feishu_app_id": "", "feishu_chat_id": ""}


def seed_feishu_from_env() -> None:
    """首次升级时把 .env 中的非敏感路由和 Secret 安全写入 PostgreSQL。"""
    if list_feishu_apps(True):
        return
    if config.FEISHU_APP_ID and config.FEISHU_APP_SECRET:
        try:
            create_feishu_app(
                config.FEISHU_APP_ID,
                "默认应用机器人",
                config.FEISHU_APP_SECRET,
            )
        except ValueError:
            pass
    if config.FEISHU_CHAT_ID:
        upsert_feishu_group(config.FEISHU_CHAT_ID, "默认群")
    update_feishu_config({
        "default_chat_id": config.FEISHU_CHAT_ID,
        "alert_chat_ids": [config.FEISHU_ALERT_CHAT_ID] if config.FEISHU_ALERT_CHAT_ID else [],
        "group_whitelist": [x.strip() for x in config.FEISHU_GROUP_WHITELIST.split(",") if x.strip()],
        "receive_id_type": config.FEISHU_RECEIVE_ID_TYPE,
    })


AI_ROUTE_KEYS = (
    "campaign_preflight",
    "product_screen",
    "quote_stage1",
    "quote_stage1_evidence_repair",
    "quote_stage2",
    "quote_stage2_evidence_repair",
    "compose_reply",
    "session_compact",
)


def _encrypt_ai_secret(secret: str) -> str | None:
    if not secret:
        return None
    return "local:" + base64.b64encode(secret.encode()).decode()


def _decode_ai_secret(raw: Any) -> str:
    if raw is None:
        return ""
    value = str(raw)
    if value.startswith("local:"):
        try:
            return base64.b64decode(value[6:]).decode()
        except (ValueError, UnicodeDecodeError):
            return ""
    return value


def _ai_provider_row(row: Any) -> dict[str, Any]:
    data = dict(row)
    data["has_api_key"] = data.pop("api_key_enc", None) is not None
    data.pop("config_json", None)
    return data


def _ai_model_row(row: Any) -> dict[str, Any]:
    data = dict(row)
    for key in ("supports_vision", "supports_json", "enabled", "is_default"):
        data[key] = bool(data.get(key))
    try:
        data["config"] = json.loads(data.get("config_json") or "{}")
    except (TypeError, json.JSONDecodeError):
        data["config"] = {}
    return data


def list_ai_providers(include_disabled: bool = True) -> list[dict[str, Any]]:
    where = "" if include_disabled else " WHERE enabled=1"
    with _LOCK, _connect() as conn:
        rows = conn.execute(
            "SELECT provider_id,name,protocol,base_url,api_key_enc,enabled,"
            f"config_json,created_at,updated_at FROM ai_providers{where} "
            "ORDER BY name,provider_id"
        ).fetchall()
    return [_ai_provider_row(row) for row in rows]


def get_ai_provider(provider_id: str) -> dict[str, Any] | None:
    with _LOCK, _connect() as conn:
        row = conn.execute(
            "SELECT provider_id,name,protocol,base_url,api_key_enc,enabled,"
            "config_json,created_at,updated_at FROM ai_providers WHERE provider_id=?",
            (str(provider_id),),
        ).fetchone()
    return _ai_provider_row(row) if row else None


def get_ai_provider_credentials(provider_id: str) -> dict[str, Any] | None:
    with _LOCK, _connect() as conn:
        row = conn.execute(
            "SELECT * FROM ai_providers WHERE provider_id=? AND enabled=1",
            (str(provider_id),),
        ).fetchone()
        if not row:
            return None
        if db.enabled():
            secret_row = conn.execute(
                "SELECT pgp_sym_decrypt(api_key_enc,?) AS api_key "
                "FROM ai_providers WHERE provider_id=?",
                (config.AI_CONFIG_KEY, str(provider_id)),
            ).fetchone()
            secret = str(secret_row["api_key"] or "") if secret_row else ""
        else:
            secret = _decode_ai_secret(row["api_key_enc"])
    return {**dict(row), "api_key": secret}


def upsert_ai_provider(
    provider_id: str,
    name: str,
    base_url: str,
    *,
    api_key: str | None = None,
    protocol: str = "openai_compatible",
    enabled: bool = True,
    extra: dict[str, Any] | None = None,
) -> dict[str, Any]:
    provider_id = str(provider_id or "").strip()
    name = str(name or "").strip() or provider_id
    base_url = str(base_url or "").strip().rstrip("/")
    if not provider_id or not base_url:
        raise ValueError("厂商和服务地址不能为空")
    now = int(time.time() * 1000)
    extra_json = json.dumps(extra or {}, ensure_ascii=False)
    with _LOCK, _connect() as conn:
        existing = conn.execute(
            "SELECT * FROM ai_providers WHERE provider_id=?", (provider_id,)
        ).fetchone()
        if existing is None:
            if db.enabled():
                conn.execute(
                    "INSERT INTO ai_providers(provider_id,name,protocol,base_url,"
                    "api_key_enc,enabled,config_json,created_at,updated_at) "
                    "VALUES (?,?,?,?,CASE WHEN ?='' THEN NULL ELSE "
                    "pgp_sym_encrypt(?,?) END,?,?,?,?)",
                    (
                        provider_id, name, protocol, base_url,
                        str(api_key or ""), str(api_key or ""), config.AI_CONFIG_KEY,
                        int(enabled), extra_json, now, now,
                    ),
                )
            else:
                conn.execute(
                    "INSERT INTO ai_providers(provider_id,name,protocol,base_url,"
                    "api_key_enc,enabled,config_json,created_at,updated_at) "
                    "VALUES (?,?,?,?,?,?,?,?,?)",
                    (
                        provider_id, name, protocol, base_url,
                        _encrypt_ai_secret(str(api_key or "")),
                        int(enabled), extra_json, now, now,
                    ),
                )
        else:
            conn.execute(
                "UPDATE ai_providers SET name=?, protocol=?, base_url=?, enabled=?, "
                "config_json=?, updated_at=? WHERE provider_id=?",
                (name, protocol, base_url, int(enabled), extra_json, now, provider_id),
            )
            if api_key:
                if db.enabled():
                    conn.execute(
                        "UPDATE ai_providers SET api_key_enc=pgp_sym_encrypt(?,?), "
                        "updated_at=? WHERE provider_id=?",
                        (str(api_key), config.AI_CONFIG_KEY, now, provider_id),
                    )
                else:
                    conn.execute(
                        "UPDATE ai_providers SET api_key_enc=?, updated_at=? "
                        "WHERE provider_id=?",
                        (_encrypt_ai_secret(str(api_key)), now, provider_id),
                    )
    return get_ai_provider(provider_id)  # type: ignore[return-value]


def list_ai_models(include_disabled: bool = True) -> list[dict[str, Any]]:
    where = "" if include_disabled else " WHERE m.enabled=1 AND p.enabled=1"
    with _LOCK, _connect() as conn:
        rows = conn.execute(
            "SELECT m.*, p.name AS provider_name, p.base_url, p.protocol "
            "FROM ai_models m JOIN ai_providers p ON p.provider_id=m.provider_id"
            f"{where} ORDER BY m.is_default DESC, p.name, m.display_name, m.id"
        ).fetchall()
    return [_ai_model_row(row) for row in rows]


def get_ai_model(model_id: int) -> dict[str, Any] | None:
    with _LOCK, _connect() as conn:
        row = conn.execute(
            "SELECT m.*, p.name AS provider_name, p.base_url, p.protocol "
            "FROM ai_models m JOIN ai_providers p ON p.provider_id=m.provider_id "
            "WHERE m.id=?",
            (int(model_id),),
        ).fetchone()
    return _ai_model_row(row) if row else None


def get_default_ai_model() -> dict[str, Any] | None:
    with _LOCK, _connect() as conn:
        row = conn.execute(
            "SELECT m.*, p.name AS provider_name, p.base_url, p.protocol "
            "FROM ai_models m JOIN ai_providers p ON p.provider_id=m.provider_id "
            "WHERE m.is_default=1 AND m.enabled=1 AND p.enabled=1 LIMIT 1"
        ).fetchone()
    return _ai_model_row(row) if row else None


def resolve_ai_model(route_key: str = "") -> dict[str, Any] | None:
    with _LOCK, _connect() as conn:
        if route_key:
            row = conn.execute(
                "SELECT m.*, p.name AS provider_name, p.base_url, p.protocol "
                "FROM ai_model_routes r "
                "JOIN ai_models m ON m.id=r.model_id "
                "JOIN ai_providers p ON p.provider_id=m.provider_id "
                "WHERE r.route_key=? AND m.enabled=1 AND p.enabled=1",
                (str(route_key),),
            ).fetchone()
            if row:
                return _ai_model_row(row)
    return get_default_ai_model()


def create_ai_model(data: dict[str, Any]) -> dict[str, Any]:
    now = int(time.time() * 1000)
    provider_id = str(data.get("provider_id") or "").strip()
    model_key = str(data.get("model_key") or "").strip()
    display_name = str(data.get("display_name") or "").strip() or model_key
    if not provider_id or not model_key:
        raise ValueError("厂商和模型标识不能为空")
    with _LOCK, _connect() as conn:
        provider = conn.execute(
            "SELECT 1 FROM ai_providers WHERE provider_id=?", (provider_id,)
        ).fetchone()
        if not provider:
            raise ValueError("厂商不存在")
        has_default = conn.execute(
            "SELECT 1 FROM ai_models WHERE is_default=1 LIMIT 1"
        ).fetchone()
        try:
            conn.execute(
                "INSERT INTO ai_models(provider_id,model_key,display_name,"
                "context_window,max_output_tokens,supports_vision,supports_json,"
                "input_price,output_price,currency,enabled,is_default,config_json,"
                "created_at,updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (
                    provider_id, model_key, display_name,
                    data.get("context_window"),
                    int(data.get("max_output_tokens") or 4096),
                    int(bool(data.get("supports_vision"))),
                    int(bool(data.get("supports_json", True))),
                    data.get("input_price"), data.get("output_price"),
                    str(data.get("currency") or "CNY"),
                    int(bool(data.get("enabled", True))), 0,
                    json.dumps(data.get("config") or {}, ensure_ascii=False),
                    now, now,
                ),
            )
        except sqlite3.IntegrityError as exc:
            raise ValueError("同一厂商下模型标识已存在") from exc
        row = conn.execute(
            "SELECT last_insert_rowid() AS id"
        ).fetchone()
        model_id = int(row["id"])
        if data.get("is_default") or not has_default:
            conn.execute(
                "UPDATE ai_models SET is_default=0 WHERE is_default=1 AND id<>?",
                (model_id,),
            )
            conn.execute(
                "UPDATE ai_models SET is_default=1, enabled=1 WHERE id=?",
                (model_id,),
            )
    return get_ai_model(model_id)  # type: ignore[return-value]


def update_ai_model(model_id: int, data: dict[str, Any]) -> dict[str, Any]:
    current = get_ai_model(model_id)
    if not current:
        raise LookupError("模型不存在")
    now = int(time.time() * 1000)
    with _LOCK, _connect() as conn:
        try:
            conn.execute(
                "UPDATE ai_models SET provider_id=?, model_key=?, display_name=?, "
                "context_window=?, max_output_tokens=?, supports_vision=?, "
                "supports_json=?, input_price=?, output_price=?, currency=?, "
                "enabled=?, config_json=?, updated_at=? WHERE id=?",
                (
                    str(data.get("provider_id") or current["provider_id"]),
                    str(data.get("model_key") or current["model_key"]),
                    str(data.get("display_name") or current["display_name"]),
                    data.get("context_window", current.get("context_window")),
                    int(data.get("max_output_tokens") or current["max_output_tokens"]),
                    int(bool(data.get("supports_vision", current["supports_vision"]))),
                    int(bool(data.get("supports_json", current["supports_json"]))),
                    data.get("input_price", current.get("input_price")),
                    data.get("output_price", current.get("output_price")),
                    str(data.get("currency") or current["currency"]),
                    int(bool(data.get("enabled", current["enabled"]))),
                    json.dumps(
                        data.get("config") if "config" in data else current.get("config") or {},
                        ensure_ascii=False,
                    ),
                    now, int(model_id),
                ),
            )
        except sqlite3.IntegrityError as exc:
            raise ValueError("同一厂商下模型标识已存在") from exc
        if data.get("is_default"):
            conn.execute(
                "UPDATE ai_models SET is_default=0 WHERE is_default=1 AND id<>?",
                (int(model_id),),
            )
            conn.execute(
                "UPDATE ai_models SET is_default=1, enabled=1 WHERE id=?",
                (int(model_id),),
            )
    return get_ai_model(model_id)  # type: ignore[return-value]


def set_ai_default_model(model_id: int) -> None:
    with _LOCK, _connect() as conn:
        conn.execute(
            "UPDATE ai_models SET is_default=0 WHERE is_default=1 AND id<>?",
            (int(model_id),),
        )
        cur = conn.execute(
            "UPDATE ai_models SET is_default=1, enabled=1 WHERE id=?",
            (int(model_id),),
        )
    if not cur.rowcount:
        raise LookupError("模型不存在")


def delete_ai_model(model_id: int) -> bool:
    current = get_ai_model(model_id)
    if not current:
        return False
    if current.get("is_default"):
        raise ValueError("默认模型不能直接删除，请先设置其他默认模型")
    if db.enabled():
        with db.connect_pg(config.BUSINESS_DB_SCHEMA) as business:
            if business.execute(
                "SELECT 1 FROM ai_calls WHERE model_config_id=? LIMIT 1",
                (int(model_id),),
            ).fetchone():
                raise ValueError("模型已有历史调用记录，只能停用，不能删除")
    with _LOCK, _connect() as conn:
        if conn.execute(
            "SELECT 1 FROM ai_model_routes WHERE model_id=? LIMIT 1",
            (int(model_id),),
        ).fetchone():
            raise ValueError("模型仍被场景路由使用，请先调整路由")
        cur = conn.execute("DELETE FROM ai_models WHERE id=?", (int(model_id),))
    return cur.rowcount > 0


def get_ai_model_routes() -> dict[str, int | None]:
    with _LOCK, _connect() as conn:
        rows = conn.execute("SELECT route_key,model_id FROM ai_model_routes").fetchall()
    return {str(row["route_key"]): row["model_id"] for row in rows}


def update_ai_model_routes(routes: dict[str, int | None]) -> dict[str, int | None]:
    now = int(time.time() * 1000)
    with _LOCK, _connect() as conn:
        for key, value in routes.items():
            if key not in AI_ROUTE_KEYS:
                raise ValueError(f"未知模型路由：{key}")
            if value is not None and not conn.execute(
                "SELECT 1 FROM ai_models WHERE id=?", (int(value),)
            ).fetchone():
                raise ValueError(f"路由 {key} 指定的模型不存在")
            conn.execute(
                "INSERT INTO ai_model_routes(route_key,model_id,updated_at) "
                "VALUES (?,?,?) ON CONFLICT(route_key) DO UPDATE SET "
                "model_id=excluded.model_id, updated_at=excluded.updated_at",
                (key, int(value) if value is not None else None, now),
            )
    return get_ai_model_routes()


def _legacy_ai_secret() -> str:
    if config.DEEPSEEK_API_KEY:
        return config.DEEPSEEK_API_KEY
    config_file = config.QIANNIU_DIR / "ai-config.json"
    try:
        data = json.loads(config_file.read_text(encoding="utf-8"))
        if data.get("apiKey"):
            return str(data["apiKey"])
    except (OSError, json.JSONDecodeError):
        pass
    codex_config = Path.home() / ".codex" / "config.toml"
    try:
        match = re.search(
            r'experimental_bearer_token\s*=\s*"([^"]+)"',
            codex_config.read_text(encoding="utf-8"),
        )
        if match:
            return match.group(1)
    except OSError:
        pass
    return ""


def seed_ai_from_env() -> None:
    """首次升级时把当前 DeepSeek 配置安全迁入 PostgreSQL。"""
    secret = _legacy_ai_secret()
    provider = get_ai_provider("deepseek")
    if not provider:
        upsert_ai_provider(
            "deepseek",
            "DeepSeek",
            config.DEEPSEEK_BASE_URL,
            api_key=secret,
        )
    elif secret and not provider.get("has_api_key"):
        upsert_ai_provider(
            "deepseek",
            str(provider["name"]),
            str(provider["base_url"]),
            api_key=secret,
        )
    models = list_ai_models(True)
    deepseek = next(
        (
            item for item in models
            if item["provider_id"] == "deepseek"
            and item["model_key"] == config.DEEPSEEK_MODEL
        ),
        None,
    )
    if not deepseek:
        deepseek = create_ai_model({
            "provider_id": "deepseek",
            "model_key": config.DEEPSEEK_MODEL,
            "display_name": config.DEEPSEEK_MODEL,
            "context_window": 64000,
            "max_output_tokens": 4096,
            "supports_vision": True,
            "supports_json": True,
            "currency": "CNY",
            "enabled": True,
            "is_default": not bool(models),
        })
    if not get_default_ai_model():
        set_ai_default_model(int(deepseek["id"]))
    existing_routes = get_ai_model_routes()
    missing_routes = {
        key: None for key in AI_ROUTE_KEYS if key not in existing_routes
    }
    if missing_routes:
        update_ai_model_routes(missing_routes)


def get_user_preferences(username: str, user_id: int | None = None) -> dict[str, Any]:
    username = str(username or "").strip()
    if not username:
        raise ValueError("缺少门户账户")
    with _LOCK, _connect() as conn:
        row = conn.execute(
            "SELECT * FROM user_preferences WHERE username=?", (username,)
        ).fetchone()
        if not row:
            now = int(time.time() * 1000)
            conn.execute(
                "INSERT INTO user_preferences(username,user_id,theme,language,"
                "timezone,task_notifications,recent_event_notifications,updated_at) "
                "VALUES (?,?,?,?,?,?,?,?)",
                (username, user_id, "system", "system", "Asia/Shanghai", 1, 1, now),
            )
            row = conn.execute(
                "SELECT * FROM user_preferences WHERE username=?", (username,)
            ).fetchone()
    data = dict(row)
    data.pop("username", None)
    for key in ("task_notifications", "recent_event_notifications"):
        data[key] = bool(data.get(key))
    return data


def update_user_preferences(
    username: str,
    user_id: int | None,
    patch: dict[str, Any],
) -> dict[str, Any]:
    current = get_user_preferences(username, user_id)
    theme = str(patch.get("theme", current["theme"]) or "system")
    language = str(patch.get("language", current["language"]) or "system")
    timezone_name = str(
        patch.get("timezone", current.get("timezone")) or "Asia/Shanghai"
    )
    if theme not in {"system", "light", "dark"}:
        raise ValueError("主题只能是 system/light/dark")
    if language not in {"system", "zh-CN", "en-US", "ja-JP"}:
        raise ValueError("语言不受支持")
    if timezone_name not in {
        "Asia/Shanghai",
        "America/New_York",
        "America/Chicago",
        "America/Denver",
        "America/Los_Angeles",
        "America/Santiago",
        "UTC",
        "Europe/London",
        "Asia/Tokyo",
    }:
        raise ValueError("时区不受支持")
    now = int(time.time() * 1000)
    with _LOCK, _connect() as conn:
        conn.execute(
            "UPDATE user_preferences SET user_id=?,theme=?,language=?,timezone=?,"
            "task_notifications=?,recent_event_notifications=?,updated_at=? "
            "WHERE username=?",
            (
                user_id,
                theme,
                language,
                timezone_name,
                int(bool(patch.get("task_notifications", current["task_notifications"]))),
                int(bool(patch.get(
                    "recent_event_notifications",
                    current["recent_event_notifications"],
                ))),
                now,
                str(username),
            ),
        )
    return get_user_preferences(username, user_id)


def get_guards() -> dict[str, Any]:
    """把配置翻译成 runAutoReply / guardCheck 认识的形式。"""
    s = get_settings()
    start, end = s.get("quiet_hours_start"), s.get("quiet_hours_end")
    quiet = [int(start), int(end)] if start is not None and end is not None else None
    return {
        "minIntervalMs": int(s.get("min_interval_ms") or 0),
        "maxPerHour": int(s.get("max_per_hour") or 30),
        "quietHours": quiet,
    }


# --------------------------------------------------------------------------
# 客户名单 / 终止追踪
# --------------------------------------------------------------------------
def list_flags(list_type: str | None = None, campaign_id: int | None = None) -> list[dict]:
    """名单列表。

    campaign_id=None  → 全部（含各任务维度的行，给客户管理页"全部"视图用）
    campaign_id=0     → 只有全局（所有任务）名单
    campaign_id=N     → 全局名单 + 该任务专属名单（任务维度覆盖全局，见 flags_map）
    """
    sql = "SELECT * FROM customer_flags"
    args: list[Any] = []
    where: list[str] = []
    if list_type:
        where.append("list_type = ?")
        args.append(list_type)
    if campaign_id is not None:
        where.append("(campaign_id = 0 OR campaign_id = ?)")
        args.append(int(campaign_id))
    if where:
        sql += " WHERE " + " AND ".join(where)
    sql += " ORDER BY campaign_id, updated_at DESC"
    with _LOCK, _connect() as conn:
        return [dict(r) for r in conn.execute(sql, args).fetchall()]


def set_flag(conv_key: str, list_type: str, conv_name: str = "", note: str = "",
             campaign_id: int = 0) -> dict:
    """写名单。campaign_id=0 表示"全部（所有任务）"，>0 表示只针对该任务。"""
    if list_type not in ("whitelist", "blacklist", "dropped"):
        raise ValueError("list_type 只能是 whitelist / blacklist / dropped")
    camp = int(campaign_id or 0)
    now = int(time.time() * 1000)
    with _LOCK, _connect() as conn:
        conn.execute(
            "INSERT INTO customer_flags(conv_key, campaign_id, conv_name, list_type, note, updated_at) "
            "VALUES (?,?,?,?,?,?) "
            "ON CONFLICT(conv_key, campaign_id) DO UPDATE SET conv_name=excluded.conv_name, "
            "list_type=excluded.list_type, note=excluded.note, updated_at=excluded.updated_at",
            (conv_key, camp, conv_name, list_type, note, now),
        )
        row = conn.execute(
            "SELECT * FROM customer_flags WHERE conv_key = ? AND campaign_id = ?",
            (conv_key, camp),
        ).fetchone()
    return dict(row)


def delete_flag(conv_key: str, campaign_id: int = 0) -> bool:
    with _LOCK, _connect() as conn:
        cur = conn.execute(
            "DELETE FROM customer_flags WHERE conv_key = ? AND campaign_id = ?",
            (conv_key, int(campaign_id or 0)),
        )
        return cur.rowcount > 0


def flags_map(campaign_id: int | None = 0) -> dict[str, dict]:
    """按会话取"生效的"名单标记。

    campaign_id 给具体任务时：该任务的专属名单覆盖全局名单（任务能"翻案"全局）；
    None / 0 表示"只看全局"，保持老行为。
    """
    rows = list_flags(campaign_id=int(campaign_id or 0))
    out: dict[str, dict] = {}
    for f in rows:
        prev = out.get(f["conv_key"])
        # 任务专属（campaign_id>0）优先；同维度按更新时间取最新
        if prev is None or int(f["campaign_id"]) > int(prev["campaign_id"]):
            out[f["conv_key"]] = f
    return out


def allowed_conv_keys(all_keys: Iterable[str], campaign_id: int | None = 0) -> list[str]:
    """按白名单/黑名单/放弃名单过滤出「允许继续追踪」的会话（支持任务维度）。"""
    flags = flags_map(campaign_id)
    white = {k for k, v in flags.items() if v["list_type"] == "whitelist"}
    blocked = {k for k, v in flags.items() if v["list_type"] in ("blacklist", "dropped")}
    out = []
    for k in all_keys:
        if k in blocked:
            continue
        if white and k not in white:
            continue
        out.append(k)
    return out


# --------------------------------------------------------------------------
# 任务（作业）
# --------------------------------------------------------------------------
def create_job(job_type: str, payload: dict | None = None, created_by: str = "",
               priority: int = 10, account_id: str = "") -> dict:
    job_id = "j_" + uuid.uuid4().hex[:12]
    now = int(time.time() * 1000)
    resolved_account = str(
        account_id or (payload or {}).get("_accountId") or "no1"
    ).strip()
    with _LOCK, _connect() as conn:
        conn.execute(
            "INSERT INTO jobs(id, type, payload, status, progress, created_by, "
            "priority, created_at, account_id) VALUES (?,?,?,?,?,?,?,?,?)",
            (job_id, job_type, json.dumps(payload or {}, ensure_ascii=False), "queued",
             json.dumps({"step": 0, "text": "已入队"}, ensure_ascii=False), created_by,
             int(priority), now, resolved_account),
        )
    return get_job(job_id)  # type: ignore[return-value]


def update_job(job_id: str, **fields: Any) -> None:
    if not fields:
        return
    cols, vals = [], []
    for k, v in fields.items():
        cols.append(f"{k} = ?")
        vals.append(json.dumps(v, ensure_ascii=False) if k in ("payload", "progress", "result") else v)
    vals.append(job_id)
    with _LOCK, _connect() as conn:
        conn.execute(f"UPDATE jobs SET {', '.join(cols)} WHERE id = ?", vals)


def _job_row(row: sqlite3.Row) -> dict:
    d = dict(row)
    for k in ("payload", "progress", "result"):
        if d.get(k):
            try:
                d[k] = json.loads(d[k])
            except (AttributeError, TypeError, json.JSONDecodeError):
                pass
    return d


def get_job(job_id: str) -> dict | None:
    with _LOCK, _connect() as conn:
        row = conn.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
    return _job_row(row) if row else None


def claim_next_job(
    account_id: str,
    worker_id: str,
    lease_sec: float = 180,
) -> dict | None:
    """跨进程原子领取账户下一条 queued 作业。"""
    now = int(time.time() * 1000)
    until = now + max(30, int(lease_sec * 1000))
    with _LOCK, _connect() as conn:
        conn.execute(
            "UPDATE jobs SET status='failed', error='作业执行租约过期，已释放', "
            "finished_at=?, claimed_by=NULL, claimed_at=NULL, lease_until=NULL "
            "WHERE account_id=? AND status='running' "
            "AND lease_until IS NOT NULL AND lease_until<=?",
            (now, account_id, now),
        )
        suffix = " FOR UPDATE SKIP LOCKED" if db.enabled() else ""
        row = conn.execute(
            "SELECT id FROM jobs WHERE account_id=? AND status='queued' "
            "AND NOT EXISTS (SELECT 1 FROM jobs r WHERE r.account_id=? "
            "AND r.status='running' AND r.lease_until>?) "
            "ORDER BY priority ASC, created_at ASC LIMIT 1"
            + suffix,
            (account_id, account_id, now),
        ).fetchone()
        if not row:
            return None
        job_id = str(row["id"])
        try:
            cursor = conn.execute(
                "UPDATE jobs SET status='running', claimed_by=?, claimed_at=?, "
                "lease_until=?, started_at=COALESCE(started_at,?) "
                "WHERE id=? AND status='queued'",
                (worker_id, now, until, now, job_id),
            )
        except sqlite3.IntegrityError:
            return None
        if int(cursor.rowcount or 0) != 1:
            return None
    return get_job(job_id)


def renew_job_claim(
    job_id: str,
    worker_id: str,
    lease_sec: float = 180,
) -> bool:
    now = int(time.time() * 1000)
    until = now + max(30, int(lease_sec * 1000))
    with _LOCK, _connect() as conn:
        cursor = conn.execute(
            "UPDATE jobs SET lease_until=? WHERE id=? AND status='running' "
            "AND claimed_by=?",
            (until, job_id, worker_id),
        )
        return int(cursor.rowcount or 0) == 1


def release_job_claim(
    job_id: str,
    worker_id: str,
    status: str | None = None,
) -> None:
    with _LOCK, _connect() as conn:
        if status:
            now = int(time.time() * 1000)
            conn.execute(
                "UPDATE jobs SET status=?, claimed_by=NULL, claimed_at=NULL, "
                "lease_until=NULL, finished_at=? WHERE id=? AND claimed_by=?",
                (status, now, job_id, worker_id),
            )
        else:
            conn.execute(
                "UPDATE jobs SET claimed_by=NULL, claimed_at=NULL, lease_until=NULL "
                "WHERE id=? AND claimed_by=?",
                (job_id, worker_id),
            )


def queued_job_count(account_id: str) -> int:
    with _LOCK, _connect() as conn:
        row = conn.execute(
            "SELECT COUNT(*) AS n FROM jobs WHERE account_id=? AND status='queued'",
            (account_id,),
        ).fetchone()
    return int(row["n"] if row else 0)


_JOB_SUMMARY_COLUMNS = (
    "id", "type", "status", "progress", "error", "created_by",
    "created_at", "started_at", "finished_at", "priority", "account_id",
    "claimed_by", "claimed_at", "lease_until",
)


def list_jobs(
    limit: int = 50,
    status: str | None = None,
    *,
    summary: bool = False,
) -> list[dict]:
    """列出作业。

    ``summary=True`` 用于前端列表：只读取展示所需字段，不把体积可能达到
    数十 KB 的 payload/result 带入每次轮询。完整内容走单作业详情接口。
    """
    select_sql = ", ".join(_JOB_SUMMARY_COLUMNS) if summary else "*"
    sql = f"SELECT {select_sql} FROM jobs"
    args: list[Any] = []
    if status:
        sql += " WHERE status = ?"
        args.append(status)
    sql += " ORDER BY created_at DESC LIMIT ?"
    args.append(int(limit))
    with _LOCK, _connect() as conn:
        return [_job_row(r) for r in conn.execute(sql, args).fetchall()]


def latest_job_by_type(job_type: str, account_id: str = "") -> dict | None:
    """返回指定账户某类作业的最新一条完整记录。

    实时大屏只需要每个账户最近一次 bootstrap 的会话结果，不能为了找这几
    条记录把最近 500 个作业的大 JSON 全部读出来。
    """
    sql = "SELECT * FROM jobs WHERE type = ?"
    args: list[Any] = [str(job_type)]
    if account_id:
        sql += " AND account_id = ?"
        args.append(str(account_id))
    sql += " ORDER BY created_at DESC LIMIT 1"
    with _LOCK, _connect() as conn:
        row = conn.execute(sql, args).fetchone()
    return _job_row(row) if row else None


def count_jobs(status: str | None = None) -> int:
    with _LOCK, _connect() as conn:
        if status:
            return conn.execute("SELECT COUNT(*) c FROM jobs WHERE status = ?", (status,)).fetchone()["c"]
        return conn.execute("SELECT COUNT(*) c FROM jobs").fetchone()["c"]


def has_running_job(job_type: str) -> bool:
    with _LOCK, _connect() as conn:
        row = conn.execute(
            "SELECT 1 FROM jobs WHERE type = ? AND status IN ('queued','running') LIMIT 1", (job_type,)
        ).fetchone()
    return row is not None


def find_pending_campaign_job(
    campaign_id: int,
    job_type: str,
    account_id: str = "",
) -> dict[str, Any] | None:
    """Find an already queued/running coordinator job for one campaign.

    This prevents repeated clicks from filling an account lane with duplicate
    full-auto coordinator jobs before the first one has created its flow lock.
    """
    args: list[Any] = [str(job_type)]
    sql = "SELECT id, payload FROM jobs WHERE type=? AND status IN ('queued','running')"
    if account_id:
        sql += " AND account_id=?"
        args.append(str(account_id))
    sql += " ORDER BY created_at ASC"
    with _LOCK, _connect() as conn:
        rows = conn.execute(sql, args).fetchall()
    for row in rows:
        try:
            payload = json.loads(row["payload"] or "{}")
        except (TypeError, json.JSONDecodeError):
            continue
        if int(payload.get("id") or payload.get("campaign_id") or 0) == int(campaign_id):
            return get_job(str(row["id"]))
    return None


def _flow_row(row: sqlite3.Row) -> dict:
    d = dict(row)
    for k in ("payload", "result"):
        if d.get(k):
            try:
                d[k] = json.loads(d[k])
            except (TypeError, json.JSONDecodeError):
                pass
    return d


def create_flow_run(campaign_id: int, payload: dict | None = None) -> dict:
    flow_id = "fl_" + uuid.uuid4().hex[:12]
    now = int(time.time() * 1000)
    with _LOCK, _connect() as conn:
        conn.execute(
            "INSERT INTO flow_runs(id,campaign_id,status,payload,created_at,updated_at) "
            "VALUES (?,?,?,?,?,?)",
            (flow_id, int(campaign_id), "running",
             json.dumps(payload or {}, ensure_ascii=False), now, now),
        )
    return get_flow_run(flow_id)  # type: ignore[return-value]


def get_active_flow_run(campaign_id: int) -> dict | None:
    """返回任务当前的活动全自动流程。

    直接查流程状态，兼容升级前已经存在、但尚未写入活动锁的老流程。
    """
    with _LOCK, _connect() as conn:
        row = conn.execute(
            "SELECT * FROM flow_runs "
            "WHERE campaign_id=? AND status IN ('pending','queued','running') "
            "ORDER BY created_at DESC LIMIT 1",
            (int(campaign_id),),
        ).fetchone()
    return _flow_row(row) if row else None


def list_active_flow_runs() -> list[dict]:
    """批量返回活动流程，供任务列表标记当前可终止的流程。"""
    with _LOCK, _connect() as conn:
        rows = conn.execute(
            "SELECT * FROM flow_runs "
            "WHERE status IN ('pending','queued','running') "
            "ORDER BY created_at DESC"
        ).fetchall()
    return [_flow_row(row) for row in rows]


def create_flow_run_once(campaign_id: int, payload: dict | None = None) -> tuple[dict, bool]:
    """幂等创建全自动流程。

    返回 ``(flow, created)``。同一任务已有活动流程时直接返回原流程，
    不会创建第二条流程或第二个首步骤。先写活动锁再写流程，确保并发
    点击时由数据库主键裁决，而不是依赖单进程内的线程锁。
    """
    cid = int(campaign_id)
    active = get_active_flow_run(cid)
    if active:
        return active, False
    flow_id = "fl_" + uuid.uuid4().hex[:12]
    now = int(time.time() * 1000)
    try:
        with _LOCK, _connect() as conn:
            conn.execute(
                "INSERT INTO active_flow_locks(campaign_id,flow_id,acquired_at) "
                "VALUES (?,?,?)",
                (cid, flow_id, now),
            )
            conn.execute(
                "INSERT INTO flow_runs(id,campaign_id,status,payload,created_at,updated_at) "
                "VALUES (?,?,?,?,?,?)",
                (flow_id, cid, "running",
                 json.dumps(payload or {}, ensure_ascii=False), now, now),
            )
    except sqlite3.IntegrityError:
        active = get_active_flow_run(cid)
        if active:
            return active, False
        # 极少数历史残留锁可能指向已结束/不存在的流程。只清理该任务的
        # 无效锁，再重试一次；不对任何流程或业务数据做破坏性修改。
        with _LOCK, _connect() as conn:
            conn.execute(
                "DELETE FROM active_flow_locks WHERE campaign_id=? AND NOT EXISTS ("
                "SELECT 1 FROM flow_runs r WHERE r.id=active_flow_locks.flow_id "
                "AND r.status IN ('pending','queued','running'))",
                (cid,),
            )
        with _LOCK, _connect() as conn:
            conn.execute(
                "INSERT INTO active_flow_locks(campaign_id,flow_id,acquired_at) "
                "VALUES (?,?,?)",
                (cid, flow_id, now),
            )
            conn.execute(
                "INSERT INTO flow_runs(id,campaign_id,status,payload,created_at,updated_at) "
                "VALUES (?,?,?,?,?,?)",
                (flow_id, cid, "running",
                 json.dumps(payload or {}, ensure_ascii=False), now, now),
            )
    return get_flow_run(flow_id), True  # type: ignore[return-value]


def get_flow_run(flow_id: str) -> dict | None:
    with _LOCK, _connect() as conn:
        row = conn.execute("SELECT * FROM flow_runs WHERE id=?", (flow_id,)).fetchone()
    return _flow_row(row) if row else None


def update_flow_run(flow_id: str, **fields: Any) -> None:
    if not fields:
        return
    fields.setdefault("updated_at", int(time.time() * 1000))
    cols, vals = [], []
    for k, v in fields.items():
        cols.append(f"{k}=?")
        vals.append(json.dumps(v, ensure_ascii=False) if k == "payload" else v)
    vals.append(flow_id)
    with _LOCK, _connect() as conn:
        conn.execute(f"UPDATE flow_runs SET {', '.join(cols)} WHERE id=?", vals)
        if fields.get("status") in ("done", "failed", "canceled"):
            conn.execute("DELETE FROM active_flow_locks WHERE flow_id=?", (flow_id,))


def create_flow_step(flow_id: str, campaign_id: int, step_no: int, kind: str,
                     payload: dict | None = None, run_after: int = 0) -> dict:
    step_id = "fs_" + uuid.uuid4().hex[:12]
    now = int(time.time() * 1000)
    with _LOCK, _connect() as conn:
        conn.execute(
            "INSERT INTO flow_steps(id,flow_id,campaign_id,step_no,kind,payload,status,run_after,created_at,updated_at) "
            "VALUES (?,?,?,?,?,?,?,?,?,?)",
            (step_id, flow_id, int(campaign_id), int(step_no), kind,
             json.dumps(payload or {}, ensure_ascii=False),
             "pending", int(run_after or 0), now, now),
        )
    return get_flow_step(step_id)  # type: ignore[return-value]


def get_flow_step(step_id: str) -> dict | None:
    with _LOCK, _connect() as conn:
        row = conn.execute("SELECT * FROM flow_steps WHERE id=?", (step_id,)).fetchone()
    return _flow_row(row) if row else None


def due_flow_steps(now: int | None = None, limit: int = 10) -> list[dict]:
    now = int(now if now is not None else time.time() * 1000)
    with _LOCK, _connect() as conn:
        rows = conn.execute(
            "SELECT * FROM flow_steps WHERE status='pending' AND run_after<=? "
            "ORDER BY run_after ASC, created_at ASC LIMIT ?",
            (now, int(limit)),
        ).fetchall()
    return [_flow_row(r) for r in rows]


def claim_flow_step(step_id: str) -> bool:
    now = int(time.time() * 1000)
    with _LOCK, _connect() as conn:
        info = conn.execute(
            "UPDATE flow_steps SET status='queued', attempts=attempts+1, updated_at=? "
            "WHERE id=? AND status='pending'",
            (now, step_id),
        )
    return info.rowcount > 0


def update_flow_step(step_id: str, **fields: Any) -> None:
    if not fields:
        return
    fields.setdefault("updated_at", int(time.time() * 1000))
    cols, vals = [], []
    for k, v in fields.items():
        cols.append(f"{k}=?")
        vals.append(json.dumps(v, ensure_ascii=False) if k in ("payload", "result") else v)
    vals.append(step_id)
    with _LOCK, _connect() as conn:
        conn.execute(f"UPDATE flow_steps SET {', '.join(cols)} WHERE id=?", vals)


def terminate_flow_run(flow_id: str, reason: str = "用户终止任务") -> dict:
    """终止一次流程，并把尚未结束的步骤统一收口。

    只把 flow_run 改成 canceled 还不够：调度器是按 flow_steps.status 取任务的，
    待执行/已入队步骤如果不一起取消，后续仍可能继续被投递执行。
    """
    now = int(time.time() * 1000)
    with _LOCK, _connect() as conn:
        info = conn.execute(
            "UPDATE flow_steps SET status='canceled', "
            "error=CASE WHEN COALESCE(error,'')='' THEN ? ELSE error END, updated_at=? "
            "WHERE flow_id=? AND status IN ('pending','queued','running')",
            (str(reason), now, flow_id),
        )
        conn.execute(
            "UPDATE flow_runs SET status='canceled', updated_at=? "
            "WHERE id=? AND status NOT IN ('done','failed','canceled')",
            (now, flow_id),
        )
        conn.execute("DELETE FROM active_flow_locks WHERE flow_id=?", (flow_id,))
    return {"flow_id": flow_id, "canceled_steps": int(info.rowcount)}


def list_flow_runs(campaign_id: int | None = None, limit: int = 50) -> list[dict]:
    sql = """
        SELECT r.*,
               (SELECT COUNT(*) FROM flow_steps s WHERE s.flow_id=r.id) AS total_steps,
               (SELECT COUNT(*) FROM flow_steps s WHERE s.flow_id=r.id AND s.status='done') AS done_steps,
               (SELECT COUNT(*) FROM flow_steps s WHERE s.flow_id=r.id AND s.status='failed') AS failed_steps,
               (SELECT kind FROM flow_steps s WHERE s.flow_id=r.id
                 AND s.status IN ('pending','queued','running')
                ORDER BY s.step_no ASC LIMIT 1) AS current_kind,
               (SELECT step_no FROM flow_steps s WHERE s.flow_id=r.id
                 AND s.status IN ('pending','queued','running')
                ORDER BY s.step_no ASC LIMIT 1) AS current_step_no
          FROM flow_runs r
    """
    args: list[Any] = []
    if campaign_id is not None:
        sql += " WHERE r.campaign_id=?"
        args.append(int(campaign_id))
    sql += " ORDER BY r.created_at DESC LIMIT ?"
    args.append(int(limit))
    with _LOCK, _connect() as conn:
        return [_flow_row(r) for r in conn.execute(sql, args).fetchall()]


def has_running_flow() -> bool:
    with _LOCK, _connect() as conn:
        row = conn.execute(
            "SELECT 1 FROM flow_runs WHERE status='running' LIMIT 1"
        ).fetchone()
    return row is not None


def list_flow_steps(flow_id: str) -> list[dict]:
    with _LOCK, _connect() as conn:
        rows = conn.execute(
            "SELECT * FROM flow_steps WHERE flow_id=? ORDER BY step_no ASC, created_at ASC",
            (flow_id,),
        ).fetchall()
    return [_flow_row(r) for r in rows]


def jobs_for_step_ids(step_ids: list[str]) -> dict[str, list[dict]]:
    wanted = {str(x) for x in (step_ids or []) if x}
    if not wanted:
        return {}
    placeholders = ",".join("?" for _ in wanted)
    with _LOCK, _connect() as conn:
        rows = conn.execute(
            f"SELECT * FROM jobs "
            f"WHERE json_extract(payload, '$.step_id') IN ({placeholders}) "
            f"ORDER BY created_at ASC",
            tuple(sorted(wanted)),
        ).fetchall()
    out: dict[str, list[dict]] = {}
    for row in rows:
        job = _job_row(row)
        sid = str((job.get("payload") or {}).get("step_id") or "")
        if sid in wanted:
            out.setdefault(sid, []).append(job)
    for rows in out.values():
        rows.sort(key=lambda j: int(j.get("created_at") or 0))
    return out


def reset_stale_flow_steps(older_than_ms: int = 120000) -> int:
    cutoff = int(time.time() * 1000) - int(older_than_ms)
    with _LOCK, _connect() as conn:
        info = conn.execute(
            "UPDATE flow_steps SET status='pending', updated_at=? "
            "WHERE status IN ('queued','running') AND updated_at<?",
            (int(time.time() * 1000), cutoff),
        )
    return info.rowcount


def mark_stale_jobs() -> int:
    """服务重启后，把上次遗留的 running 作业标记为失败，避免前端一直转圈。

    错误信息里带上最后一条进度：重启原因可能各不相同（更新代码 / 机器重启），
    只写“作业中断”会让排查无从下手。全自动作业可据此用
    POST /api/jobs/{id}/resume 从中断的轮次继续。
    """
    now = int(time.time() * 1000)
    with _LOCK, _connect() as conn:
        rows = conn.execute(
            "SELECT id, progress FROM jobs WHERE status = 'running' "
            "AND (lease_until IS NULL OR lease_until<?)",
            (now,),
        ).fetchall()
        for row in rows:
            last = ""
            try:
                prog = json.loads(row["progress"] or "{}")
                last = str(prog.get("text") or "").strip()
            except (TypeError, json.JSONDecodeError):
                pass
            error = "服务重启，作业中断"
            if last:
                error += f"（最后进度：{last[:120]}）"
            conn.execute(
                "UPDATE jobs SET status='failed', error=?, finished_at=?, "
                "claimed_by=NULL, claimed_at=NULL, lease_until=NULL "
                "WHERE id=? AND status='running'",
                (error, now, row["id"]),
            )
        return len(rows)


# --------------------------------------------------------------------------
# 审计 / 日志
# --------------------------------------------------------------------------
def add_audit(username: str, action: str, params: Any = None, result: str = "", ip: str = "") -> None:
    from . import audit_context

    request_context = audit_context.current_request()
    if request_context is not None:
        audit_context.note_manual_audit()
        if not ip:
            ip = str(request_context.get("ip") or "")
        if not username:
            username = str(request_context.get("username") or "")
    with _LOCK, _connect() as conn:
        conn.execute(
            "INSERT INTO audit(at, username, action, params, result, ip) VALUES (?,?,?,?,?,?)",
            (
                int(time.time() * 1000),
                str(username or "")[:160],
                str(action or "")[:200],
                json.dumps(params, ensure_ascii=False, default=str)[:4000],
                str(result)[:1000],
                str(ip or "")[:128],
            ),
        )


def list_audit(limit: int = 200) -> list[dict]:
    with _LOCK, _connect() as conn:
        return [dict(r) for r in conn.execute(
            "SELECT * FROM audit ORDER BY id DESC LIMIT ?", (int(limit),)
        ).fetchall()]


def _decode_json_value(value: Any) -> Any:
    if not isinstance(value, str):
        return value
    try:
        return json.loads(value)
    except (TypeError, ValueError):
        return value


def _audit_filter_sql(
    *,
    frm: int | None = None,
    to: int | None = None,
    q: str = "",
    username: str = "",
    anonymous: bool | None = None,
    action: str = "",
    is_api: bool | None = None,
) -> tuple[str, list[Any]]:
    clauses: list[str] = []
    args: list[Any] = []
    if frm is not None:
        clauses.append("a.at >= ?")
        args.append(int(frm))
    if to is not None:
        clauses.append("a.at <= ?")
        args.append(int(to))
    if username.strip():
        clauses.append("a.username = ?")
        args.append(username.strip())
    if anonymous is True:
        clauses.append("COALESCE(a.username, '') = ''")
    elif anonymous is False:
        clauses.append("COALESCE(a.username, '') <> ''")
    if action.strip():
        clauses.append("a.action = ?")
        args.append(action.strip())
    if is_api is True:
        clauses.append("a.action = 'api.request'")
    elif is_api is False:
        clauses.append("a.action <> 'api.request'")
    if q.strip():
        like = f"%{q.strip()}%"
        clauses.append(
            "(a.username LIKE ? OR COALESCE(u.display_name,'') LIKE ? "
            "OR a.action LIKE ? OR COALESCE(a.params,'') LIKE ? "
            "OR COALESCE(a.result,'') LIKE ? OR COALESCE(a.ip,'') LIKE ?)"
        )
        args.extend([like] * 6)
    return (" WHERE " + " AND ".join(clauses)) if clauses else "", args


def list_audit_page(
    *,
    page: int = 1,
    page_size: int = 50,
    frm: int | None = None,
    to: int | None = None,
    q: str = "",
    username: str = "",
    anonymous: bool | None = None,
    action: str = "",
    is_api: bool | None = None,
) -> dict[str, Any]:
    current_page = max(1, int(page or 1))
    size = max(1, min(200, int(page_size or 50)))
    where, args = _audit_filter_sql(
        frm=frm, to=to, q=q, username=username, anonymous=anonymous,
        action=action,
        is_api=is_api,
    )
    base_from = (
        " FROM audit a LEFT JOIN app_user u ON u.username = a.username"
    )
    with _LOCK, _connect() as conn:
        total = int(conn.execute(
            "SELECT COUNT(*) AS c" + base_from + where, args,
        ).fetchone()["c"] or 0)
        rows = conn.execute(
            "SELECT a.*, COALESCE(NULLIF(u.display_name,''), a.username) "
            "AS display_name"
            + base_from + where
            + " ORDER BY a.at DESC, a.id DESC LIMIT ? OFFSET ?",
            [*args, size, (current_page - 1) * size],
        ).fetchall()
        summary_row = conn.execute(
            "SELECT COUNT(*) AS total, "
            "COUNT(DISTINCT NULLIF(a.username,'')) AS actors, "
            "SUM(CASE WHEN LOWER(COALESCE(a.result,'')) LIKE 'error%' "
            "OR LOWER(COALESCE(a.result,'')) IN ('failed','fail','false') "
            "THEN 1 ELSE 0 END) AS failed"
            + base_from + where,
            args,
        ).fetchone()
    items: list[dict[str, Any]] = []
    for row in rows:
        item = dict(row)
        item["params"] = _decode_json_value(item.get("params"))
        items.append(item)
    summary = dict(summary_row or {})
    return {
        "items": items,
        "total": total,
        "page": current_page,
        "page_size": size,
        "summary": {
            "total": int(summary.get("total") or 0),
            "actors": int(summary.get("actors") or 0),
            "failed": int(summary.get("failed") or 0),
        },
    }


def list_audit_actors(limit: int = 500) -> dict[str, Any]:
    """返回操作审计中实际出现过的操作人，供用户筛选下拉框使用。"""
    size = max(1, min(2000, int(limit or 500)))
    with _LOCK, _connect() as conn:
        rows = conn.execute(
            "SELECT a.username, "
            "COALESCE(NULLIF(u.display_name, ''), a.username) AS display_name, "
            "COUNT(*) AS record_count "
            "FROM audit a LEFT JOIN app_user u ON u.username = a.username "
            "WHERE COALESCE(a.username, '') <> '' "
            "GROUP BY a.username, u.display_name "
            "ORDER BY LOWER(COALESCE(NULLIF(u.display_name, ''), a.username)), a.username "
            "LIMIT ?",
            (size,),
        ).fetchall()
        anonymous_row = conn.execute(
            "SELECT COUNT(*) AS c FROM audit "
            "WHERE COALESCE(username, '') = ''"
        ).fetchone()
    return {
        "items": [dict(row) for row in rows],
        "anonymous_count": int(anonymous_row["c"] if anonymous_row else 0),
    }


def add_visitor_audits(
    *,
    username: str,
    display_name: str,
    ip: str,
    events: Iterable[dict[str, Any]],
) -> int:
    rows = list(events)
    if not rows:
        return 0
    now = int(time.time() * 1000)
    with _LOCK, _connect() as conn:
        for event in rows:
            conn.execute(
                "INSERT INTO visitor_audit("
                "at, username, display_name, ip, event_type, path, page_title, "
                "target, referrer, user_agent, meta"
                ") VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                (
                    now,
                    str(username or "")[:160],
                    str(display_name or username or "")[:200],
                    str(ip or "")[:128],
                    str(event.get("event_type") or "page_view")[:32],
                    str(event.get("path") or "")[:1000],
                    str(event.get("page_title") or "")[:300],
                    str(event.get("target") or "")[:500],
                    str(event.get("referrer") or "")[:1000],
                    str(event.get("user_agent") or "")[:1000],
                    json.dumps(
                        event.get("meta") or {},
                        ensure_ascii=False,
                        default=str,
                    )[:4000],
                ),
            )
    return len(rows)


def _visitor_filter_sql(
    *,
    frm: int | None = None,
    to: int | None = None,
    q: str = "",
    event_type: str = "",
) -> tuple[str, list[Any]]:
    clauses: list[str] = []
    args: list[Any] = []
    if frm is not None:
        clauses.append("v.at >= ?")
        args.append(int(frm))
    if to is not None:
        clauses.append("v.at <= ?")
        args.append(int(to))
    if event_type.strip():
        clauses.append("v.event_type = ?")
        args.append(event_type.strip())
    if q.strip():
        like = f"%{q.strip()}%"
        clauses.append(
            "(v.username LIKE ? OR v.display_name LIKE ? OR v.ip LIKE ? "
            "OR v.path LIKE ? OR v.page_title LIKE ? OR v.target LIKE ? "
            "OR v.user_agent LIKE ?)"
        )
        args.extend([like] * 7)
    return (" WHERE " + " AND ".join(clauses)) if clauses else "", args


def list_visitor_audit_page(
    *,
    page: int = 1,
    page_size: int = 50,
    frm: int | None = None,
    to: int | None = None,
    q: str = "",
    event_type: str = "",
    dedupe_ip: bool = False,
) -> dict[str, Any]:
    current_page = max(1, int(page or 1))
    size = max(1, min(200, int(page_size or 50)))
    where, args = _visitor_filter_sql(
        frm=frm, to=to, q=q, event_type=event_type,
    )
    offset = (current_page - 1) * size
    with _LOCK, _connect() as conn:
        if dedupe_ip:
            total = int(conn.execute(
                "SELECT COUNT(*) AS c FROM ("
                "SELECT v.ip FROM visitor_audit v" + where
                + " GROUP BY v.ip) AS deduped",
                args,
            ).fetchone()["c"] or 0)
            rows = conn.execute(
                "SELECT * FROM ("
                "SELECT v.*, ROW_NUMBER() OVER ("
                "PARTITION BY v.ip ORDER BY v.at DESC, v.id DESC"
                ") AS ip_rank FROM visitor_audit v"
                + where
                + ") AS ranked WHERE ip_rank = 1 "
                "ORDER BY at DESC, id DESC LIMIT ? OFFSET ?",
                [*args, size, offset],
            ).fetchall()
        else:
            total = int(conn.execute(
                "SELECT COUNT(*) AS c FROM visitor_audit v" + where,
                args,
            ).fetchone()["c"] or 0)
            rows = conn.execute(
                "SELECT * FROM visitor_audit v" + where
                + " ORDER BY v.at DESC, v.id DESC LIMIT ? OFFSET ?",
                [*args, size, offset],
            ).fetchall()
        stats_row = conn.execute(
            "SELECT COUNT(*) AS total, "
            "COUNT(DISTINCT CASE WHEN v.ip <> '' THEN v.ip END) AS unique_ips, "
            "SUM(CASE WHEN v.event_type='page_view' THEN 1 ELSE 0 END) AS page_views, "
            "SUM(CASE WHEN v.event_type='click' THEN 1 ELSE 0 END) AS clicks "
            "FROM visitor_audit v" + where,
            args,
        ).fetchone()
        online_where = (
            where + " AND " if where else " WHERE "
        ) + "v.at >= ?"
        online_row = conn.execute(
            "SELECT COUNT(DISTINCT CASE WHEN v.ip <> '' THEN v.ip END) AS online "
            "FROM visitor_audit v" + online_where,
            [*args, int(time.time() * 1000) - 15 * 60 * 1000],
        ).fetchone()
    items: list[dict[str, Any]] = []
    for row in rows:
        item = dict(row)
        item.pop("ip_rank", None)
        item["meta"] = _decode_json_value(item.get("meta"))
        items.append(item)
    stats = dict(stats_row or {})
    return {
        "items": items,
        "total": total,
        "page": current_page,
        "page_size": size,
        "summary": {
            "total": int(stats.get("total") or 0),
            "unique_ips": int(stats.get("unique_ips") or 0),
            "page_views": int(stats.get("page_views") or 0),
            "clicks": int(stats.get("clicks") or 0),
            "online": int(dict(online_row or {}).get("online") or 0),
        },
    }


def add_log(level: str, source: str, message: str) -> None:
    with _LOCK, _connect() as conn:
        conn.execute(
            "INSERT INTO logs(at, level, source, message) VALUES (?,?,?,?)",
            (int(time.time() * 1000), level, source, str(message)[:4000]),
        )


def list_logs(limit: int = 200, source: str | None = None) -> list[dict]:
    sql = "SELECT * FROM logs"
    args: list[Any] = []
    if source:
        sql += " WHERE source = ?"
        args.append(source)
    sql += " ORDER BY id DESC LIMIT ?"
    args.append(int(limit))
    with _LOCK, _connect() as conn:
        return [dict(r) for r in conn.execute(sql, args).fetchall()]


def list_logs_for_job(job_id: str, limit: int = 200) -> list[dict]:
    """某个作业的日志（「日志中心」详情窗口用）。

    两类都收：
      · 处理器/队列专门写的 source='job:<id>' 记录；
      · 其它来源里正文提到这个作业号的记录（例如护栏拦截、飞书推送）。
    """
    if not job_id:
        return []
    sql = ("SELECT * FROM logs WHERE source = ? OR message LIKE ? "
           "ORDER BY id DESC LIMIT ?")
    with _LOCK, _connect() as conn:
        return [dict(r) for r in conn.execute(
            sql, (f"job:{job_id}", f"%{job_id}%", int(limit))).fetchall()]


def job_status_counts() -> dict[str, int]:
    """各状态作业数（日志中心的三个分页 tab 上用）。"""
    out = {"queued": 0, "running": 0, "done": 0, "failed": 0, "canceled": 0, "total": 0}
    with _LOCK, _connect() as conn:
        for row in conn.execute("SELECT status, COUNT(*) c FROM jobs GROUP BY status"):
            out[str(row["status"])] = row["c"]
            out["total"] += row["c"]
    return out


# --------------------------------------------------------------------------
# 任务级业务参数覆盖
# --------------------------------------------------------------------------
def get_campaign_params(campaign_id: int) -> dict[str, Any]:
    """取某个任务显式填写的覆盖值（没填过的字段不存在）。"""
    with _LOCK, _connect() as conn:
        row = conn.execute(
            "SELECT params FROM campaign_params WHERE campaign_id = ?", (int(campaign_id),)
        ).fetchone()
    if not row or not row["params"]:
        return {}
    try:
        data = json.loads(row["params"])
    except (TypeError, json.JSONDecodeError):
        return {}
    return data if isinstance(data, dict) else {}


def set_campaign_params(campaign_id: int, params: dict[str, Any]) -> dict[str, Any]:
    """写入覆盖值；传空对象表示"全部恢复用全局默认"。"""
    clean = validate_campaign_params(params or {})
    now = int(time.time() * 1000)
    with _LOCK, _connect() as conn:
        if clean:
            conn.execute(
                "INSERT INTO campaign_params(campaign_id, params, updated_at) VALUES (?,?,?) "
                "ON CONFLICT(campaign_id) DO UPDATE SET params=excluded.params, updated_at=excluded.updated_at",
                (int(campaign_id), json.dumps(clean, ensure_ascii=False), now),
            )
        else:
            conn.execute("DELETE FROM campaign_params WHERE campaign_id = ?", (int(campaign_id),))
    return clean


def all_campaign_params() -> dict[int, dict[str, Any]]:
    """一次性取出所有任务的覆盖值（列表接口防 N+1 查询）。"""
    out: dict[int, dict[str, Any]] = {}
    with _LOCK, _connect() as conn:
        for row in conn.execute("SELECT campaign_id, params FROM campaign_params").fetchall():
            try:
                data = json.loads(row["params"])
            except (TypeError, json.JSONDecodeError):
                data = {}
            out[int(row["campaign_id"])] = data if isinstance(data, dict) else {}
    return out


def set_campaign_account(campaign_id: int, account_id: str) -> None:
    account = accounts.get_account(account_id)
    with _LOCK, _connect() as conn:
        conn.execute(
            "INSERT INTO campaign_accounts(campaign_id,account_id,updated_at) "
            "VALUES (?,?,?) ON CONFLICT(campaign_id) DO UPDATE SET "
            "account_id=excluded.account_id, updated_at=excluded.updated_at",
            (int(campaign_id), account.id, int(time.time() * 1000)),
        )


def get_campaign_account(campaign_id: int) -> str:
    with _LOCK, _connect() as conn:
        row = conn.execute(
            "SELECT account_id FROM campaign_accounts WHERE campaign_id=?",
            (int(campaign_id),),
        ).fetchone()
    fallback = accounts.default_account_id()
    if not row:
        return fallback
    value = str(row["account_id"] or "").strip()
    return value if value in accounts.ACCOUNTS else fallback


def all_campaign_accounts() -> dict[int, str]:
    with _LOCK, _connect() as conn:
        rows = conn.execute(
            "SELECT campaign_id, account_id FROM campaign_accounts"
        ).fetchall()
    fallback = accounts.default_account_id()
    return {
        int(row["campaign_id"]): (
            str(row["account_id"])
            if str(row["account_id"]) in accounts.ACCOUNTS else fallback
        )
        for row in rows
    }


_TASK_NO_TIMEZONE = timezone(timedelta(hours=8))


def _task_date(created_at: Any = None) -> str:
    """任务日期固定按中国标准时间生成，避免容器 UTC 时区导致跨日错号。"""
    try:
        timestamp = int(created_at or 0)
    except (TypeError, ValueError):
        timestamp = 0
    if timestamp <= 0:
        timestamp = int(time.time() * 1000)
    return datetime.fromtimestamp(
        timestamp / 1000, tz=_TASK_NO_TIMEZONE
    ).strftime("%Y%m%d")


def _task_number_fields(row: dict[str, Any] | sqlite3.Row) -> dict[str, Any]:
    task_no = str(row["task_no"] or "") if row else ""
    tail = task_no.rsplit("_", 1)[-1] if task_no else ""
    raw_template_id = row["template_id"] if row else None
    return {
        "task_no": task_no,
        "task_short_no": f"#{tail}" if tail else "",
        "template_id": (
            int(raw_template_id)
            if raw_template_id not in (None, "")
            else None
        ),
        "created_by": str(row["created_by"] or "") if row else "",
        "created_by_name": str(row["created_by_name"] or "") if row else "",
        "launched_by": str(row["launched_by"] or "") if row else "",
        "launched_by_name": str(row["launched_by_name"] or "") if row else "",
        "launched_at": int(row["launched_at"] or 0) if row else 0,
    }


def _allocate_campaign_task_seq(conn, account_id: str) -> int:
    """按账户永久递增，不按日期重置。"""
    account_key = str(account_id or accounts.default_account_id()).strip().upper()
    conn.execute(
        "INSERT INTO campaign_task_counters(account_id, last_seq) "
        "VALUES (?,1) ON CONFLICT(account_id) DO UPDATE SET "
        "last_seq=campaign_task_counters.last_seq + 1",
        (account_key,),
    )
    row = conn.execute(
        "SELECT last_seq FROM campaign_task_counters WHERE account_id=?",
        (account_key,),
    ).fetchone()
    seq = int(row["last_seq"] or 0) if row else 0
    if seq < 1 or seq > 999:
        raise ValueError(f"{account_key} 的任务序号已超出 001~999")
    return seq


def _ensure_campaign_metadata_row(
    conn,
    campaign_id: int,
    account_id: str,
    created_at: Any = None,
) -> dict[str, Any]:
    row = conn.execute(
        "SELECT * FROM campaign_metadata WHERE campaign_id=?",
        (int(campaign_id),),
    ).fetchone()
    if row:
        return dict(row)

    account_key = str(
        account_id or accounts.default_account_id()
    ).strip().upper()
    date_key = _task_date(created_at)
    seq = _allocate_campaign_task_seq(conn, account_key)
    task_no = (
        f"A{TASK_NO_VERSION_CODE}_{account_key}_{date_key}_inquiry{seq:03d}"
    )
    try:
        created_ms = int(created_at or 0) or int(time.time() * 1000)
    except (TypeError, ValueError):
        created_ms = int(time.time() * 1000)
    conn.execute(
        "INSERT INTO campaign_metadata("
        "campaign_id,task_no,created_by,created_by_name,"
        "launched_by,launched_by_name,created_at,launched_at"
        ") VALUES (?,?,?,?,?,?,?,?)",
        (int(campaign_id), task_no, "", "", "", "", created_ms, 0),
    )
    row = conn.execute(
        "SELECT * FROM campaign_metadata WHERE campaign_id=?",
        (int(campaign_id),),
    ).fetchone()
    return dict(row) if row else {}


def attach_campaign_metadata(items: list[dict[str, Any]]) -> dict[int, dict[str, Any]]:
    """批量为任务补编号，并返回编号与门户操作人元数据。

    历史任务首次加载时按其原 created_at 补号；同账户同日期按 created_at、
    id 升序分配，确保旧任务仍保持自然的时间顺序。
    """
    valid = [
        item for item in items
        if int(item.get("id") or 0) > 0
    ]
    if not valid:
        return {}
    out: dict[int, dict[str, Any]] = {}
    with _LOCK, _connect() as conn:
        ids = [int(item["id"]) for item in valid]
        placeholders = ",".join("?" for _ in ids)
        rows = conn.execute(
            f"SELECT * FROM campaign_metadata WHERE campaign_id IN ({placeholders})",
            ids,
        ).fetchall()
        existing = {int(row["campaign_id"]): dict(row) for row in rows}
        missing = sorted(
            (
                item for item in valid
                if int(item["id"]) not in existing
            ),
            key=lambda item: (
                int(item.get("created_at") or 0) or int(time.time() * 1000),
                int(item.get("id") or 0),
            ),
        )
        for item in missing:
            row = _ensure_campaign_metadata_row(
                conn,
                int(item["id"]),
                str(item.get("account_id") or accounts.default_account_id()),
                item.get("created_at"),
            )
            existing[int(item["id"])] = row
        for item in valid:
            fields = _task_number_fields(existing[int(item["id"])])
            item.update(fields)
            out[int(item["id"])] = fields
    return out


def get_campaign_creators() -> dict[int, dict[str, str]]:
    """返回所有已记录任务的创建人，供比价表/客户中心补充归属。"""
    with _LOCK, _connect() as conn:
        rows = conn.execute(
            "SELECT campaign_id, created_by, created_by_name "
            "FROM campaign_metadata"
        ).fetchall()
    return {
        int(row["campaign_id"]): {
            "created_by": str(row["created_by"] or ""),
            "created_by_name": str(row["created_by_name"] or ""),
        }
        for row in rows
    }


def record_campaign_created(
    campaign_id: int,
    account_id: str,
    created_at: Any,
    username: str,
    display_name: str,
    template_id: int | None = None,
) -> dict[str, Any]:
    """记录任务创建人（门户账户）；编号只在首次创建时分配。"""
    with _LOCK, _connect() as conn:
        _ensure_campaign_metadata_row(
            conn, int(campaign_id), account_id, created_at
        )
        conn.execute(
            "UPDATE campaign_metadata SET created_by=?, created_by_name=?, "
            "template_id=? "
            "WHERE campaign_id=?",
            (
                str(username or ""),
                str(display_name or username or ""),
                int(template_id) if template_id is not None else None,
                int(campaign_id),
            ),
        )
        row = conn.execute(
            "SELECT * FROM campaign_metadata WHERE campaign_id=?",
            (int(campaign_id),),
        ).fetchone()
    return _task_number_fields(row) if row else {}


def record_campaign_launched(
    campaign_id: int,
    account_id: str,
    created_at: Any,
    username: str,
    display_name: str,
) -> dict[str, Any]:
    """记录任务首次启动发起人；后续重复启动不会覆盖首次归属。"""
    with _LOCK, _connect() as conn:
        row = _ensure_campaign_metadata_row(
            conn, int(campaign_id), account_id, created_at
        )
        if not str(row.get("launched_by") or ""):
            conn.execute(
                "UPDATE campaign_metadata SET launched_by=?, launched_by_name=?, "
                "launched_at=? WHERE campaign_id=?",
                (
                    str(username or ""),
                    str(display_name or username or ""),
                    int(time.time() * 1000),
                    int(campaign_id),
                ),
            )
        row = conn.execute(
            "SELECT * FROM campaign_metadata WHERE campaign_id=?",
            (int(campaign_id),),
        ).fetchone()
    return _task_number_fields(row) if row else {}


def acquire_identity_lease(
    identity_key: str,
    account_id: str,
    owner_token: str,
    ttl_sec: float = 180,
) -> bool:
    """原子占用一个 1688 登录身份；同身份只允许一个浏览器 worker。"""
    key = str(identity_key or account_id).strip().lower()
    now = int(time.time() * 1000)
    expires = now + max(30, int(ttl_sec * 1000))
    with _LOCK, _connect() as conn:
        cursor = conn.execute(
            "INSERT INTO browser_identity_leases("
            "identity_key,account_id,owner_token,expires_at,updated_at"
            ") VALUES (?,?,?,?,?) "
            "ON CONFLICT(identity_key) DO UPDATE SET "
            "account_id=excluded.account_id, owner_token=excluded.owner_token, "
            "expires_at=excluded.expires_at, updated_at=excluded.updated_at "
            "WHERE browser_identity_leases.expires_at<=? "
            "OR browser_identity_leases.owner_token=?",
            (key, account_id, owner_token, expires, now, now, owner_token),
        )
        return int(cursor.rowcount or 0) == 1


def renew_identity_lease(
    identity_key: str,
    owner_token: str,
    ttl_sec: float = 180,
) -> bool:
    now = int(time.time() * 1000)
    expires = now + max(30, int(ttl_sec * 1000))
    with _LOCK, _connect() as conn:
        cursor = conn.execute(
            "UPDATE browser_identity_leases SET expires_at=?, updated_at=? "
            "WHERE identity_key=? AND owner_token=?",
            (expires, now, str(identity_key).strip().lower(), owner_token),
        )
        return int(cursor.rowcount or 0) == 1


def release_identity_lease(identity_key: str, owner_token: str) -> None:
    with _LOCK, _connect() as conn:
        conn.execute(
            "DELETE FROM browser_identity_leases "
            "WHERE identity_key=? AND owner_token=?",
            (str(identity_key).strip().lower(), owner_token),
        )


def identity_lease(identity_key: str) -> dict | None:
    with _LOCK, _connect() as conn:
        row = conn.execute(
            "SELECT * FROM browser_identity_leases WHERE identity_key=?",
            (str(identity_key).strip().lower(),),
        ).fetchone()
    return dict(row) if row else None


def acquire_runtime_lease(
    role: str,
    owner_token: str,
    ttl_sec: float = 15,
) -> bool:
    now = int(time.time() * 1000)
    expires = now + max(10, int(ttl_sec * 1000))
    with _LOCK, _connect() as conn:
        cursor = conn.execute(
            "INSERT INTO runtime_leases(role,owner_token,expires_at,updated_at) "
            "VALUES (?,?,?,?) ON CONFLICT(role) DO UPDATE SET "
            "owner_token=excluded.owner_token, expires_at=excluded.expires_at, "
            "updated_at=excluded.updated_at "
            "WHERE runtime_leases.expires_at<=? "
            "OR runtime_leases.owner_token=?",
            (role, owner_token, expires, now, now, owner_token),
        )
        return int(cursor.rowcount or 0) == 1


def release_runtime_lease(role: str, owner_token: str) -> None:
    with _LOCK, _connect() as conn:
        conn.execute(
            "DELETE FROM runtime_leases WHERE role=? AND owner_token=?",
            (role, owner_token),
        )


def effective_campaign_params(campaign_id: int | None = None) -> tuple[dict, dict]:
    """返回 (覆盖值, 生效值)。生效值 = 全局默认 ← 任务覆盖。"""
    global_settings = get_settings()
    override = get_campaign_params(campaign_id) if campaign_id is not None else {}
    base = {k: global_settings.get(k) for k in CAMPAIGN_PARAM_RULES}
    return override, {**base, **override}


# --------------------------------------------------------------------------
# 账号级通知
# --------------------------------------------------------------------------
def touch_app_user(user: dict[str, Any]) -> None:
    username = str(user.get("username") or "").strip()
    if not username:
        return
    now = int(time.time() * 1000)
    roles = json.dumps(user.get("roles") or [], ensure_ascii=False)
    with _LOCK, _connect() as conn:
        conn.execute(
            "INSERT INTO app_user(username, display_name, roles, last_seen_at) "
            "VALUES (?,?,?,?) ON CONFLICT(username) DO UPDATE SET "
            "display_name=excluded.display_name, roles=excluded.roles, "
            "last_seen_at=excluded.last_seen_at",
            (username, str(user.get("display_name") or username), roles, now),
        )


def _notification_row(row: Any) -> dict[str, Any]:
    data = dict(row)
    data["read"] = data.pop("read_at", None) is not None
    data["acknowledged"] = data.pop("acknowledged_at", None) is not None
    data["createdAt"] = data.pop("created_at", None)
    data.pop("hidden_at", None)
    data.pop("updated_at", None)
    data.pop("username", None)
    return data


def list_notifications(username: str, limit: int = 100) -> list[dict[str, Any]]:
    with _LOCK, _connect() as conn:
        rows = conn.execute(
            "SELECT * FROM notifications WHERE username = ? "
            "AND hidden_at IS NULL "
            "ORDER BY created_at DESC LIMIT ?",
            (username, max(1, min(int(limit), 200))),
        ).fetchall()
    return [_notification_row(row) for row in rows]


def _feishu_delivery_row(row: Any) -> dict[str, Any] | None:
    if not row:
        return None
    item = dict(row)
    for key in (
        "send_card", "send_file", "card_sent", "retryable", "file_sent",
    ):
        if item.get(key) is not None:
            item[key] = bool(item[key])
    try:
        item["result"] = json.loads(item.get("result_json") or "{}")
    except (TypeError, ValueError):
        item["result"] = {}
    return item


def create_feishu_delivery(
    *,
    campaign_id: int,
    chat_id: str = "",
    app_id: str = "",
    send_card: bool = True,
    send_file: bool = True,
    requested_by: str = "",
    max_attempts: int = 3,
) -> dict[str, Any]:
    delivery_id = uuid.uuid4().hex
    now = int(time.time() * 1000)
    with _LOCK, _connect() as conn:
        conn.execute(
            "INSERT INTO feishu_deliveries("
            "id, campaign_id, chat_id, app_id, send_card, send_file, "
            "status, attempts, max_attempts, next_attempt_at, requested_by, "
            "created_at, updated_at"
            ") VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                delivery_id, int(campaign_id), str(chat_id or "").strip(),
                str(app_id or "").strip(), int(bool(send_card)), int(bool(send_file)),
                "queued", 0, max(1, int(max_attempts)), now,
                str(requested_by or "").strip(), now, now,
            ),
        )
    return get_feishu_delivery(delivery_id) or {}


def get_feishu_delivery(delivery_id: str) -> dict[str, Any] | None:
    with _LOCK, _connect() as conn:
        row = conn.execute(
            "SELECT * FROM feishu_deliveries WHERE id=?",
            (str(delivery_id or ""),),
        ).fetchone()
    return _feishu_delivery_row(row)


def list_feishu_deliveries(campaign_id: int = 0, limit: int = 20) -> list[dict[str, Any]]:
    limit = max(1, min(100, int(limit or 20)))
    with _LOCK, _connect() as conn:
        if campaign_id:
            rows = conn.execute(
                "SELECT * FROM feishu_deliveries WHERE campaign_id=? "
                "ORDER BY created_at DESC, updated_at DESC, id DESC LIMIT ?",
                (int(campaign_id), limit),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM feishu_deliveries "
                "ORDER BY created_at DESC, updated_at DESC, id DESC LIMIT ?",
                (limit,),
            ).fetchall()
    return [_feishu_delivery_row(row) for row in rows if row]


def due_feishu_deliveries(limit: int = 10) -> list[dict[str, Any]]:
    now = int(time.time() * 1000)
    with _LOCK, _connect() as conn:
        rows = conn.execute(
            "SELECT * FROM feishu_deliveries "
            "WHERE status IN ('queued','retry') AND next_attempt_at <= ? "
            "ORDER BY created_at ASC LIMIT ?",
            (now, max(1, int(limit or 10))),
        ).fetchall()
    return [_feishu_delivery_row(row) for row in rows if row]


def recover_stale_feishu_deliveries(older_than_ms: int = 10 * 60 * 1000) -> int:
    """把崩溃前停留在 sending 的记录恢复为可重试，避免永久卡住。"""
    now = int(time.time() * 1000)
    cutoff = now - max(60_000, int(older_than_ms or 0))
    with _LOCK, _connect() as conn:
        retry_changed = conn.execute(
            "UPDATE feishu_deliveries SET status='retry', next_attempt_at=?, "
            "last_error=CASE WHEN last_error='' THEN '发送进程中断，已恢复重试' "
            "ELSE last_error END, updated_at=? "
            "WHERE status='sending' AND updated_at < ? AND attempts < max_attempts",
            (now, now, cutoff),
        )
        failed_changed = conn.execute(
            "UPDATE feishu_deliveries SET status='failed', finished_at=?, "
            "last_error=CASE WHEN last_error='' THEN '发送进程多次中断' "
            "ELSE last_error END, updated_at=? "
            "WHERE status='sending' AND updated_at < ? AND attempts >= max_attempts",
            (now, now, cutoff),
        )
    return int(getattr(retry_changed, "rowcount", 0)) \
        + int(getattr(failed_changed, "rowcount", 0))


def claim_feishu_delivery(delivery_id: str) -> dict[str, Any] | None:
    now = int(time.time() * 1000)
    with _LOCK, _connect() as conn:
        changed = conn.execute(
            "UPDATE feishu_deliveries SET status='sending', attempts=attempts+1, "
            "updated_at=? WHERE id=? AND status IN ('queued','retry') "
            "AND next_attempt_at <= ?",
            (now, str(delivery_id or ""), now),
        )
        if not getattr(changed, "rowcount", 0):
            return None
    return get_feishu_delivery(delivery_id)


def finish_feishu_delivery(
    delivery_id: str,
    *,
    status: str,
    card_sent: bool,
    file_sent: bool | None,
    result: dict[str, Any],
    retryable: bool = False,
    next_attempt_at: int = 0,
) -> dict[str, Any] | None:
    now = int(time.time() * 1000)
    finished_at = now if status in ("success", "partial", "failed") else None
    with _LOCK, _connect() as conn:
        conn.execute(
            "UPDATE feishu_deliveries SET status=?, card_sent=?, file_sent=?, "
            "retryable=?, provider_code=?, last_error=?, result_json=?, "
            "next_attempt_at=?, updated_at=?, finished_at=? WHERE id=?",
            (
                str(status),
                int(bool(card_sent)),
                None if file_sent is None else int(bool(file_sent)),
                int(bool(retryable)),
                str(result.get("provider_code") or ""),
                str(result.get("error") or ""),
                json.dumps(result or {}, ensure_ascii=False),
                int(next_attempt_at or 0),
                now,
                finished_at,
                str(delivery_id or ""),
            ),
        )
    return get_feishu_delivery(delivery_id)


def list_dismissed_notification_ids(
    username: str,
    prefix: str = "",
    limit: int = 500,
) -> list[str]:
    """IDs hidden or acknowledged for this portal account.

    The UI uses this to suppress derived banners even after a notification has
    been cleared from the visible notification list.
    """
    sql = (
        "SELECT id FROM notifications WHERE username=? "
        "AND (hidden_at IS NOT NULL OR acknowledged_at IS NOT NULL)"
    )
    args: list[Any] = [str(username)]
    if prefix:
        sql += " AND id LIKE ?"
        args.append(f"{prefix}%")
    sql += " ORDER BY updated_at DESC LIMIT ?"
    args.append(max(1, min(int(limit), 2000)))
    with _LOCK, _connect() as conn:
        rows = conn.execute(sql, args).fetchall()
    return [str(row["id"]) for row in rows]


def upsert_notification(username: str, item: dict[str, Any]) -> dict[str, Any]:
    now = int(time.time() * 1000)
    created_at = int(item.get("createdAt") or now)
    with _LOCK, _connect() as conn:
        conn.execute(
            "INSERT INTO notifications("
            "username, id, type, category, title, description, href, created_at, updated_at"
            ") VALUES (?,?,?,?,?,?,?,?,?) "
            "ON CONFLICT(username, id) DO UPDATE SET "
            "type=excluded.type, category=excluded.category, "
            "title=excluded.title, description=excluded.description, "
            "href=excluded.href, updated_at=excluded.updated_at",
            (
                username,
                str(item["id"]),
                str(item.get("type") or "info"),
                str(item.get("category") or "general"),
                str(item.get("title") or ""),
                item.get("description"),
                item.get("href"),
                created_at,
                now,
            ),
        )
        row = conn.execute(
            "SELECT * FROM notifications WHERE username = ? AND id = ?",
            (username, str(item["id"])),
        ).fetchone()
    return _notification_row(row)


def mark_notification_read(username: str, notification_id: str, read: bool = True) -> bool:
    now = int(time.time() * 1000)
    with _LOCK, _connect() as conn:
        cur = conn.execute(
            "UPDATE notifications SET read_at = ?, updated_at = ? "
            "WHERE username = ? AND id = ?",
            (now if read else None, now, username, notification_id),
        )
    return cur.rowcount > 0


def acknowledge_notification(username: str, notification_id: str) -> bool:
    now = int(time.time() * 1000)
    with _LOCK, _connect() as conn:
        cur = conn.execute(
            "UPDATE notifications SET read_at = ?, acknowledged_at = ?, updated_at = ? "
            "WHERE username = ? AND id = ?",
            (now, now, now, username, notification_id),
        )
    return cur.rowcount > 0


def mark_all_notifications_read(username: str) -> int:
    now = int(time.time() * 1000)
    with _LOCK, _connect() as conn:
        cur = conn.execute(
            "UPDATE notifications SET read_at = ?, updated_at = ? "
            "WHERE username = ? AND read_at IS NULL",
            (now, now, username),
        )
    return int(cur.rowcount)


def clear_read_notifications(username: str) -> int:
    """Hide all read notifications so background refresh cannot recreate them."""
    now = int(time.time() * 1000)
    with _LOCK, _connect() as conn:
        cur = conn.execute(
            "UPDATE notifications SET hidden_at=?, updated_at=? "
            "WHERE username = ? AND read_at IS NOT NULL AND hidden_at IS NULL",
            (now, now, username),
        )
    return int(cur.rowcount)


def sync_news_notifications(
    username: str,
    items: list[dict[str, Any]],
    source: str = "dashboard-news",
) -> list[dict[str, Any]]:
    """把仪表盘最近事件同步为账号级通知。

    游标按源事件 id 单调推进。即使通知被“清理已读”，游标仍保留，
    因此已清理的历史事件不会在下次刷新仪表盘时重新出现。
    """
    normalized: list[dict[str, Any]] = []
    for raw in items:
        try:
            event_id = int(raw.get("id") or 0)
        except (TypeError, ValueError):
            event_id = 0
        if event_id <= 0:
            continue
        customer = str(raw.get("conv") or "客户回复").strip()
        added = str(raw.get("text") or "").strip()
        summary = str(raw.get("descr") or "比价表已更新").strip()
        normalized.append({
            "event_id": event_id,
            "id": f"{source}:{event_id}",
            "type": "success",
            "title": f"{customer}：{summary}"[:300],
            "description": f"新增字段：{added}" if added else summary,
            "createdAt": int(raw.get("epoch") or time.time() * 1000),
            "href": "/compare",
        })
    if not normalized:
        return []

    now = int(time.time() * 1000)
    changed_ids: list[str] = []
    with _LOCK, _connect() as conn:
        state = conn.execute(
            "SELECT cursor FROM notification_sync_state "
            "WHERE username=? AND source=?",
            (username, source),
        ).fetchone()
        cursor = int(state["cursor"] or 0) if state else 0
        pending = sorted(
            (item for item in normalized if int(item["event_id"]) > cursor),
            key=lambda item: int(item["event_id"]),
        )
        for item in pending:
            conn.execute(
                "INSERT INTO notifications("
                "username, id, type, category, title, description, href, created_at, updated_at"
                ") VALUES (?,?,?,?,?,?,?,?,?) "
                "ON CONFLICT(username, id) DO UPDATE SET "
                "type=excluded.type, category=excluded.category, title=excluded.title, "
                "description=excluded.description, href=excluded.href, "
                "updated_at=excluded.updated_at",
                (
                    username,
                    item["id"],
                    item["type"],
                    "recent_event",
                    item["title"],
                    item["description"],
                    item["href"],
                    int(item["createdAt"]),
                    now,
                ),
            )
            changed_ids.append(str(item["id"]))
        max_cursor = max(
            cursor,
            max((int(item["event_id"]) for item in normalized), default=0),
        )
        conn.execute(
            "INSERT INTO notification_sync_state("
            "username, source, cursor, updated_at"
            ") VALUES (?,?,?,?) ON CONFLICT(username, source) DO UPDATE SET "
            "cursor=excluded.cursor, updated_at=excluded.updated_at",
            (username, source, max_cursor, now),
        )
        if not changed_ids:
            return []
        placeholders = ",".join("?" for _ in changed_ids)
        rows = conn.execute(
            f"SELECT * FROM notifications WHERE username=? "
            f"AND id IN ({placeholders}) ORDER BY created_at DESC",
            [username, *changed_ids],
        ).fetchall()
    return [_notification_row(row) for row in rows]


# ---------------------------------------------------------------------------
# DSH Host 采购分析桥：session 映射、批准事实与调用审计
# ---------------------------------------------------------------------------

def get_dsh_session(
    campaign_id: int,
    conv_key: str | None = None,
) -> dict[str, Any] | None:
    with _LOCK, _connect() as conn:
        if conv_key:
            row = conn.execute(
                "SELECT * FROM dsh_sessions WHERE campaign_id=? AND conv_key=?",
                (int(campaign_id), str(conv_key)),
            ).fetchone()
        else:
            row = conn.execute(
                "SELECT * FROM dsh_sessions WHERE campaign_id=? "
                "ORDER BY updated_at DESC LIMIT 1",
                (int(campaign_id),),
            ).fetchone()
    return dict(row) if row else None


def list_dsh_sessions(campaign_id: int | None = None) -> list[dict[str, Any]]:
    sql = "SELECT * FROM dsh_sessions"
    args: list[Any] = []
    if campaign_id is not None:
        sql += " WHERE campaign_id=?"
        args.append(int(campaign_id))
    sql += " ORDER BY updated_at DESC"
    with _LOCK, _connect() as conn:
        rows = conn.execute(sql, args).fetchall()
    return [dict(row) for row in rows]


def save_dsh_session(record: dict[str, Any]) -> dict[str, Any]:
    campaign_id = int(record.get("campaign_id") or 0)
    conv_key = str(record.get("conv_key") or "").strip()
    if not campaign_id or not conv_key:
        raise ValueError("DSH session 映射缺少 campaign_id 或 conv_key")
    now = int(record.get("updated_at") or time.time() * 1000)
    created_at = int(record.get("created_at") or now)
    values = {
        "campaign_id": campaign_id,
        "conv_key": conv_key,
        "account_id": str(record.get("account_id") or "no1"),
        "session_key": str(record.get("session_key") or ""),
        "session_id": (
            str(record["session_id"])
            if record.get("session_id") not in (None, "") else None
        ),
        "title": str(record.get("title") or ""),
        "revision": max(0, int(record.get("revision") or 0)),
        "status": str(record.get("status") or "active"),
        "supplier_ref": str(record.get("supplier_ref") or ""),
        "kb_version": str(record.get("kb_version") or ""),
        "sop_version": str(record.get("sop_version") or ""),
        "recovery_count": max(0, int(record.get("recovery_count") or 0)),
        "last_recovery_at": (
            int(record["last_recovery_at"])
            if record.get("last_recovery_at") not in (None, "") else None
        ),
        "created_at": created_at,
        "updated_at": now,
    }
    with _LOCK, _connect() as conn:
        conn.execute(
            "INSERT INTO dsh_sessions("
            "campaign_id,conv_key,account_id,session_key,session_id,title,revision,"
            "status,supplier_ref,kb_version,sop_version,recovery_count,"
            "last_recovery_at,created_at,updated_at"
            ") VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?) "
            "ON CONFLICT(campaign_id,conv_key) DO UPDATE SET "
            "account_id=excluded.account_id, session_key=excluded.session_key, "
            "session_id=excluded.session_id, title=excluded.title, "
            "revision=excluded.revision, "
            "status=excluded.status, supplier_ref=excluded.supplier_ref, "
            "kb_version=excluded.kb_version, sop_version=excluded.sop_version, "
            "recovery_count=excluded.recovery_count, "
            "last_recovery_at=excluded.last_recovery_at, "
            "updated_at=excluded.updated_at",
            (
                values["campaign_id"], values["conv_key"], values["account_id"],
                values["session_key"], values["session_id"], values["title"],
                values["revision"],
                values["status"], values["supplier_ref"], values["kb_version"],
                values["sop_version"], values["recovery_count"],
                values["last_recovery_at"], values["created_at"],
                values["updated_at"],
            ),
        )
    return get_dsh_session(campaign_id, conv_key) or values


def record_dsh_call(record: dict[str, Any]) -> int | None:
    """Persist DSH call metadata without request bodies or credentials."""
    client_request_id = str(record.get("client_request_id") or "").strip()
    if not client_request_id:
        return None
    created_at = int(record.get("created_at") or time.time() * 1000)
    finished_at = int(record.get("finished_at") or created_at)
    matched_rules = record.get("matched_rule_ids") or []
    with _LOCK, _connect() as conn:
        row = conn.execute(
            "INSERT INTO dsh_calls("
            "client_request_id,request_id,endpoint,method,campaign_id,account_id,"
            "conv_key,session_id,analysis_id,reply_id,commit_id,kb_version,"
            "sop_version,matched_rule_ids_json,status_code,error_code,"
            "error_message,retryable,recovery_recovered,recovery_code,"
            "duration_ms,created_at,finished_at"
            ") VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?) "
            "ON CONFLICT(client_request_id) DO UPDATE SET "
            "request_id=excluded.request_id, status_code=excluded.status_code, "
            "error_code=excluded.error_code, error_message=excluded.error_message, "
            "retryable=excluded.retryable, "
            "recovery_recovered=excluded.recovery_recovered, "
            "recovery_code=excluded.recovery_code, duration_ms=excluded.duration_ms, "
            "finished_at=excluded.finished_at "
            "RETURNING id",
            (
                client_request_id,
                str(record.get("request_id") or ""),
                str(record.get("endpoint") or ""),
                str(record.get("method") or "GET").upper(),
                (
                    int(record["campaign_id"])
                    if record.get("campaign_id") not in (None, "") else None
                ),
                str(record.get("account_id") or ""),
                str(record.get("conv_key") or ""),
                str(record.get("session_id") or ""),
                str(record.get("analysis_id") or ""),
                str(record.get("reply_id") or ""),
                str(record.get("commit_id") or ""),
                str(record.get("kb_version") or ""),
                str(record.get("sop_version") or ""),
                json.dumps(
                    [str(item) for item in matched_rules if item],
                    ensure_ascii=False,
                ),
                int(record.get("status_code") or 0),
                str(record.get("error_code") or ""),
                str(record.get("error_message") or "")[:1000],
                bool(record.get("retryable")),
                bool(record.get("recovery_recovered")),
                str(record.get("recovery_code") or ""),
                max(0, int(record.get("duration_ms") or 0)),
                created_at,
                finished_at,
            ),
        ).fetchone()
    return int(row["id"]) if row else None


def list_dsh_calls(
    *,
    campaign_id: int | None = None,
    session_id: str = "",
    limit: int = 100,
) -> list[dict[str, Any]]:
    where: list[str] = []
    args: list[Any] = []
    if campaign_id is not None:
        where.append("campaign_id=?")
        args.append(int(campaign_id))
    if session_id:
        where.append("session_id=?")
        args.append(str(session_id))
    sql = "SELECT * FROM dsh_calls"
    if where:
        sql += " WHERE " + " AND ".join(where)
    sql += " ORDER BY created_at DESC LIMIT ?"
    args.append(max(1, min(int(limit), 1000)))
    with _LOCK, _connect() as conn:
        rows = conn.execute(sql, args).fetchall()
    out: list[dict[str, Any]] = []
    for row in rows:
        item = dict(row)
        try:
            item["matched_rule_ids"] = json.loads(
                str(item.pop("matched_rule_ids_json", "[]") or "[]")
            )
        except (TypeError, ValueError, json.JSONDecodeError):
            item["matched_rule_ids"] = []
        out.append(item)
    return out


def save_dsh_approved_facts(
    campaign_id: int,
    conv_key: str,
    facts: list[dict[str, Any]],
    *,
    analysis_id: str = "",
) -> int:
    if not campaign_id or not conv_key:
        return 0
    now = int(time.time() * 1000)
    changed = 0
    with _LOCK, _connect() as conn:
        for item in facts:
            field = str(item.get("field") or "").strip()
            if not field or "value" not in item:
                continue
            conn.execute(
                "INSERT INTO dsh_approved_facts("
                "campaign_id,conv_key,field,value_json,evidence_ids_json,"
                "confidence,proposal_id,analysis_id,approved_at,updated_at"
                ") VALUES (?,?,?,?,?,?,?,?,?,?) "
                "ON CONFLICT(campaign_id,conv_key,field) DO UPDATE SET "
                "value_json=excluded.value_json, "
                "evidence_ids_json=excluded.evidence_ids_json, "
                "confidence=excluded.confidence, "
                "proposal_id=excluded.proposal_id, "
                "analysis_id=excluded.analysis_id, updated_at=excluded.updated_at",
                (
                    int(campaign_id),
                    str(conv_key),
                    field,
                    json.dumps(item.get("value"), ensure_ascii=False),
                    json.dumps(
                        item.get("evidence_message_ids") or [],
                        ensure_ascii=False,
                    ),
                    (
                        float(item["confidence"])
                        if item.get("confidence") not in (None, "") else None
                    ),
                    str(item.get("proposal_id") or ""),
                    str(analysis_id or item.get("analysis_id") or ""),
                    int(item.get("approved_at") or now),
                    now,
                ),
            )
            changed += 1
    return changed


def list_dsh_approved_facts(
    campaign_id: int,
    conv_key: str,
) -> list[dict[str, Any]]:
    with _LOCK, _connect() as conn:
        rows = conn.execute(
            "SELECT * FROM dsh_approved_facts "
            "WHERE campaign_id=? AND conv_key=? ORDER BY field",
            (int(campaign_id), str(conv_key)),
        ).fetchall()
    out: list[dict[str, Any]] = []
    for row in rows:
        item = dict(row)
        try:
            item["value"] = json.loads(str(item.pop("value_json", "null")))
        except (TypeError, ValueError, json.JSONDecodeError):
            item["value"] = None
        try:
            item["evidence_message_ids"] = json.loads(
                str(item.pop("evidence_ids_json", "[]"))
            )
        except (TypeError, ValueError, json.JSONDecodeError):
            item["evidence_message_ids"] = []
        out.append(item)
    return out
