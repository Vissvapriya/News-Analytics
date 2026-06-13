import sys
from pathlib import Path
_root = Path(__file__).resolve().parent
if str(_root) not in sys.path:
    sys.path.insert(0, str(_root))

from database.database_manager import DatabaseManager
from datetime import datetime

dm = DatabaseManager()
tables = [
    "raw_news", "clean_news", "news_enriched",
    "fact_topic_trends", "fact_category_trends", "fact_state_trends",
    "fact_source_coverage", "fact_entity_mentions", "fact_emerging_topics"
]

print("Table Row Counts and Date Bounds:")
for t in tables:
    try:
        cnt = dm.row_count(t)
        # Check if there is a date/time column
        date_col = None
        if t == "news_enriched":
            date_col = "published_at::date"
        elif t in ["raw_news", "clean_news"]:
            date_col = "published_at::date"
        elif t in ["fact_topic_trends", "fact_category_trends", "fact_state_trends", "fact_emerging_topics"]:
            date_col = "trend_date" if t != "fact_emerging_topics" else "detection_date"
        elif t == "fact_source_coverage":
            date_col = "coverage_date"
        
        if date_col:
            res = dm.fetch(f"SELECT MIN({date_col}) as min_d, MAX({date_col}) as max_d FROM {t}")
            min_d = res.iloc[0]["min_d"] if not res.empty else "N/A"
            max_d = res.iloc[0]["max_d"] if not res.empty else "N/A"
            print(f"  {t:25}: Count = {cnt:6} | Range = {min_d} to {max_d}")
        else:
            print(f"  {t:25}: Count = {cnt:6}")
    except Exception as e:
        print(f"  {t:25}: Error: {e}")
