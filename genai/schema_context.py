"""Warehouse schema descriptions for Gemini Text-to-SQL prompts."""

WAREHOUSE_SCHEMA = """
TABLE news_enriched (
  article_id TEXT PRIMARY KEY,
  title TEXT NOT NULL,
  category TEXT,
  source_name TEXT NOT NULL,
  published_at TIMESTAMPTZ NOT NULL,
  keywords JSONB,
  entities_people JSONB,
  entities_orgs JSONB,
  entities_locations JSONB,
  detected_state TEXT,
  detected_city TEXT,
  topic_cluster TEXT,
  topic_cluster_id INTEGER,
  sentiment_label TEXT CHECK (sentiment_label IN ('positive','negative','neutral')),
  sentiment_score NUMERIC(5,4),
  enriched_at TIMESTAMPTZ
)

TABLE fact_topic_trends (
  trend_date DATE NOT NULL,
  topic_cluster TEXT NOT NULL,
  article_count INTEGER,
  avg_sentiment NUMERIC(5,4),
  positive_count INTEGER,
  negative_count INTEGER,
  neutral_count INTEGER,
  prev_day_count INTEGER,
  growth_rate NUMERIC(8,4),
  trend_score NUMERIC(10,4),
  UNIQUE (trend_date, topic_cluster)
)

TABLE fact_category_trends (
  trend_date DATE NOT NULL,
  category TEXT NOT NULL,
  article_count INTEGER,
  source_count INTEGER,
  avg_sentiment NUMERIC(5,4),
  prev_day_count INTEGER,
  growth_rate NUMERIC(8,4),
  UNIQUE (trend_date, category)
)

TABLE fact_state_trends (
  trend_date DATE NOT NULL,
  state_name TEXT NOT NULL,
  article_count INTEGER,
  category_breakdown JSONB,
  avg_sentiment NUMERIC(5,4),
  top_topic TEXT,
  prev_day_count INTEGER,
  growth_rate NUMERIC(8,4),
  UNIQUE (trend_date, state_name)
)

TABLE fact_source_coverage (
  coverage_date DATE NOT NULL,
  source_name TEXT NOT NULL,
  article_count INTEGER,
  category_count INTEGER,
  avg_sentiment NUMERIC(5,4),
  top_category TEXT,
  top_topic TEXT,
  UNIQUE (coverage_date, source_name)
)

TABLE fact_entity_mentions (
  mention_date DATE NOT NULL,
  entity_name TEXT NOT NULL,
  entity_type TEXT CHECK (entity_type IN ('person','org','location')),
  mention_count INTEGER,
  article_count INTEGER,
  associated_topics JSONB,
  avg_sentiment NUMERIC(5,4),
  prev_day_count INTEGER,
  growth_rate NUMERIC(8,4),
  UNIQUE (mention_date, entity_name, entity_type)
)

TABLE fact_emerging_topics (
  detection_date DATE NOT NULL,
  topic_cluster TEXT NOT NULL,
  article_count INTEGER,
  baseline_avg NUMERIC(8,2),
  growth_rate NUMERIC(8,4),
  trend_score NUMERIC(10,4),
  status TEXT CHECK (status IN ('emerging','trending','declining')),
  top_keywords JSONB,
  top_sources JSONB,
  sample_headline TEXT,
  UNIQUE (detection_date, topic_cluster)
)

TABLE topic_cluster (
  article_id TEXT PRIMARY KEY,
  topic_id INTEGER NOT NULL,
  topic_label TEXT NOT NULL,
  cluster_size INTEGER,
  similarity_score NUMERIC(6,4),
  assigned_at TIMESTAMPTZ
)
"""

ALLOWED_TABLES = {
    "news_enriched",
    "fact_topic_trends",
    "fact_category_trends",
    "fact_state_trends",
    "fact_source_coverage",
    "fact_entity_mentions",
    "fact_emerging_topics",
    "topic_cluster",
}
