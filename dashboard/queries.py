"""Parameterised SQL queries for all dashboard pages."""

# ── Executive Overview ────────────────────────────────────────────────────────

KPI_METRICS = """
SELECT
    (SELECT COUNT(*) FROM news_enriched
     WHERE published_at::date BETWEEN :start_date AND :end_date) AS total_articles,
    (SELECT COUNT(DISTINCT topic_cluster) FROM news_enriched
     WHERE topic_cluster IS NOT NULL
       AND published_at::date BETWEEN :start_date AND :end_date) AS total_topics,
    (SELECT COUNT(DISTINCT source_name) FROM news_enriched
     WHERE published_at::date BETWEEN :start_date AND :end_date) AS total_sources,
    (SELECT COUNT(DISTINCT detected_state) FROM news_enriched
     WHERE detected_state IS NOT NULL
       AND published_at::date BETWEEN :start_date AND :end_date) AS total_states,
    (SELECT COUNT(*) FROM fact_emerging_topics
     WHERE status = 'emerging'
       AND detection_date BETWEEN :start_date AND :end_date) AS emerging_count
"""

TOP_TOPICS = """
SELECT topic_cluster, COUNT(*) AS article_count
FROM news_enriched
WHERE topic_cluster IS NOT NULL
  AND published_at::date BETWEEN :start_date AND :end_date
GROUP BY topic_cluster
ORDER BY article_count DESC
LIMIT 10
"""

CATEGORY_DISTRIBUTION = """
SELECT COALESCE(category, 'Uncategorised') AS category, COUNT(*) AS article_count
FROM news_enriched
WHERE published_at::date BETWEEN :start_date AND :end_date
GROUP BY category
ORDER BY article_count DESC
"""

STATE_COVERAGE = """
SELECT state_name, SUM(article_count) AS article_count,
       ROUND(AVG(avg_sentiment)::numeric, 3) AS avg_sentiment
FROM fact_state_trends
WHERE trend_date BETWEEN :start_date AND :end_date
GROUP BY state_name
ORDER BY article_count DESC
"""

TREND_TIMELINE = """
SELECT trend_date,
       SUM(article_count) AS total_articles,
       COUNT(DISTINCT topic_cluster) AS active_topics
FROM fact_topic_trends
WHERE trend_date BETWEEN :start_date AND :end_date
GROUP BY trend_date
ORDER BY trend_date
"""

TOP_PUBLISHERS = """
SELECT source_name,
       SUM(article_count) AS article_count,
       ROUND(AVG(avg_sentiment)::numeric, 3) AS avg_sentiment,
       MODE() WITHIN GROUP (ORDER BY top_category) AS dominant_category
FROM fact_source_coverage
WHERE coverage_date BETWEEN :start_date AND :end_date
GROUP BY source_name
ORDER BY article_count DESC
LIMIT 15
"""

# ── Trending Topics ─────────────────────────────────────────────────────────

TREND_LEADERBOARD = """
SELECT topic_cluster, article_count, avg_sentiment,
       growth_rate, trend_score, positive_count, negative_count, neutral_count
FROM fact_topic_trends
WHERE trend_date = :snapshot_date
ORDER BY trend_score DESC NULLS LAST
LIMIT 25
"""

TREND_HEATMAP = """
SELECT trend_date, topic_cluster, article_count, trend_score
FROM fact_topic_trends
WHERE trend_date BETWEEN :start_date AND :end_date
  AND topic_cluster IN (
      SELECT topic_cluster FROM fact_topic_trends
      WHERE trend_date = :end_date
      ORDER BY trend_score DESC NULLS LAST
      LIMIT 15
  )
ORDER BY trend_date, topic_cluster
"""

TOPIC_TIMELINE = """
SELECT trend_date, article_count, growth_rate, trend_score, avg_sentiment
FROM fact_topic_trends
WHERE topic_cluster = :topic
  AND trend_date BETWEEN :start_date AND :end_date
ORDER BY trend_date
"""

EMERGING_TOPICS = """
SELECT detection_date, topic_cluster, article_count, baseline_avg,
       growth_rate, trend_score, status, sample_headline, top_keywords, top_sources
FROM fact_emerging_topics
WHERE detection_date BETWEEN :start_date AND :end_date
ORDER BY detection_date DESC, trend_score DESC NULLS LAST
LIMIT 30
"""

TREND_MATRIX = """
SELECT trend_date, topic_cluster, article_count, avg_sentiment, growth_rate, trend_score
FROM fact_topic_trends
WHERE trend_date BETWEEN :start_date AND :end_date
ORDER BY trend_date DESC, trend_score DESC NULLS LAST
"""

TOPIC_ARTICLES = """
SELECT article_id, title, source_name, published_at, sentiment_label, detected_state
FROM news_enriched
WHERE topic_cluster = :topic
  AND published_at::date BETWEEN :start_date AND :end_date
ORDER BY published_at DESC
LIMIT 50
"""

TOPIC_LIST = """
SELECT DISTINCT topic_cluster
FROM fact_topic_trends
WHERE trend_date BETWEEN :start_date AND :end_date
  AND topic_cluster IS NOT NULL
ORDER BY topic_cluster
"""

# ── Category Analysis ─────────────────────────────────────────────────────────

CATEGORY_TIMESERIES = """
SELECT trend_date, category, article_count, source_count,
       avg_sentiment, growth_rate, prev_day_count
FROM fact_category_trends
WHERE trend_date BETWEEN :start_date AND :end_date
ORDER BY trend_date, category
"""

CATEGORY_RANKINGS = """
SELECT category, article_count, source_count, avg_sentiment, growth_rate,
       RANK() OVER (ORDER BY article_count DESC) AS volume_rank,
       RANK() OVER (ORDER BY growth_rate DESC NULLS LAST) AS growth_rank
FROM fact_category_trends
WHERE trend_date = :snapshot_date
ORDER BY article_count DESC
"""

CATEGORY_SHARE = """
SELECT category, article_count,
       ROUND(100.0 * article_count / SUM(article_count) OVER (), 1) AS share_pct
FROM fact_category_trends
WHERE trend_date = :snapshot_date
ORDER BY article_count DESC
"""

# ── State Analysis ────────────────────────────────────────────────────────────

STATE_TOTALS = """
SELECT state_name, SUM(article_count) AS article_count,
       ROUND(AVG(avg_sentiment)::numeric, 3) AS avg_sentiment
FROM fact_state_trends
WHERE trend_date BETWEEN :start_date AND :end_date
GROUP BY state_name
ORDER BY article_count DESC
"""

STATE_RANKINGS = """
SELECT state_name, article_count, growth_rate, avg_sentiment, top_topic, category_breakdown
FROM fact_state_trends
WHERE trend_date = :snapshot_date
ORDER BY article_count DESC
"""

STATE_TIMESERIES = """
SELECT trend_date, state_name, article_count, growth_rate
FROM fact_state_trends
WHERE state_name = :state
  AND trend_date BETWEEN :start_date AND :end_date
ORDER BY trend_date
"""

STATE_TOP_TOPICS = """
SELECT topic_cluster, COUNT(*) AS article_count
FROM news_enriched
WHERE detected_state = :state
  AND topic_cluster IS NOT NULL
  AND published_at::date BETWEEN :start_date AND :end_date
GROUP BY topic_cluster
ORDER BY article_count DESC
LIMIT 10
"""

STATE_HEATMAP = """
SELECT trend_date, state_name, article_count
FROM fact_state_trends
WHERE trend_date BETWEEN :start_date AND :end_date
ORDER BY trend_date, state_name
"""

# ── Publisher Analysis ────────────────────────────────────────────────────────

PUBLISHER_RANKINGS = """
SELECT source_name,
       SUM(article_count) AS article_count,
       ROUND(AVG(category_count)::numeric, 1) AS avg_category_breadth,
       ROUND(AVG(avg_sentiment)::numeric, 3) AS avg_sentiment,
       MODE() WITHIN GROUP (ORDER BY top_category) AS dominant_category,
       MODE() WITHIN GROUP (ORDER BY top_topic) AS dominant_topic
FROM fact_source_coverage
WHERE coverage_date BETWEEN :start_date AND :end_date
GROUP BY source_name
ORDER BY article_count DESC
"""

PUBLISHER_TREEMAP = """
SELECT source_name, SUM(article_count) AS article_count,
       ROUND(AVG(avg_sentiment)::numeric, 3) AS avg_sentiment
FROM fact_source_coverage
WHERE coverage_date BETWEEN :start_date AND :end_date
GROUP BY source_name
ORDER BY article_count DESC
LIMIT 30
"""

PUBLISHER_TRENDS = """
SELECT coverage_date, source_name, article_count, category_count, avg_sentiment
FROM fact_source_coverage
WHERE source_name = ANY(:sources)
  AND coverage_date BETWEEN :start_date AND :end_date
ORDER BY coverage_date, source_name
"""

TOPIC_OWNERSHIP = """
SELECT source_name, topic_cluster, COUNT(*) AS article_count
FROM news_enriched
WHERE published_at::date BETWEEN :start_date AND :end_date
  AND topic_cluster IS NOT NULL
GROUP BY source_name, topic_cluster
ORDER BY article_count DESC
"""

CONCENTRATION_TREND = """
WITH daily AS (
    SELECT coverage_date, SUM(article_count) AS ecosystem_total
    FROM fact_source_coverage
    WHERE coverage_date BETWEEN :start_date AND :end_date
    GROUP BY coverage_date
),
top5 AS (
    SELECT coverage_date, SUM(article_count) AS top5_total
    FROM (
        SELECT coverage_date, source_name, article_count,
               RANK() OVER (PARTITION BY coverage_date ORDER BY article_count DESC) AS rnk
        FROM fact_source_coverage
        WHERE coverage_date BETWEEN :start_date AND :end_date
    ) sub
    WHERE rnk <= 5
    GROUP BY coverage_date
)
SELECT d.coverage_date, d.ecosystem_total, t.top5_total,
       ROUND(100.0 * t.top5_total / NULLIF(d.ecosystem_total, 0), 1) AS top5_share_pct
FROM daily d
JOIN top5 t ON d.coverage_date = t.coverage_date
ORDER BY d.coverage_date
"""

PUBLISHER_LIST = """
SELECT DISTINCT source_name
FROM fact_source_coverage
WHERE coverage_date BETWEEN :start_date AND :end_date
ORDER BY source_name
"""
