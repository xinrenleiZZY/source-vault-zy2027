-- 0001 baseline：与 v1.0.0 线上库完全一致的结构（IF NOT EXISTS，可安全作用于既有库）
CREATE TABLE IF NOT EXISTS meta (
    key   TEXT PRIMARY KEY,
    value TEXT
);

CREATE TABLE IF NOT EXISTS shipment_items (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    shipment_id      TEXT NOT NULL,
    asin             TEXT NOT NULL,
    product_name     TEXT NOT NULL DEFAULT '',
    quantity         TEXT NOT NULL DEFAULT '',
    channel          TEXT NOT NULL DEFAULT '',
    tracking_numbers TEXT NOT NULL DEFAULT '',
    sailing_date     TEXT,
    eta_date         TEXT,
    inspection       TEXT NOT NULL DEFAULT '',
    source_file      TEXT NOT NULL DEFAULT '',
    first_seen_at    TEXT NOT NULL,
    last_updated_at  TEXT NOT NULL,
    UNIQUE (shipment_id, asin)
);
CREATE INDEX IF NOT EXISTS idx_shipment_items_asin
    ON shipment_items (asin);
CREATE INDEX IF NOT EXISTS idx_shipment_items_eta
    ON shipment_items (eta_date);
CREATE INDEX IF NOT EXISTS idx_shipment_items_shipment
    ON shipment_items (shipment_id);

-- 物流表原始行历史：每次 Excel 导入 / JSON 推送都追加一行，不做覆盖
CREATE TABLE IF NOT EXISTS logistics_history (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    shipment_id      TEXT NOT NULL,
    asin             TEXT NOT NULL,
    product_name     TEXT NOT NULL DEFAULT '',
    quantity         TEXT NOT NULL DEFAULT '',
    channel          TEXT NOT NULL DEFAULT '',
    tracking_numbers TEXT NOT NULL DEFAULT '',
    sailing_date     TEXT,
    eta_date         TEXT,
    inspection       TEXT NOT NULL DEFAULT '',
    source_file      TEXT NOT NULL DEFAULT '',
    capture_at       TEXT,
    created_at       TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_history_asin
    ON logistics_history (asin);
CREATE INDEX IF NOT EXISTS idx_history_shipment
    ON logistics_history (shipment_id);
CREATE INDEX IF NOT EXISTS idx_history_eta
    ON logistics_history (eta_date);
CREATE INDEX IF NOT EXISTS idx_history_source
    ON logistics_history (source_file);

CREATE TABLE IF NOT EXISTS import_batches (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    kind        TEXT NOT NULL DEFAULT 'excel',
    batch_id    TEXT,
    source      TEXT,
    started_at  TEXT NOT NULL,
    finished_at TEXT,
    status      TEXT NOT NULL DEFAULT 'running',
    total       INTEGER NOT NULL DEFAULT 0,
    inserted    INTEGER NOT NULL DEFAULT 0,
    updated     INTEGER NOT NULL DEFAULT 0,
    skipped     INTEGER NOT NULL DEFAULT 0,
    error       TEXT
);

CREATE TABLE IF NOT EXISTS push_batches (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    push_id     TEXT NOT NULL,
    source      TEXT NOT NULL,
    received_at TEXT NOT NULL,
    total       INTEGER NOT NULL DEFAULT 0,
    inserted    INTEGER NOT NULL DEFAULT 0,
    updated     INTEGER NOT NULL DEFAULT 0,
    rejected    INTEGER NOT NULL DEFAULT 0,
    UNIQUE (source, push_id)
);
