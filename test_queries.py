"""Test the queries used in dashboards."""
from database.database_manager import DatabaseManager
from datetime import datetime, timedelta

dm = DatabaseManager()

# Get date range
today = datetime.now().date()
start_date = today - timedelta(days=30)

params = {
    'start_date': start_date,
    'end_date': today
}

# Test KPI query
query = """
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

result = dm.fetch(query, params)
print("KPI Query Result:")
print(result)
print(f"\nRow count: {len(result)}")
if not result.empty:
    print("First row:", result.iloc[0].to_dict())

# Test TOP_TOPICS query
query2 = """
SELECT topic_cluster, COUNT(*) AS article_count
FROM news_enriched
WHERE topic_cluster IS NOT NULL
  AND published_at::date BETWEEN :start_date AND :end_date
GROUP BY topic_cluster
ORDER BY article_count DESC
LIMIT 10
"""

result2 = dm.fetch(query2, params)
print("\n\nTOP_TOPICS Query Result:")
print(result2)
print(f"Row count: {len(result2)}")
