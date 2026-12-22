-- 0002 审计字段：run_id / logic_version / 批次状态可判定（CR-7.3、CR-9.1）
ALTER TABLE shipment_items  ADD COLUMN run_id         TEXT NOT NULL DEFAULT '';
ALTER TABLE logistics_history ADD COLUMN run_id       TEXT NOT NULL DEFAULT '';

ALTER TABLE import_batches  ADD COLUMN run_id         TEXT NOT NULL DEFAULT '';
ALTER TABLE import_batches  ADD COLUMN logic_version  TEXT NOT NULL DEFAULT '';
ALTER TABLE import_batches  ADD COLUMN warnings       INTEGER NOT NULL DEFAULT 0;

ALTER TABLE push_batches    ADD COLUMN run_id         TEXT NOT NULL DEFAULT '';
ALTER TABLE push_batches    ADD COLUMN logic_version  TEXT NOT NULL DEFAULT '';
ALTER TABLE push_batches    ADD COLUMN accepted       INTEGER NOT NULL DEFAULT 0;
ALTER TABLE push_batches    ADD COLUMN status         TEXT NOT NULL DEFAULT 'success';
ALTER TABLE push_batches    ADD COLUMN error          TEXT;
ALTER TABLE push_batches    ADD COLUMN finished_at    TEXT;
