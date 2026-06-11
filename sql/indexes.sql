-- =============================================================
-- GenAI-Powered Indian News Intelligence Platform
-- INDEXES  |  Stage 2
-- Target: PostgreSQL  |  Database: news_warehouse
-- =============================================================
-- Naming convention:
--   idx_<table>_<column(s)>
-- =============================================================


-- =============================================================
-- raw_news
-- =============================================================

-- Lookup by ingestion time (deduplication windows, reprocessing)
CREATE INDEX IF NOT EXISTS idx_raw_news_ingested_at
    ON raw_news (ingested_at DESC);

-- Filter by API source for source-specific reprocessing
CREATE INDEX IF NOT EXISTS idx_raw_news_api_source
    ON raw_news (api_source);

-- Filter by publication date (incremental cleaning jobs)
CREATE INDEX IF NOT EXISTS idx_raw_news_published_at
    ON raw_news (published_at DESC);


-- =============================================================
-- clean_news
-- =============================================================

-- Most common filter in the NLP pipeline
CREATE INDEX IF NOT EXISTS idx_clean_news_published_at
    ON clean_news (published_at DESC);

-- Source-level queries from dashboards
CREATE INDEX IF NOT EXISTS idx_clean_news_source_name
    ON clean_news (source_name);

-- Category filtering
CREATE INDEX IF NOT EXISTS idx_clean_news_category
    ON clean_news (category);

-- Cleaning pipeline: process only articles with content
CREATE INDEX IF NOT EXISTS idx_clean_news_has_content
    ON clean_news (has_content);


-- =============================================================
-- news_enriched
-- =============================================================

-- Core analytics filter — date range queries
CREATE INDEX IF NOT EXISTS idx_enriched_published_at
    ON news_enriched (published_at DESC);

-- Dashboards and fact-table builder both group by topic
CREATE INDEX IF NOT EXISTS idx_enriched_topic_cluster
    ON news_enriched (topic_cluster);

-- State analytics page in Power BI / Streamlit
CREATE INDEX IF NOT EXISTS idx_enriched_detected_state
    ON news_enriched (detected_state);

-- Category breakdown charts
CREATE INDEX IF NOT EXISTS idx_enriched_category
    ON news_enriched (category);

-- Source coverage reports
CREATE INDEX IF NOT EXISTS idx_enriched_source_name
    ON news_enriched (source_name);

-- Sentiment filtering
CREATE INDEX IF NOT EXISTS idx_enriched_sentiment_label
    ON news_enriched (sentiment_label);

-- Composite: topic × date — the primary fact-table build query
CREATE INDEX IF NOT EXISTS idx_enriched_topic_date
    ON news_enriched (topic_cluster, published_at DESC);

-- Composite: state × date — geo dashboard queries
CREATE INDEX IF NOT EXISTS idx_enriched_state_date
    ON news_enriched (detected_state, published_at DESC);

-- Composite: category × date
CREATE INDEX IF NOT EXISTS idx_enriched_category_date
    ON news_enriched (category, published_at DESC);

-- GIN index on keywords JSONB for keyword-search queries
CREATE INDEX IF NOT EXISTS idx_enriched_keywords_gin
    ON news_enriched USING GIN (keywords);

-- GIN index on people entities
CREATE INDEX IF NOT EXISTS idx_enriched_entities_people_gin
    ON news_enriched USING GIN (entities_people);

-- GIN index on org entities
CREATE INDEX IF NOT EXISTS idx_enriched_entities_orgs_gin
    ON news_enriched USING GIN (entities_orgs);


-- =============================================================
-- fact_topic_trends
-- =============================================================

-- Primary dashboard query: topic time-series
CREATE INDEX IF NOT EXISTS idx_ftt_topic_date
    ON fact_topic_trends (topic_cluster, trend_date DESC);

-- Leaderboard: top topics on a given date
CREATE INDEX IF NOT EXISTS idx_ftt_date_count
    ON fact_topic_trends (trend_date DESC, article_count DESC);

-- Emerging story detection: high trend_score
CREATE INDEX IF NOT EXISTS idx_ftt_trend_score
    ON fact_topic_trends (trend_score DESC);


-- =============================================================
-- fact_category_trends
-- =============================================================

CREATE INDEX IF NOT EXISTS idx_fct_category_date
    ON fact_category_trends (category, trend_date DESC);

CREATE INDEX IF NOT EXISTS idx_fct_date_count
    ON fact_category_trends (trend_date DESC, article_count DESC);


-- =============================================================
-- fact_state_trends
-- =============================================================

-- Geo map: all states on a date
CREATE INDEX IF NOT EXISTS idx_fst_date
    ON fact_state_trends (trend_date DESC);

-- State time-series drill-down
CREATE INDEX IF NOT EXISTS idx_fst_state_date
    ON fact_state_trends (state_name, trend_date DESC);

-- Growth rate leaderboard
CREATE INDEX IF NOT EXISTS idx_fst_growth_rate
    ON fact_state_trends (growth_rate DESC);


-- =============================================================
-- fact_source_coverage
-- =============================================================

CREATE INDEX IF NOT EXISTS idx_fsc_source_date
    ON fact_source_coverage (source_name, coverage_date DESC);

CREATE INDEX IF NOT EXISTS idx_fsc_date_count
    ON fact_source_coverage (coverage_date DESC, article_count DESC);


-- =============================================================
-- fact_entity_mentions
-- =============================================================

-- Entity time-series
CREATE INDEX IF NOT EXISTS idx_fem_entity_date
    ON fact_entity_mentions (entity_name, mention_date DESC);

-- Filter by entity type
CREATE INDEX IF NOT EXISTS idx_fem_type_date
    ON fact_entity_mentions (entity_type, mention_date DESC);

-- Top entities on a date
CREATE INDEX IF NOT EXISTS idx_fem_date_count
    ON fact_entity_mentions (mention_date DESC, mention_count DESC);

-- Growth leaderboard for entity spotlight
CREATE INDEX IF NOT EXISTS idx_fem_growth_rate
    ON fact_entity_mentions (growth_rate DESC);


-- =============================================================
-- fact_emerging_topics
-- =============================================================

-- Current emerging topics (most recent detection)
CREATE INDEX IF NOT EXISTS idx_fet_date_score
    ON fact_emerging_topics (detection_date DESC, trend_score DESC);

-- Filter by status
CREATE INDEX IF NOT EXISTS idx_fet_status
    ON fact_emerging_topics (status, detection_date DESC);
