"""PostgreSQL 主库结构。

`ops` 保存系统状态，`business` 保存询价业务事实，`knowledge` 预留给知识库。
Alembic 首次迁移直接调用本文件，保证应用与迁移使用同一份结构定义。
"""

from . import config

SYSTEM_DDL = """
CREATE SCHEMA IF NOT EXISTS ops;

CREATE TABLE IF NOT EXISTS ops.app_user (
    username       TEXT PRIMARY KEY,
    display_name   TEXT,
    roles          TEXT,
    last_seen_at   BIGINT
);

CREATE TABLE IF NOT EXISTS ops.settings (
    key         TEXT PRIMARY KEY,
    value       TEXT,
    updated_at  BIGINT
);

CREATE TABLE IF NOT EXISTS ops.library_creator (
    resource_type    TEXT NOT NULL,
    resource_key     TEXT NOT NULL,
    created_by       TEXT NOT NULL DEFAULT '',
    created_by_name  TEXT NOT NULL DEFAULT '',
    created_at       BIGINT NOT NULL,
    updated_at       BIGINT NOT NULL,
    PRIMARY KEY (resource_type, resource_key)
);

CREATE TABLE IF NOT EXISTS ops.customer_flags (
    conv_key    TEXT NOT NULL,
    campaign_id BIGINT NOT NULL DEFAULT 0,
    conv_name   TEXT,
    list_type   TEXT NOT NULL,
    note        TEXT,
    updated_at  BIGINT,
    PRIMARY KEY (conv_key, campaign_id)
);

CREATE TABLE IF NOT EXISTS ops.jobs (
    id          TEXT PRIMARY KEY,
    type        TEXT NOT NULL,
    payload     TEXT,
    status      TEXT NOT NULL,
    progress    TEXT,
    result      TEXT,
    error       TEXT,
    created_by  TEXT,
    created_at  BIGINT,
    started_at  BIGINT,
    finished_at BIGINT,
    priority    BIGINT DEFAULT 10,
    account_id  TEXT NOT NULL DEFAULT 'no1',
    claimed_by  TEXT,
    claimed_at  BIGINT,
    lease_until BIGINT
);
CREATE INDEX IF NOT EXISTS idx_jobs_status ON ops.jobs(status);
CREATE INDEX IF NOT EXISTS idx_jobs_created ON ops.jobs(created_at DESC);
CREATE INDEX IF NOT EXISTS idx_jobs_status_created
  ON ops.jobs(status, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_jobs_account_status
  ON ops.jobs(account_id, status, priority, created_at);
CREATE UNIQUE INDEX IF NOT EXISTS uq_jobs_one_running_account
  ON ops.jobs(account_id) WHERE status='running';

CREATE TABLE IF NOT EXISTS ops.flow_runs (
    id          TEXT PRIMARY KEY,
    campaign_id BIGINT NOT NULL,
    status      TEXT NOT NULL,
    payload     TEXT,
    created_at  BIGINT,
    updated_at  BIGINT
);

CREATE TABLE IF NOT EXISTS ops.flow_steps (
    id          TEXT PRIMARY KEY,
    flow_id     TEXT NOT NULL,
    campaign_id BIGINT NOT NULL,
    step_no     BIGINT NOT NULL,
    kind        TEXT NOT NULL,
    payload     TEXT,
    status      TEXT NOT NULL,
    run_after   BIGINT,
    attempts    BIGINT,
    error       TEXT,
    created_at  BIGINT,
    updated_at  BIGINT,
    result      TEXT
);
CREATE INDEX IF NOT EXISTS idx_flow_steps_due ON ops.flow_steps(status, run_after);
CREATE INDEX IF NOT EXISTS idx_flow_steps_flow ON ops.flow_steps(flow_id, step_no);

CREATE TABLE IF NOT EXISTS ops.active_flow_locks (
    campaign_id BIGINT PRIMARY KEY,
    flow_id     TEXT NOT NULL UNIQUE,
    acquired_at BIGINT NOT NULL
);

CREATE TABLE IF NOT EXISTS ops.audit (
    id          BIGSERIAL PRIMARY KEY,
    at          BIGINT,
    username    TEXT,
    action      TEXT,
    params      TEXT,
    result      TEXT,
    ip          TEXT
);
CREATE INDEX IF NOT EXISTS idx_audit_at ON ops.audit(at DESC);

CREATE TABLE IF NOT EXISTS ops.visitor_audit (
    id           BIGSERIAL PRIMARY KEY,
    at           BIGINT NOT NULL,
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
CREATE INDEX IF NOT EXISTS idx_visitor_audit_at ON ops.visitor_audit(at DESC);
CREATE INDEX IF NOT EXISTS idx_visitor_audit_user ON ops.visitor_audit(username, at DESC);
CREATE INDEX IF NOT EXISTS idx_visitor_audit_ip ON ops.visitor_audit(ip, at DESC);
CREATE INDEX IF NOT EXISTS idx_visitor_audit_type ON ops.visitor_audit(event_type, at DESC);

CREATE TABLE IF NOT EXISTS ops.logs (
    id          BIGSERIAL PRIMARY KEY,
    at          BIGINT,
    level       TEXT,
    source      TEXT,
    message     TEXT
);
CREATE INDEX IF NOT EXISTS idx_logs_source_id ON ops.logs(source, id DESC);

CREATE TABLE IF NOT EXISTS ops.campaign_params (
    campaign_id BIGINT PRIMARY KEY,
    params      TEXT,
    updated_at  BIGINT
);

CREATE TABLE IF NOT EXISTS ops.campaign_accounts (
    campaign_id BIGINT PRIMARY KEY,
    account_id  TEXT NOT NULL,
    updated_at  BIGINT NOT NULL
);

CREATE TABLE IF NOT EXISTS ops.campaign_task_counters (
    account_id  TEXT NOT NULL,
    last_seq    BIGINT NOT NULL,
    PRIMARY KEY (account_id)
);

CREATE TABLE IF NOT EXISTS ops.campaign_metadata (
    campaign_id       BIGINT PRIMARY KEY,
    task_no           TEXT NOT NULL UNIQUE,
    template_id       BIGINT,
    created_by        TEXT DEFAULT '',
    created_by_name   TEXT DEFAULT '',
    launched_by       TEXT DEFAULT '',
    launched_by_name  TEXT DEFAULT '',
    created_at        BIGINT,
    launched_at       BIGINT
);
CREATE INDEX IF NOT EXISTS idx_campaign_metadata_created_by
    ON ops.campaign_metadata(created_by);
CREATE INDEX IF NOT EXISTS idx_campaign_metadata_launched_by
    ON ops.campaign_metadata(launched_by);

CREATE TABLE IF NOT EXISTS ops.dsh_sessions (
    campaign_id       BIGINT NOT NULL,
    conv_key          TEXT NOT NULL,
    account_id        TEXT NOT NULL DEFAULT 'no1',
    session_key       TEXT NOT NULL,
    session_id        TEXT,
    title             TEXT NOT NULL DEFAULT '',
    revision          BIGINT NOT NULL DEFAULT 0,
    status            TEXT NOT NULL DEFAULT 'active',
    supplier_ref      TEXT NOT NULL DEFAULT '',
    kb_version        TEXT NOT NULL DEFAULT '',
    sop_version       TEXT NOT NULL DEFAULT '',
    recovery_count    BIGINT NOT NULL DEFAULT 0,
    last_recovery_at  BIGINT,
    created_at        BIGINT,
    updated_at        BIGINT,
    PRIMARY KEY (campaign_id, conv_key)
);
CREATE UNIQUE INDEX IF NOT EXISTS idx_dsh_sessions_session_key
    ON ops.dsh_sessions(session_key);

CREATE TABLE IF NOT EXISTS ops.dsh_approved_facts (
    campaign_id       BIGINT NOT NULL,
    conv_key          TEXT NOT NULL,
    field             TEXT NOT NULL,
    value_json        TEXT NOT NULL,
    evidence_ids_json TEXT NOT NULL DEFAULT '[]',
    confidence        DOUBLE PRECISION,
    proposal_id       TEXT NOT NULL DEFAULT '',
    analysis_id       TEXT NOT NULL DEFAULT '',
    approved_at       BIGINT NOT NULL,
    updated_at        BIGINT NOT NULL,
    PRIMARY KEY (campaign_id, conv_key, field)
);

CREATE TABLE IF NOT EXISTS ops.dsh_calls (
    id                    BIGSERIAL PRIMARY KEY,
    client_request_id     TEXT NOT NULL UNIQUE,
    request_id            TEXT,
    endpoint              TEXT NOT NULL,
    method                TEXT NOT NULL,
    campaign_id           BIGINT,
    account_id            TEXT NOT NULL DEFAULT '',
    conv_key              TEXT NOT NULL DEFAULT '',
    session_id            TEXT NOT NULL DEFAULT '',
    analysis_id           TEXT NOT NULL DEFAULT '',
    reply_id              TEXT NOT NULL DEFAULT '',
    commit_id             TEXT NOT NULL DEFAULT '',
    kb_version            TEXT NOT NULL DEFAULT '',
    sop_version           TEXT NOT NULL DEFAULT '',
    matched_rule_ids_json TEXT NOT NULL DEFAULT '[]',
    status_code           BIGINT NOT NULL DEFAULT 0,
    error_code            TEXT NOT NULL DEFAULT '',
    error_message         TEXT NOT NULL DEFAULT '',
    retryable             BOOLEAN NOT NULL DEFAULT FALSE,
    recovery_recovered    BOOLEAN NOT NULL DEFAULT FALSE,
    recovery_code         TEXT NOT NULL DEFAULT '',
    duration_ms           BIGINT NOT NULL DEFAULT 0,
    created_at            BIGINT NOT NULL,
    finished_at           BIGINT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_dsh_calls_campaign
    ON ops.dsh_calls(campaign_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_dsh_calls_session
    ON ops.dsh_calls(session_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_dsh_calls_created
    ON ops.dsh_calls(created_at DESC);

CREATE TABLE IF NOT EXISTS ops.message_center_sync (
    account_id         TEXT PRIMARY KEY,
    source             TEXT NOT NULL DEFAULT '1688-webim',
    sdk_version        TEXT NOT NULL DEFAULT '',
    status             TEXT NOT NULL DEFAULT 'unknown',
    login_ok           BIGINT NOT NULL DEFAULT 0,
    bound              BIGINT NOT NULL DEFAULT 0,
    queue_size         BIGINT NOT NULL DEFAULT 0,
    last_poll_at       BIGINT,
    last_reconcile_at  BIGINT,
    last_event_at      BIGINT,
    last_error         TEXT NOT NULL DEFAULT '',
    updated_at         BIGINT NOT NULL
);
CREATE TABLE IF NOT EXISTS ops.message_center_conversations (
    account_id              TEXT NOT NULL,
    conv_key                TEXT NOT NULL,
    conv_name               TEXT NOT NULL DEFAULT '',
    peer_name               TEXT NOT NULL DEFAULT '',
    self_name               TEXT NOT NULL DEFAULT '',
    source_unread_count     BIGINT NOT NULL DEFAULT 0,
    last_message_id         TEXT NOT NULL DEFAULT '',
    last_message_preview    TEXT NOT NULL DEFAULT '',
    last_message_role       TEXT NOT NULL DEFAULT '',
    last_message_at         BIGINT NOT NULL DEFAULT 0,
    history_message_id      TEXT NOT NULL DEFAULT '',
    history_synced_at       BIGINT NOT NULL DEFAULT 0,
    source                  TEXT NOT NULL DEFAULT '1688-webim',
    raw_json                TEXT NOT NULL DEFAULT '{}',
    updated_at              BIGINT NOT NULL,
    PRIMARY KEY (account_id, conv_key)
);
CREATE INDEX IF NOT EXISTS idx_mc_conversations_account_time
    ON ops.message_center_conversations(account_id, last_message_at DESC);
CREATE TABLE IF NOT EXISTS ops.message_center_messages (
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
    sent_at                 BIGINT NOT NULL DEFAULT 0,
    message_type            TEXT NOT NULL DEFAULT 'text',
    text_content            TEXT NOT NULL DEFAULT '',
    image_url               TEXT NOT NULL DEFAULT '',
    link_url                TEXT NOT NULL DEFAULT '',
    raw_type                TEXT NOT NULL DEFAULT '',
    raw_json                TEXT NOT NULL DEFAULT '{}',
    send_status             TEXT NOT NULL DEFAULT 'received',
    created_at              BIGINT NOT NULL,
    updated_at              BIGINT NOT NULL,
    PRIMARY KEY (account_id, message_id)
);
CREATE INDEX IF NOT EXISTS idx_mc_messages_thread
    ON ops.message_center_messages(account_id, conv_key, sent_at DESC);
CREATE INDEX IF NOT EXISTS idx_mc_messages_source
    ON ops.message_center_messages(account_id, conv_key, source_message_id);
CREATE TABLE IF NOT EXISTS ops.message_center_state (
    account_id             TEXT NOT NULL,
    conv_key               TEXT NOT NULL,
    local_read_at          BIGINT NOT NULL DEFAULT 0,
    last_read_message_id   TEXT NOT NULL DEFAULT '',
    manual_takeover        BIGINT NOT NULL DEFAULT 0,
    manual_takeover_by     TEXT NOT NULL DEFAULT '',
    manual_takeover_at     BIGINT,
    updated_at             BIGINT NOT NULL,
    PRIMARY KEY (account_id, conv_key)
);
CREATE TABLE IF NOT EXISTS ops.message_center_outbox (
    id              TEXT PRIMARY KEY,
    kind            TEXT NOT NULL,
    campaign_id     BIGINT NOT NULL DEFAULT 0,
    account_id      TEXT NOT NULL,
    conv_key        TEXT NOT NULL,
    message_id      TEXT NOT NULL DEFAULT '',
    payload_json    TEXT NOT NULL DEFAULT '{}',
    status          TEXT NOT NULL DEFAULT 'pending',
    attempts        BIGINT NOT NULL DEFAULT 0,
    next_attempt_at BIGINT NOT NULL DEFAULT 0,
    last_error      TEXT NOT NULL DEFAULT '',
    created_at      BIGINT NOT NULL,
    processed_at    BIGINT
);
CREATE INDEX IF NOT EXISTS idx_mc_outbox_due
    ON ops.message_center_outbox(status, next_attempt_at);
CREATE INDEX IF NOT EXISTS idx_mc_outbox_message
    ON ops.message_center_outbox(account_id, message_id);

CREATE TABLE IF NOT EXISTS ops.browser_identity_leases (
    identity_key TEXT PRIMARY KEY,
    account_id   TEXT NOT NULL,
    owner_token  TEXT NOT NULL,
    expires_at   BIGINT NOT NULL,
    updated_at   BIGINT NOT NULL
);

CREATE TABLE IF NOT EXISTS ops.runtime_leases (
    role        TEXT PRIMARY KEY,
    owner_token TEXT NOT NULL,
    expires_at  BIGINT NOT NULL,
    updated_at  BIGINT NOT NULL
);

CREATE TABLE IF NOT EXISTS ops.feishu_apps (
    app_id      TEXT PRIMARY KEY,
    name        TEXT NOT NULL,
    secret_enc  BYTEA NOT NULL,
    enabled     BIGINT NOT NULL DEFAULT 1,
    created_at  BIGINT NOT NULL,
    updated_at  BIGINT NOT NULL
);

CREATE TABLE IF NOT EXISTS ops.feishu_groups (
    chat_id     TEXT PRIMARY KEY,
    name        TEXT NOT NULL,
    description TEXT DEFAULT '',
    enabled     BIGINT NOT NULL DEFAULT 1,
    created_at  BIGINT NOT NULL,
    updated_at  BIGINT NOT NULL
);

CREATE TABLE IF NOT EXISTS ops.feishu_config (
    id               BIGINT PRIMARY KEY DEFAULT 1,
    default_chat_id  TEXT DEFAULT '',
    alert_chat_ids   TEXT DEFAULT '[]',
    group_whitelist  TEXT DEFAULT '[]',
    receive_id_type  TEXT NOT NULL DEFAULT 'chat_id',
    updated_at       BIGINT NOT NULL
);

CREATE TABLE IF NOT EXISTS ops.campaign_feishu_settings (
    campaign_id BIGINT PRIMARY KEY,
    feishu_app_id TEXT NOT NULL,
    feishu_chat_id TEXT NOT NULL,
    updated_at BIGINT NOT NULL
);

CREATE TABLE IF NOT EXISTS ops.feishu_deliveries (
    id              TEXT PRIMARY KEY,
    campaign_id     BIGINT NOT NULL,
    chat_id         TEXT NOT NULL DEFAULT '',
    app_id          TEXT NOT NULL DEFAULT '',
    send_card       BIGINT NOT NULL DEFAULT 1,
    send_file       BIGINT NOT NULL DEFAULT 1,
    card_sent       BIGINT NOT NULL DEFAULT 0,
    file_sent       BIGINT,
    status          TEXT NOT NULL,
    attempts        BIGINT NOT NULL DEFAULT 0,
    max_attempts    BIGINT NOT NULL DEFAULT 3,
    next_attempt_at BIGINT NOT NULL DEFAULT 0,
    retryable       BIGINT NOT NULL DEFAULT 0,
    provider_code   TEXT NOT NULL DEFAULT '',
    last_error      TEXT NOT NULL DEFAULT '',
    result_json     TEXT NOT NULL DEFAULT '{}',
    requested_by    TEXT NOT NULL DEFAULT '',
    created_at      BIGINT NOT NULL,
    updated_at      BIGINT NOT NULL,
    finished_at     BIGINT
);
CREATE INDEX IF NOT EXISTS idx_feishu_delivery_due
    ON ops.feishu_deliveries(status, next_attempt_at);
CREATE INDEX IF NOT EXISTS idx_feishu_delivery_campaign
    ON ops.feishu_deliveries(campaign_id, created_at DESC);

CREATE TABLE IF NOT EXISTS ops.pricing_templates (
    id                   BIGSERIAL PRIMARY KEY,
    name                 TEXT NOT NULL,
    description          TEXT DEFAULT '',
    search_mode          TEXT NOT NULL DEFAULT 'image_keyword',
    send_mode            TEXT NOT NULL,
    inquiry_count        BIGINT NOT NULL,
    slice_per_round      BIGINT NOT NULL,
    expected_price       DOUBLE PRECISION,
    expected_price_note  TEXT DEFAULT '',
    max_followups        BIGINT NOT NULL DEFAULT 5,
    duration_sec         BIGINT NOT NULL DEFAULT 0,
    reply_timeout_sec    BIGINT NOT NULL DEFAULT 60,
    created_by           TEXT DEFAULT '',
    updated_by           TEXT DEFAULT '',
    feishu_app_id        TEXT DEFAULT '',
    feishu_chat_id       TEXT DEFAULT '',
    created_at           BIGINT,
    updated_at           BIGINT
);
CREATE UNIQUE INDEX IF NOT EXISTS idx_pricing_templates_name
    ON ops.pricing_templates(lower(name));

CREATE TABLE IF NOT EXISTS ops.notifications (
    username          TEXT NOT NULL,
    id                TEXT NOT NULL,
    type              TEXT NOT NULL,
    title             TEXT NOT NULL,
    description       TEXT,
    href              TEXT,
    created_at        BIGINT NOT NULL,
    read_at           BIGINT,
    acknowledged_at   BIGINT,
    hidden_at         BIGINT,
    updated_at        BIGINT NOT NULL,
    PRIMARY KEY (username, id)
);
CREATE INDEX IF NOT EXISTS idx_notifications_user_time
    ON ops.notifications(username, created_at DESC);

CREATE TABLE IF NOT EXISTS ops.notification_sync_state (
    username    TEXT NOT NULL,
    source      TEXT NOT NULL,
    cursor      BIGINT NOT NULL DEFAULT 0,
    updated_at  BIGINT NOT NULL,
    PRIMARY KEY (username, source)
);

CREATE TABLE IF NOT EXISTS ops.ai_providers (
    provider_id   TEXT PRIMARY KEY,
    name          TEXT NOT NULL,
    protocol      TEXT NOT NULL DEFAULT 'openai_compatible',
    base_url      TEXT NOT NULL,
    api_key_enc   BYTEA,
    enabled       BIGINT NOT NULL DEFAULT 1,
    config_json   TEXT NOT NULL DEFAULT '{}',
    created_at    BIGINT NOT NULL,
    updated_at    BIGINT NOT NULL
);

CREATE TABLE IF NOT EXISTS ops.ai_models (
    id                  BIGSERIAL PRIMARY KEY,
    provider_id         TEXT NOT NULL,
    model_key           TEXT NOT NULL,
    display_name        TEXT NOT NULL,
    context_window      BIGINT,
    max_output_tokens   BIGINT NOT NULL DEFAULT 4096,
    supports_vision     BIGINT NOT NULL DEFAULT 0,
    supports_json       BIGINT NOT NULL DEFAULT 1,
    input_price         DOUBLE PRECISION,
    output_price        DOUBLE PRECISION,
    currency            TEXT NOT NULL DEFAULT 'CNY',
    enabled             BIGINT NOT NULL DEFAULT 1,
    is_default          BIGINT NOT NULL DEFAULT 0,
    config_json         TEXT NOT NULL DEFAULT '{}',
    created_at          BIGINT NOT NULL,
    updated_at          BIGINT NOT NULL,
    UNIQUE(provider_id, model_key)
);
CREATE UNIQUE INDEX IF NOT EXISTS uq_ai_models_one_default
    ON ops.ai_models(is_default) WHERE is_default = 1;

CREATE TABLE IF NOT EXISTS ops.ai_model_routes (
    route_key   TEXT PRIMARY KEY,
    model_id    BIGINT,
    updated_at  BIGINT NOT NULL
);

CREATE TABLE IF NOT EXISTS ops.user_preferences (
    username          TEXT PRIMARY KEY,
    user_id           BIGINT,
    theme             TEXT NOT NULL DEFAULT 'system',
    language          TEXT NOT NULL DEFAULT 'system',
    timezone          TEXT NOT NULL DEFAULT 'Asia/Shanghai',
    task_notifications       BIGINT NOT NULL DEFAULT 1,
    recent_event_notifications BIGINT NOT NULL DEFAULT 1,
    updated_at        BIGINT NOT NULL
);

CREATE TABLE IF NOT EXISTS ops.sync_state (
    name       TEXT PRIMARY KEY,
    value      TEXT,
    updated_at BIGINT NOT NULL
);
"""


BUSINESS_DDL = """
CREATE SCHEMA IF NOT EXISTS business;

CREATE TABLE IF NOT EXISTS business."ai_calls" (
  "id" BIGINT, "request_id" TEXT NOT NULL, "epoch" BIGINT NOT NULL,
  "finished_at" BIGINT, "elapsed_ms" BIGINT, "source" TEXT NOT NULL,
  "endpoint" TEXT, "model" TEXT, "status" TEXT NOT NULL, "http_status" BIGINT,
  "attempts" BIGINT, "campaign_id" BIGINT, "conv_key" TEXT, "job_id" TEXT,
  "request_chars" BIGINT, "request_hash" TEXT, "request_json" TEXT,
  "response_text" TEXT, "response_content" TEXT, "usage_json" TEXT,
  "prompt_tokens" BIGINT, "completion_tokens" BIGINT, "total_tokens" BIGINT,
  "error" TEXT, "meta_json" TEXT,
  "provider_id" TEXT, "provider_name" TEXT, "model_config_id" BIGINT,
  "portal_user_id" BIGINT, "portal_username" TEXT,
  "estimated_cost" DOUBLE PRECISION, "currency" TEXT,
  PRIMARY KEY ("id")
);

CREATE TABLE IF NOT EXISTS business."ai_reviews" (
  "id" BIGINT, "epoch" BIGINT NOT NULL, "conv_key" TEXT, "conv_name" TEXT,
  "campaign_id" BIGINT, "reason" TEXT, "detail" TEXT, "status" TEXT,
  "note" TEXT, "resolved_at" BIGINT, PRIMARY KEY ("id")
);

CREATE TABLE IF NOT EXISTS business."ai_sessions" (
  "id" BIGINT, "campaign_id" BIGINT NOT NULL, "conv_key" TEXT NOT NULL,
  "conv_name" TEXT, "messages" TEXT, "summary" TEXT, "turns" BIGINT,
  "last_msg_key" TEXT, "updated_at" BIGINT, PRIMARY KEY ("id")
);

CREATE TABLE IF NOT EXISTS business."auto_replies" (
  "id" BIGINT, "epoch" BIGINT NOT NULL, "conv_key" TEXT, "conv_name" TEXT,
  "inbound_text" TEXT, "ai_relevant" BIGINT, "ai_action" TEXT, "ai_reply" TEXT,
  "missing" TEXT, "sent" BIGINT, "detail" TEXT, "msg_key" TEXT,
  "campaign_id" BIGINT, PRIMARY KEY ("id")
);

CREATE TABLE IF NOT EXISTS business."blocked_identities" (
  "campaign_id" BIGINT NOT NULL, "token" TEXT NOT NULL, "reason" TEXT,
  "updated_at" BIGINT NOT NULL, PRIMARY KEY ("campaign_id", "token")
);

CREATE TABLE IF NOT EXISTS business."campaign_collect_cursor" (
  "campaign_id" BIGINT, "cursor_conv_key" TEXT, "updated_at" BIGINT,
  PRIMARY KEY ("campaign_id")
);

CREATE TABLE IF NOT EXISTS business."campaign_preflights" (
  "campaign_id" BIGINT, "input_hash" TEXT, "status" TEXT, "summary" TEXT,
  "analysis_json" TEXT, "model" TEXT, "created_at" BIGINT, "updated_at" BIGINT,
  PRIMARY KEY ("campaign_id")
);

CREATE TABLE IF NOT EXISTS business."campaigns" (
  "id" BIGINT, "name" TEXT, "image_file" TEXT, "image_id" TEXT,
  "search_mode" TEXT DEFAULT 'image_keyword', "search_keyword" TEXT DEFAULT '',
  "search_url" TEXT DEFAULT '', "search_page_cursor" BIGINT DEFAULT 0,
  "phrase_id" TEXT, "phrase_text" TEXT, "status" TEXT, "stage" TEXT,
  "created_at" BIGINT, "updated_at" BIGINT, "note" TEXT, PRIMARY KEY ("id")
);

CREATE TABLE IF NOT EXISTS business."conversations" (
  "conv_key" TEXT, "name" TEXT NOT NULL, "peer" TEXT, "is_self" BIGINT,
  "cid_type" TEXT, "site" TEXT, "first_seen" BIGINT NOT NULL,
  "last_seen" BIGINT NOT NULL, "last_desc" TEXT, "ui_time" TEXT,
  "unread" TEXT, PRIMARY KEY ("conv_key")
);

CREATE TABLE IF NOT EXISTS business."events" (
  "id" BIGINT, "epoch" BIGINT NOT NULL, "iso" TEXT, "type" TEXT NOT NULL,
  "conv_key" TEXT, "conv" TEXT, "peer" TEXT, "sender" TEXT, "ui_time" TEXT,
  "text" TEXT, "descr" TEXT, "unread" TEXT, "target" TEXT,
  "processed_at" BIGINT, "status" TEXT, "campaign_id" BIGINT,
  "attempts" BIGINT, "next_try_at" BIGINT, PRIMARY KEY ("id")
);

CREATE TABLE IF NOT EXISTS business."heartbeats" (
  "id" BIGINT, "epoch" BIGINT NOT NULL, "ticks" BIGINT, "sessions" BIGINT,
  "inbound" BIGINT, "outbound" BIGINT, "conv_alerts" BIGINT, "errors" BIGINT,
  "reconnects" BIGINT, PRIMARY KEY ("id")
);

CREATE TABLE IF NOT EXISTS business."image_contacts" (
  "id" BIGINT, "epoch" BIGINT NOT NULL, "image_id" TEXT, "image_file" TEXT,
  "rank" BIGINT, "offer_id" TEXT, "shop_name" TEXT, "seller_nick" TEXT,
  "chat_uid" TEXT, "chat_url" TEXT, "status" TEXT, "detail" TEXT,
  "campaign_id" BIGINT, "conv_key" TEXT, "chat_peer" TEXT, PRIMARY KEY ("id")
);

CREATE TABLE IF NOT EXISTS business."image_library" (
  "id" BIGINT, "path" TEXT, "file_name" TEXT, "size" BIGINT, "hash" TEXT,
  "phrase_id" TEXT, "status" TEXT, "image_id" TEXT, "last_run_at" BIGINT,
  "note" TEXT, PRIMARY KEY ("id")
);

CREATE TABLE IF NOT EXISTS business."image_searches" (
  "id" BIGINT, "epoch" BIGINT NOT NULL, "image_file" TEXT, "image_id" TEXT,
  "method" TEXT, "card_count" BIGINT, "top_offer" TEXT, "top_price" TEXT,
  "result_url" TEXT, PRIMARY KEY ("id")
);

CREATE TABLE IF NOT EXISTS business."messages" (
  "id" BIGINT, "conv_key" TEXT NOT NULL, "conv_name" TEXT,
  "direction" TEXT NOT NULL, "sender" TEXT, "ui_time" TEXT,
  "msg_epoch" BIGINT, "text" TEXT, "fingerprint" TEXT NOT NULL,
  "captured_at" BIGINT NOT NULL, "source" TEXT, "image_url" TEXT,
  PRIMARY KEY ("id")
);

CREATE TABLE IF NOT EXISTS business."offer_prices" (
  "id" BIGINT, "image_id" TEXT, "offer_id" TEXT, "title" TEXT,
  "shop_name" TEXT, "seller_nick" TEXT, "page_price_raw" TEXT,
  "page_price_num" DOUBLE PRECISION, "moq" TEXT, "captured_at" BIGINT,
  "campaign_id" BIGINT, PRIMARY KEY ("id")
);

CREATE TABLE IF NOT EXISTS business."phrase_library" (
  "phrase_id" TEXT, "name" TEXT, "text" TEXT, "image_path" TEXT,
  "image_name" TEXT, "tags" TEXT, "enabled" BIGINT, "updated_at" BIGINT,
  "keyword" TEXT, PRIMARY KEY ("phrase_id")
);

CREATE TABLE IF NOT EXISTS business."phrase_sends" (
  "id" BIGINT, "epoch" BIGINT NOT NULL, "phrase_id" TEXT, "phrase_text" TEXT,
  "image_path" TEXT, "conv_key" TEXT, "conv_name" TEXT, "image_status" TEXT,
  "text_status" TEXT, "detail" TEXT, "offer_id" TEXT, "campaign_id" BIGINT,
  "fingerprint" TEXT, PRIMARY KEY ("id")
);

CREATE TABLE IF NOT EXISTS business."replies" (
  "id" BIGINT, "epoch" BIGINT NOT NULL, "conv_key" TEXT, "conv_name" TEXT,
  "inbound_text" TEXT, "rule_name" TEXT, "action" TEXT, "content" TEXT,
  "status" TEXT, "detail" TEXT, PRIMARY KEY ("id")
);

CREATE TABLE IF NOT EXISTS business."shop_locks" (
  "shop_key" TEXT, "conv_key" TEXT, "shop_name" TEXT, "campaign_id" BIGINT,
  "since" BIGINT, "until" BIGINT, "reason" TEXT, PRIMARY KEY ("shop_key")
);

CREATE TABLE IF NOT EXISTS business."supplier_quote_tiers" (
  "id" BIGINT, "campaign_id" BIGINT NOT NULL, "conv_key" TEXT NOT NULL,
  "tier_key" TEXT NOT NULL, "quantity_min" TEXT, "quantity_max" TEXT,
  "unit_price" TEXT, "unit_price_final" DOUBLE PRECISION, "price_basis" TEXT,
  "source_message_id" TEXT, "spec_json" TEXT, "updated_at" BIGINT,
  PRIMARY KEY ("id")
);

CREATE TABLE IF NOT EXISTS business."supplier_quotes" (
  "id" BIGINT, "phrase" TEXT, "product_image" TEXT, "supplier_wangwang" TEXT,
  "unit_price" TEXT, "moq" TEXT, "freight" TEXT, "sample_lead_time" TEXT,
  "bulk_lead_time" TEXT, "sample_fee_refundable" TEXT,
  "price_incl_sample_fee" TEXT, "remark" TEXT, "nda" TEXT, "defect_rate" TEXT,
  "conv_key" TEXT, "offer_id" TEXT, "status" TEXT, "raw_text" TEXT,
  "updated_at" BIGINT, "page_price" TEXT, "price_basis" TEXT,
  "unit_price_final" DOUBLE PRECISION, "campaign_id" BIGINT, "analysis" TEXT,
  "quote_source" TEXT, "not_doing_reason" TEXT, "handoff_contact" TEXT,
  "followup_round" BIGINT, "spec_json" TEXT, "price_source" TEXT,
  "defect_terms_confirmation" TEXT, PRIMARY KEY ("id")
);

CREATE TABLE IF NOT EXISTS business."task_contacts" (
  "id" BIGINT, "campaign_id" BIGINT NOT NULL, "conv_key" TEXT NOT NULL,
  "offer_id" TEXT, "shop_name" TEXT, "seller_nick" TEXT, "state" TEXT,
  "decision" TEXT, "inquiry_fingerprint" TEXT, "history_scanned_at" BIGINT,
  "last_sent_at" BIGINT, "last_inbound_at" BIGINT, "next_action_at" BIGINT,
  "attempts" BIGINT, "terminal_reason" TEXT, "created_at" BIGINT,
  "updated_at" BIGINT, PRIMARY KEY ("id")
);

CREATE INDEX IF NOT EXISTS idx_messages_conv_time
  ON business.messages(conv_key, COALESCE(msg_epoch, captured_at));
CREATE INDEX IF NOT EXISTS idx_messages_account_conv_time
  ON business.messages(
    account_id, conv_key, COALESCE(msg_epoch, captured_at) DESC
  );
CREATE INDEX IF NOT EXISTS idx_quotes_conv_campaign
  ON business.supplier_quotes(conv_key, campaign_id);
CREATE INDEX IF NOT EXISTS idx_quotes_campaign
  ON business.supplier_quotes(campaign_id, updated_at DESC);
CREATE INDEX IF NOT EXISTS idx_quotes_account_conv_campaign
  ON business.supplier_quotes(
    account_id, conv_key, campaign_id, updated_at DESC
  );
CREATE INDEX IF NOT EXISTS idx_events_status
  ON business.events(status, next_try_at);
CREATE INDEX IF NOT EXISTS idx_contacts_campaign
  ON business.task_contacts(campaign_id, updated_at DESC);
CREATE INDEX IF NOT EXISTS idx_contacts_account_campaign_conv
  ON business.task_contacts(account_id, campaign_id, conv_key);
CREATE INDEX IF NOT EXISTS idx_phrase_sends_account_campaign_conv
  ON business.phrase_sends(account_id, campaign_id, conv_key);
CREATE INDEX IF NOT EXISTS idx_offer_prices_account_offer
  ON business.offer_prices(account_id, offer_id, id DESC);
"""

BUSINESS_PRIMARY_KEYS = {
    "ai_calls": ("id",),
    "ai_reviews": ("id",),
    "ai_sessions": ("id",),
    "auto_replies": ("id",),
    "blocked_identities": ("campaign_id", "token"),
    "campaign_collect_cursor": ("campaign_id",),
    "campaigns": ("id",),
    "conversations": ("conv_key",),
    "events": ("id",),
    "heartbeats": ("id",),
    "image_contacts": ("id",),
    "image_library": ("id",),
    "image_searches": ("id",),
    "messages": ("id",),
    "offer_prices": ("id",),
    "phrase_library": ("phrase_id",),
    "phrase_sends": ("id",),
    "replies": ("id",),
    "shop_locks": ("shop_key",),
    "supplier_quote_tiers": ("id",),
    "supplier_quotes": ("id",),
    "task_contacts": ("id",),
}

_SCHEMA_MIGRATION_LOCK_ID = 7620261130


def ensure_system_schema(conn) -> None:
    # 多副本滚动启动时，所有 DDL 必须串行，否则 CREATE/ALTER 的操作顺序
    # 会在 PostgreSQL 中互相等待并触发 deadlock。
    conn.execute(
        "SELECT pg_advisory_xact_lock(%s)",
        (_SCHEMA_MIGRATION_LOCK_ID,),
    )
    conn.executescript(SYSTEM_DDL)
    conn.execute(
        "ALTER TABLE ops.pricing_templates "
        "ADD COLUMN IF NOT EXISTS search_mode TEXT NOT NULL DEFAULT 'image_keyword'"
    )
    conn.execute(
        "ALTER TABLE ops.pricing_templates "
        "ALTER COLUMN max_followups SET DEFAULT 5"
    )
    conn.execute(
        "ALTER TABLE ops.user_preferences "
        "ADD COLUMN IF NOT EXISTS timezone TEXT NOT NULL DEFAULT 'Asia/Shanghai'"
    )
    conn.execute(
        "ALTER TABLE ops.notifications "
        "ADD COLUMN IF NOT EXISTS category TEXT NOT NULL DEFAULT 'general'"
    )
    conn.execute(
        "ALTER TABLE ops.notifications "
        "ADD COLUMN IF NOT EXISTS hidden_at BIGINT"
    )
    conn.execute(
        "ALTER TABLE ops.campaign_metadata "
        "ADD COLUMN IF NOT EXISTS template_id BIGINT"
    )
    conn.execute(
        "ALTER TABLE ops.dsh_sessions "
        "ADD COLUMN IF NOT EXISTS title TEXT NOT NULL DEFAULT ''"
    )


def _primary_key_columns(conn, table: str) -> tuple[str, list[str]]:
    row = conn.execute(
        "SELECT c.conname, "
        "COALESCE(string_agg(a.attname, ',' ORDER BY u.ordinality), '') AS cols "
        "FROM pg_constraint c "
        "CROSS JOIN LATERAL unnest(c.conkey) WITH ORDINALITY u(attnum, ordinality) "
        "JOIN pg_attribute a ON a.attrelid=c.conrelid AND a.attnum=u.attnum "
        "WHERE c.conrelid=%s::regclass AND c.contype='p' "
        "GROUP BY c.conname",
        (f"{config.BUSINESS_DB_SCHEMA}.{table}",),
    ).fetchone()
    if not row:
        return "", []
    return str(row["conname"]), [x for x in str(row["cols"] or "").split(",") if x]


def ensure_business_account_schema(conn) -> None:
    """幂等补齐 account_id 与复合主键，用于已有数据库和开发环境。"""
    from . import config

    schema = config.BUSINESS_DB_SCHEMA
    for table, old_pk in BUSINESS_PRIMARY_KEYS.items():
        qtable = f'"{schema}"."{table}"'
        conn.execute(
            f"ALTER TABLE {qtable} ADD COLUMN IF NOT EXISTS account_id TEXT"
        )
        conn.execute(
            f"UPDATE {qtable} SET account_id='no1' "
            "WHERE account_id IS NULL OR account_id=''"
        )
        conn.execute(
            f"ALTER TABLE {qtable} ALTER COLUMN account_id SET DEFAULT 'no1'"
        )
        conn.execute(
            f"ALTER TABLE {qtable} ALTER COLUMN account_id SET NOT NULL"
        )
        pk_name, pk_cols = _primary_key_columns(conn, table)
        if pk_cols and "account_id" not in pk_cols:
            conn.execute(
                f"ALTER TABLE {qtable} DROP CONSTRAINT {pk_name}"
            )
            cols = ", ".join(
                ["account_id"] + [f'"{name}"' for name in old_pk]
            )
            conn.execute(f"ALTER TABLE {qtable} ADD PRIMARY KEY ({cols})")
        conn.execute(
            f'CREATE INDEX IF NOT EXISTS "idx_{table}_account" '
            f"ON {qtable}(account_id)"
        )


def ensure_business_schema(conn) -> None:
    conn.execute(
        "SELECT pg_advisory_xact_lock(%s)",
        (_SCHEMA_MIGRATION_LOCK_ID,),
    )
    conn.executescript(BUSINESS_DDL)
    for column, kind in (
        ("search_mode", "TEXT"),
        ("search_keyword", "TEXT"),
        ("search_url", "TEXT"),
        ("search_page_cursor", "BIGINT"),
    ):
        conn.execute(
            f"ALTER TABLE {config.BUSINESS_DB_SCHEMA}.campaigns "
            f"ADD COLUMN IF NOT EXISTS {column} {kind}"
        )
    conn.execute(
        f"UPDATE {config.BUSINESS_DB_SCHEMA}.campaigns "
        "SET search_mode='image_keyword' "
        "WHERE search_mode IS NULL OR search_mode=''"
    )
    conn.execute(
        f"UPDATE {config.BUSINESS_DB_SCHEMA}.campaigns "
        "SET search_keyword=COALESCE(search_keyword,''), "
        "search_url=COALESCE(search_url,''), "
        "search_page_cursor=COALESCE(search_page_cursor,0)"
    )
    for column, kind in (
        ("provider_id", "TEXT"),
        ("provider_name", "TEXT"),
        ("model_config_id", "BIGINT"),
        ("portal_user_id", "BIGINT"),
        ("portal_username", "TEXT"),
        ("estimated_cost", "DOUBLE PRECISION"),
        ("currency", "TEXT"),
    ):
        conn.execute(
            f"ALTER TABLE {config.BUSINESS_DB_SCHEMA}.ai_calls "
            f"ADD COLUMN IF NOT EXISTS {column} {kind}"
        )
    ensure_business_account_schema(conn)
