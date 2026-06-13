import sys
from pathlib import Path
_root = Path(__file__).resolve().parent
if str(_root) not in sys.path:
    sys.path.insert(0, str(_root))

from database.database_manager import DatabaseManager

dm = DatabaseManager()
query = """
    SELECT 
        CAST(published_at AT TIME ZONE 'Asia/Kolkata' AS DATE) as pub_date,
        COUNT(*) as total_articles,
        SUM(CASE WHEN topic_cluster IS NULL THEN 1 ELSE 0 END) as null_topics,
        SUM(CASE WHEN topic_cluster IS NOT NULL THEN 1 ELSE 0 END) as non_null_topics
    FROM news_enriched
    GROUP BY pub_date
    ORDER BY pub_date
"""
df = dm.fetch(query)
print(df)
