-- 0003 数据请求审计：记录下游系统何时、以什么条件成功获取了全量数据
CREATE TABLE IF NOT EXISTS data_requests (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    kind         TEXT NOT NULL,
    endpoint     TEXT NOT NULL,
    requested_at TEXT NOT NULL,
    client_ip    TEXT NOT NULL DEFAULT '',
    user_agent   TEXT NOT NULL DEFAULT '',
    earliest_only INTEGER NOT NULL DEFAULT 0,
    start_date   TEXT,
    end_date     TEXT,
    upcoming_only INTEGER NOT NULL DEFAULT 0,
    total        INTEGER NOT NULL DEFAULT 0,
    status       TEXT NOT NULL DEFAULT 'success',
    run_id       TEXT NOT NULL DEFAULT '',
    logic_version TEXT NOT NULL DEFAULT ''
);

CREATE INDEX IF NOT EXISTS idx_data_requests_requested_at
    ON data_requests (requested_at DESC);
CREATE INDEX IF NOT EXISTS idx_data_requests_kind
    ON data_requests (kind, requested_at DESC);
