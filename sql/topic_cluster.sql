-- =============================================================
-- GenAI-Powered Indian News Intelligence Platform
-- MIGRATION: topic_cluster table  |  Stage 7
-- =============================================================
-- PURPOSE : Stores per-article topic cluster assignment.
--           Rebuilt on every clustering run (truncate + insert).
--           article_id is unique — safe for idempotent upserts.
-- =============================================================

CREATE TABLE IF NOT EXISTS topic_cluster (
    id               SERIAL       PRIMARY KEY,
    article_id       TEXT         NOT NULL UNIQUE,
    topic_id         INTEGER      NOT NULL,          -- numeric cluster id (-1 = noise)
    topic_label      TEXT         NOT NULL,          -- human-readable label
    cluster_size     INTEGER      NOT NULL DEFAULT 1,
    similarity_score NUMERIC(6,4),                   -- cosine sim to cluster centroid
    assigned_at      TIMESTAMPTZ  NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_topic_cluster_topic_id
    ON topic_cluster (topic_id);

CREATE INDEX IF NOT EXISTS idx_topic_cluster_topic_label
    ON topic_cluster (topic_label);

CREATE INDEX IF NOT EXISTS idx_topic_cluster_assigned_at
    ON topic_cluster (assigned_at DESC);
