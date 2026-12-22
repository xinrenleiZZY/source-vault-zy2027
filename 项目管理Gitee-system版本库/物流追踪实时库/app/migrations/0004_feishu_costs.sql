-- 0004 飞书成本表：原样字段快照 + 动态字段索引 + 同步批次
CREATE TABLE IF NOT EXISTS cost_sync_runs (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    trigger_type    TEXT NOT NULL DEFAULT 'scheduled',
    status          TEXT NOT NULL DEFAULT 'running',
    started_at      TEXT NOT NULL,
    finished_at     TEXT,
    source_total    INTEGER NOT NULL DEFAULT 0,
    stored_total    INTEGER NOT NULL DEFAULT 0,
    inserted        INTEGER NOT NULL DEFAULT 0,
    updated         INTEGER NOT NULL DEFAULT 0,
    unchanged       INTEGER NOT NULL DEFAULT 0,
    removed         INTEGER NOT NULL DEFAULT 0,
    error           TEXT,
    run_id          TEXT NOT NULL DEFAULT ''
);

CREATE INDEX IF NOT EXISTS idx_cost_sync_runs_started
    ON cost_sync_runs (started_at DESC);

-- fields_json 保留飞书返回的全部字段名和原始值；record_json 保留整条原始记录。
CREATE TABLE IF NOT EXISTS cost_records (
    record_id       TEXT PRIMARY KEY,
    fields_json     TEXT NOT NULL,
    record_json     TEXT NOT NULL,
    content_hash    TEXT NOT NULL,
    first_seen_at   TEXT NOT NULL,
    last_updated_at TEXT NOT NULL,
    synced_at       TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_cost_records_updated
    ON cost_records (last_updated_at DESC);

-- 动态字段索引。字段名不写死，飞书新增/改名后下一次同步自动跟进。
CREATE TABLE IF NOT EXISTS cost_field_values (
    record_id       TEXT NOT NULL,
    field_name      TEXT NOT NULL,
    text_value      TEXT NOT NULL DEFAULT '',
    raw_value_json  TEXT NOT NULL,
    PRIMARY KEY (record_id, field_name),
    FOREIGN KEY (record_id) REFERENCES cost_records(record_id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_cost_field_values_lookup
    ON cost_field_values (field_name, text_value);

CREATE TABLE IF NOT EXISTS cost_fields (
    field_name      TEXT PRIMARY KEY,
    field_type      INTEGER NOT NULL DEFAULT 0,
    ui_type         TEXT NOT NULL DEFAULT '',
    property_json   TEXT NOT NULL DEFAULT '{}',
    field_order     INTEGER NOT NULL DEFAULT 0,
    updated_at      TEXT NOT NULL
);
