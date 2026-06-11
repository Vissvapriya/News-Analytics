-- =============================================================
-- GenAI-Powered Indian News Intelligence Platform
-- DATABASE SCHEMA  |  Stage 2
-- Target: PostgreSQL  |  Database: news_warehouse
-- =============================================================
-- TABLE CREATION ORDER (dependency-safe):
--   1. raw_news
--   2. clean_news
--   3. news_enriched
--   4. fact_topic_trends
--   5. fact_category_trends
--   6. fact_state_trends
--   7. fact_source_coverage
--   8. fact_entity_mentions
--   9. fact_emerging_topics
-- =============================================================

-- -------------------------------------------------------------
-- 1. raw_news
-- PURPOSE : Append-only landing zone.
--           Stores every article exactly as received after
--           schema standardisation across all three APIs.
--           Never updated — only inserted.
--           Source-of-truth for reprocessing.
-- -------------------------------------------------------------
CREATE TABLE IF NOT EXISTS raw_news (
    article_id      TEXT        PRIMARY KEY,          -- SHA-256 of (source + url)
    title           TEXT        NOT NULL,
    description     TEXT,
    content         TEXT,
    source_name     TEXT        NOT NULL,
    source_url      TEXT,
    author          TEXT,
    url             TEXT        NOT NULL,
    published_at    TIMESTAMPTZ NOT NULL,
    category        TEXT,
    country         TEXT        DEFAULT 'in',
    language        TEXT        DEFAULT 'en',
    ingested_at     TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    api_source      TEXT        NOT NULL              -- 'newsapi' | 'gnews' | 'newsdata' | 'rss'
);


-- -------------------------------------------------------------
-- 2. clean_news
-- PURPOSE : Quality-controlled layer.
--           Duplicates removed, nulls handled, categories
--           standardised, timestamps normalised to UTC.
--           Base table for all NLP work.
-- -------------------------------------------------------------
CREATE TABLE IF NOT EXISTS clean_news (
    article_id      TEXT        PRIMARY KEY,          -- preserved from raw_news
    title           TEXT        NOT NULL,
    description     TEXT,
    content         TEXT,
    source_name     TEXT        NOT NULL,
    source_url      TEXT,
    author          TEXT,
    url             TEXT        NOT NULL,
    published_at    TIMESTAMPTZ NOT NULL,
    category        TEXT,
    country         TEXT        NOT NULL DEFAULT 'in',
    language        TEXT        NOT NULL DEFAULT 'en',
    cleaned_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    -- quality flags
    has_content     BOOLEAN     NOT NULL DEFAULT FALSE,
    is_duplicate    BOOLEAN     NOT NULL DEFAULT FALSE
);


-- -------------------------------------------------------------
-- 3. news_enriched
-- PURPOSE : NLP output — one row per clean article.
--           Drives all analytics dashboards and fact tables.
--           Stores structured scalar NLP fields + flexible
--           JSONB arrays for multi-value outputs (entities,
--           keywords) to avoid a separate junction table
--           until the volume demands normalisation.
-- -------------------------------------------------------------
CREATE TABLE IF NOT EXISTS news_enriched (
    article_id          TEXT        PRIMARY KEY,
    title               TEXT        NOT NULL,
    category            TEXT,
    source_name         TEXT        NOT NULL,
    published_at        TIMESTAMPTZ NOT NULL,
    -- NLP outputs
    keywords            JSONB,                        -- ["inflation","rbi","repo rate"]
    entities_people     JSONB,                        -- ["Narendra Modi","Rahul Gandhi"]
    entities_orgs       JSONB,                        -- ["ISRO","Reliance"]
    entities_locations  JSONB,                        -- ["Mumbai","Delhi"]
    detected_state      TEXT,                         -- normalised Indian state name
    detected_city       TEXT,
    topic_cluster       TEXT,                         -- assigned topic label
    topic_cluster_id    INTEGER,                      -- numeric cluster id from model
    sentiment_label     TEXT        CHECK (sentiment_label IN ('positive','negative','neutral')),
    sentiment_score     NUMERIC(5,4),                 -- -1.0 to 1.0
    embedding_model     TEXT,                         -- model used for clustering
    enriched_at         TIMESTAMPTZ NOT NULL DEFAULT NOW()
);


-- -------------------------------------------------------------
-- 4. fact_topic_trends
-- PURPOSE : Daily article volume per topic cluster.
--           Answers: "What topics are trending? How fast are
--           they growing day-over-day?"
--           Pre-aggregated — no GROUP BY needed in dashboards.
-- -------------------------------------------------------------
CREATE TABLE IF NOT EXISTS fact_topic_trends (
    id                  SERIAL      PRIMARY KEY,
    trend_date          DATE        NOT NULL,
    topic_cluster       TEXT        NOT NULL,
    article_count       INTEGER     NOT NULL DEFAULT 0,
    avg_sentiment       NUMERIC(5,4),
    positive_count      INTEGER     NOT NULL DEFAULT 0,
    negative_count      INTEGER     NOT NULL DEFAULT 0,
    neutral_count       INTEGER     NOT NULL DEFAULT 0,
    prev_day_count      INTEGER,                      -- populated by trend_detection.py
    growth_rate         NUMERIC(8,4),                 -- (today - prev) / prev * 100
    trend_score         NUMERIC(10,4),                -- growth_rate × article_count
    computed_at         TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (trend_date, topic_cluster)
);


-- -------------------------------------------------------------
-- 5. fact_category_trends
-- PURPOSE : Daily article volume per editorial category
--           (politics, sports, business, tech …).
--           Answers: "Which categories dominate coverage?"
-- -------------------------------------------------------------
CREATE TABLE IF NOT EXISTS fact_category_trends (
    id                  SERIAL      PRIMARY KEY,
    trend_date          DATE        NOT NULL,
    category            TEXT        NOT NULL,
    article_count       INTEGER     NOT NULL DEFAULT 0,
    source_count        INTEGER     NOT NULL DEFAULT 0,  -- distinct sources covering category
    avg_sentiment       NUMERIC(5,4),
    prev_day_count      INTEGER,
    growth_rate         NUMERIC(8,4),
    computed_at         TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (trend_date, category)
);


-- -------------------------------------------------------------
-- 6. fact_state_trends
-- PURPOSE : Daily article volume per Indian state.
--           Answers: "Which states generate the most news?
--           Which are growing fastest?"
--           Powers the geo / choropleth map in Power BI.
-- -------------------------------------------------------------
CREATE TABLE IF NOT EXISTS fact_state_trends (
    id                  SERIAL      PRIMARY KEY,
    trend_date          DATE        NOT NULL,
    state_name          TEXT        NOT NULL,
    article_count       INTEGER     NOT NULL DEFAULT 0,
    category_breakdown  JSONB,                        -- e.g. {"politics": 12, "sports": 4}
    avg_sentiment       NUMERIC(5,4),
    top_topic           TEXT,
    prev_day_count      INTEGER,
    growth_rate         NUMERIC(8,4),
    computed_at         TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (trend_date, state_name)
);


-- -------------------------------------------------------------
-- 7. fact_source_coverage
-- PURPOSE : Daily contribution metrics per news source.
--           Answers: "Which publishers cover the most? Do some
--           sources dominate specific categories?"
-- -------------------------------------------------------------
CREATE TABLE IF NOT EXISTS fact_source_coverage (
    id                  SERIAL      PRIMARY KEY,
    coverage_date       DATE        NOT NULL,
    source_name         TEXT        NOT NULL,
    article_count       INTEGER     NOT NULL DEFAULT 0,
    category_count      INTEGER     NOT NULL DEFAULT 0,   -- distinct categories covered
    avg_sentiment       NUMERIC(5,4),
    top_category        TEXT,
    top_topic           TEXT,
    computed_at         TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (coverage_date, source_name)
);


-- -------------------------------------------------------------
-- 8. fact_entity_mentions
-- PURPOSE : Daily mention frequency per named entity.
--           Answers: "Which people / orgs / places appear most?
--           Which entities are rising in frequency?"
--           entity_type: 'person' | 'org' | 'location'
-- -------------------------------------------------------------
CREATE TABLE IF NOT EXISTS fact_entity_mentions (
    id                  SERIAL      PRIMARY KEY,
    mention_date        DATE        NOT NULL,
    entity_name         TEXT        NOT NULL,
    entity_type         TEXT        NOT NULL CHECK (entity_type IN ('person','org','location')),
    mention_count       INTEGER     NOT NULL DEFAULT 0,
    article_count       INTEGER     NOT NULL DEFAULT 0,   -- distinct articles
    associated_topics   JSONB,                            -- top co-occurring topics
    avg_sentiment       NUMERIC(5,4),
    prev_day_count      INTEGER,
    growth_rate         NUMERIC(8,4),
    computed_at         TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (mention_date, entity_name, entity_type)
);


-- -------------------------------------------------------------
-- 9. fact_emerging_topics
-- PURPOSE : Captures topics that cross an emergence threshold
--           — i.e., articles spiked significantly in the last
--           24-72 hours compared to their baseline.
--           Answers: "What breaking / emerging stories should
--           I pay attention to right now?"
--           status: 'emerging' | 'trending' | 'declining'
-- -------------------------------------------------------------
CREATE TABLE IF NOT EXISTS fact_emerging_topics (
    id                  SERIAL      PRIMARY KEY,
    detection_date      DATE        NOT NULL,
    topic_cluster       TEXT        NOT NULL,
    article_count       INTEGER     NOT NULL DEFAULT 0,
    baseline_avg        NUMERIC(8,2),                     -- 7-day rolling average
    growth_rate         NUMERIC(8,4),
    trend_score         NUMERIC(10,4),
    status              TEXT        NOT NULL CHECK (status IN ('emerging','trending','declining')),
    top_keywords        JSONB,                            -- top 5 keywords for this topic
    top_sources         JSONB,                            -- top 3 sources covering it
    sample_headline     TEXT,                             -- one representative headline
    computed_at         TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (detection_date, topic_cluster)
);
