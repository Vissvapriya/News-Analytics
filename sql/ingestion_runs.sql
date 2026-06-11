-- =============================================================
-- GenAI-Powered Indian News Intelligence Platform
-- MIGRATION: ingestion_runs table  |  Stage 4
-- =============================================================
-- PURPOSE : Execution tracking table.
--           Every scheduler run writes one row here.
--           Enables monitoring, alerting, and dedup checks.
--           status: 'running' | 'success' | 'failed' | 'skipped'
-- =============================================================

CREATE TABLE IF NOT EXISTS ingestion_runs (
    id              SERIAL          PRIMARY KEY,
    run_id          TEXT            NOT NULL UNIQUE,     -- UUID per execution
    started_at      TIMESTAMPTZ     NOT NULL,
    finished_at     TIMESTAMPTZ,
    status          TEXT            NOT NULL DEFAULT 'running'
                        CHECK (status IN ('running','success','failed','skipped')),
    triggered_by    TEXT            NOT NULL DEFAULT 'scheduler', -- 'scheduler' | 'manual'
    newsapi_count   INTEGER         NOT NULL DEFAULT 0,
    gnews_count     INTEGER         NOT NULL DEFAULT 0,
    newsdata_count  INTEGER         NOT NULL DEFAULT 0,
    total_fetched   INTEGER         NOT NULL DEFAULT 0,
    total_inserted  INTEGER         NOT NULL DEFAULT 0,
    duration_s      NUMERIC(8,2),
    error_message   TEXT,
    host_name       TEXT
);

CREATE INDEX IF NOT EXISTS idx_ingestion_runs_started_at
    ON ingestion_runs (started_at DESC);

CREATE INDEX IF NOT EXISTS idx_ingestion_runs_status
    ON ingestion_runs (status, started_at DESC);
