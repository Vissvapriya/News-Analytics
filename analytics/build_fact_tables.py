"""
analytics/build_fact_tables.py
-------------------------------
Warehouse Analytics Layer (Fact Tables) — Stage 9

This script builds and populates the following 6 fact tables in PostgreSQL:
1. fact_topic_trends
2. fact_category_trends
3. fact_state_trends
4. fact_source_coverage
5. fact_entity_mentions
6. fact_emerging_topics

Features:
- SQLAlchemy integration (utilizing DatabaseManager and models)
- PostgreSQL support with parameterized queries
- Incremental updates with configurable default window (e.g. last 3 days)
- Idempotent execution via ON CONFLICT DO UPDATE upserts
- Safe division-by-zero handling and clipping for growth rates/trend scores
- Configurable thresholds for trend and emerging topic statuses
- Type hints, clean docstrings, and modular design
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from collections import defaultdict
from datetime import date, datetime, timezone, timedelta
from typing import Any, Generator, Optional

import numpy as np
import pandas as pd
from sqlalchemy import text

# Add the project directory to sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from database.connection import get_engine, get_session, dispose_engine
from database.database_manager import DatabaseManager
from logging_config import setup_logging, get_logger

setup_logging()
log = get_logger(__name__)

# =============================================================================
# SECTION 1 — CONFIGURATION & CONSTANTS
# =============================================================================

DEFAULT_INCREMENTAL_DAYS: int = 3

# Numeric limits to prevent database overflow (fits NUMERIC(8,4) and NUMERIC(10,4))
GROWTH_RATE_MAX: float = 9999.9999
GROWTH_RATE_MIN: float = -100.0
TREND_SCORE_MAX: float = 999999.9999
TREND_SCORE_MIN: float = -999999.9999

# Emerging topic thresholds
EMERGING_GROWTH_THRESHOLD: float = 100.0  # 100% growth over 7-day average baseline
TRENDING_VOLUME_THRESHOLD: int = 5         # at least 5 articles today to be trending


# =============================================================================
# SECTION 2 — HELPERS
# =============================================================================

def calculate_growth_rate(current: int, previous: int) -> float:
    """
    Calculate the growth rate percentage between current and previous counts.
    
    Formula: ((current - previous) / previous) * 100.0
    Handles division-by-zero safely and clips output to prevent DB column overflow.
    """
    if previous == 0:
        rate = 100.0 if current > 0 else 0.0
    else:
        rate = ((current - previous) / previous) * 100.0
        
    return float(max(min(rate, GROWTH_RATE_MAX), GROWTH_RATE_MIN))


def calculate_trend_score(growth_rate: float, count: int) -> float:
    """
    Calculate trend score: growth_rate * article_count.
    Clips output to prevent DB column overflow.
    """
    score = growth_rate * count
    return float(max(min(score, TREND_SCORE_MAX), TREND_SCORE_MIN))


def get_date_range(start: date, end: date) -> list[date]:
    """Return a list of dates between start and end (inclusive)."""
    return [start + timedelta(days=i) for i in range((end - start).days + 1)]


def clean_dataframe_date(df: pd.DataFrame, col_name: str) -> pd.DataFrame:
    """Ensure date column contains python datetime.date objects."""
    if col_name in df.columns:
        df[col_name] = pd.to_datetime(df[col_name]).dt.date
    return df


# =============================================================================
# SECTION 3 — FACT TABLE BUILDERS
# =============================================================================

def build_fact_topic_trends(
    dm: DatabaseManager, 
    start_date: date, 
    end_date: date,
    target_dates: list[date]
) -> int:
    """
    Build and populate fact_topic_trends.
    Aggregates daily article counts, sentiment statistics per topic,
    compares to previous day for growth rates and trend scores, and upserts.
    """
    log.info("Processing fact_topic_trends from %s to %s...", start_date, end_date)
    
    # Query aggregated daily topic data for the range
    query = """
        SELECT 
            CAST(published_at AT TIME ZONE 'Asia/Kolkata' AS DATE) as trend_date,
            topic_cluster,
            COUNT(*) as article_count,
            AVG(sentiment_score) as avg_sentiment,
            SUM(CASE WHEN sentiment_label = 'positive' THEN 1 ELSE 0 END) as positive_count,
            SUM(CASE WHEN sentiment_label = 'negative' THEN 1 ELSE 0 END) as negative_count,
            SUM(CASE WHEN sentiment_label = 'neutral' THEN 1 ELSE 0 END) as neutral_count
        FROM news_enriched
        WHERE published_at IS NOT NULL AND topic_cluster IS NOT NULL
          AND CAST(published_at AT TIME ZONE 'Asia/Kolkata' AS DATE) >= :start_date
          AND CAST(published_at AT TIME ZONE 'Asia/Kolkata' AS DATE) <= :end_date
        GROUP BY trend_date, topic_cluster
    """
    df = dm.fetch(query, {"start_date": start_date, "end_date": end_date})
    if df.empty:
        log.info("No topic trend data found for the date range.")
        return 0
        
    df = clean_dataframe_date(df, "trend_date")
    
    # Build lookup dictionary for: (date, topic) -> article_count
    counts_lookup = {}
    for _, row in df.iterrows():
        counts_lookup[(row["trend_date"], row["topic_cluster"])] = int(row["article_count"])
        
    records = []
    computed_at = datetime.now(timezone.utc)
    
    # Process only target dates
    target_df = df[df["trend_date"].isin(target_dates)]
    for _, row in target_df.iterrows():
        t_date = row["trend_date"]
        topic = row["topic_cluster"]
        current_count = int(row["article_count"])
        
        # Look up previous day's count
        prev_date = t_date - timedelta(days=1)
        prev_count = counts_lookup.get((prev_date, topic), 0)
        
        # Metrics
        growth_rate = calculate_growth_rate(current_count, prev_count)
        trend_score = calculate_trend_score(growth_rate, current_count)
        
        records.append({
            "trend_date": t_date,
            "topic_cluster": topic,
            "article_count": current_count,
            "avg_sentiment": float(row["avg_sentiment"]) if pd.notna(row["avg_sentiment"]) else None,
            "positive_count": int(row["positive_count"]),
            "negative_count": int(row["negative_count"]),
            "neutral_count": int(row["neutral_count"]),
            "prev_day_count": prev_count,
            "growth_rate": growth_rate,
            "trend_score": trend_score,
            "computed_at": computed_at
        })
        
    if not records:
        return 0
        
    return dm.upsert("fact_topic_trends", records, conflict_cols=["trend_date", "topic_cluster"])


def build_fact_category_trends(
    dm: DatabaseManager, 
    start_date: date, 
    end_date: date,
    target_dates: list[date]
) -> int:
    """
    Build and populate fact_category_trends.
    Aggregates daily article counts, publisher diversity, and sentiment per category,
    computes growth rates, and upserts.
    """
    log.info("Processing fact_category_trends from %s to %s...", start_date, end_date)
    
    query = """
        SELECT 
            CAST(published_at AT TIME ZONE 'Asia/Kolkata' AS DATE) as trend_date,
            category,
            COUNT(*) as article_count,
            COUNT(DISTINCT source_name) as source_count,
            AVG(sentiment_score) as avg_sentiment
        FROM news_enriched
        WHERE published_at IS NOT NULL AND category IS NOT NULL
          AND CAST(published_at AT TIME ZONE 'Asia/Kolkata' AS DATE) >= :start_date
          AND CAST(published_at AT TIME ZONE 'Asia/Kolkata' AS DATE) <= :end_date
        GROUP BY trend_date, category
    """
    df = dm.fetch(query, {"start_date": start_date, "end_date": end_date})
    if df.empty:
        log.info("No category trend data found for the date range.")
        return 0
        
    df = clean_dataframe_date(df, "trend_date")
    
    # Build lookup: (date, category) -> article_count
    counts_lookup = {}
    for _, row in df.iterrows():
        counts_lookup[(row["trend_date"], row["category"])] = int(row["article_count"])
        
    records = []
    computed_at = datetime.now(timezone.utc)
    
    target_df = df[df["trend_date"].isin(target_dates)]
    for _, row in target_df.iterrows():
        t_date = row["trend_date"]
        category = row["category"]
        current_count = int(row["article_count"])
        
        prev_date = t_date - timedelta(days=1)
        prev_count = counts_lookup.get((prev_date, category), 0)
        
        growth_rate = calculate_growth_rate(current_count, prev_count)
        
        records.append({
            "trend_date": t_date,
            "category": category,
            "article_count": current_count,
            "source_count": int(row["source_count"]),
            "avg_sentiment": float(row["avg_sentiment"]) if pd.notna(row["avg_sentiment"]) else None,
            "prev_day_count": prev_count,
            "growth_rate": growth_rate,
            "computed_at": computed_at
        })
        
    if not records:
        return 0
        
    return dm.upsert("fact_category_trends", records, conflict_cols=["trend_date", "category"])


def build_fact_state_trends(
    dm: DatabaseManager, 
    start_date: date, 
    end_date: date,
    target_dates: list[date]
) -> int:
    """
    Build and populate fact_state_trends.
    Aggregates daily article counts, category breakdowns, average sentiments,
    and identifies the top trending topic for each state on each target date.
    """
    log.info("Processing fact_state_trends from %s to %s...", start_date, end_date)
    
    # 1. Fetch basic aggregates
    basic_query = """
        SELECT 
            CAST(published_at AT TIME ZONE 'Asia/Kolkata' AS DATE) as trend_date,
            detected_state as state_name,
            COUNT(*) as article_count,
            AVG(sentiment_score) as avg_sentiment
        FROM news_enriched
        WHERE published_at IS NOT NULL AND detected_state IS NOT NULL
          AND CAST(published_at AT TIME ZONE 'Asia/Kolkata' AS DATE) >= :start_date
          AND CAST(published_at AT TIME ZONE 'Asia/Kolkata' AS DATE) <= :end_date
        GROUP BY trend_date, detected_state
    """
    df_basic = dm.fetch(basic_query, {"start_date": start_date, "end_date": end_date})
    if df_basic.empty:
        log.info("No state trend data found for the date range.")
        return 0
        
    df_basic = clean_dataframe_date(df_basic, "trend_date")
    
    # 2. Fetch category counts for breakdown
    cat_query = """
        SELECT 
            CAST(published_at AT TIME ZONE 'Asia/Kolkata' AS DATE) as trend_date,
            detected_state as state_name,
            category,
            COUNT(*) as article_count
        FROM news_enriched
        WHERE published_at IS NOT NULL AND detected_state IS NOT NULL AND category IS NOT NULL
          AND CAST(published_at AT TIME ZONE 'Asia/Kolkata' AS DATE) >= :start_date
          AND CAST(published_at AT TIME ZONE 'Asia/Kolkata' AS DATE) <= :end_date
        GROUP BY trend_date, detected_state, category
    """
    df_cat = dm.fetch(cat_query, {"start_date": start_date, "end_date": end_date})
    df_cat = clean_dataframe_date(df_cat, "trend_date")
    
    # Build category breakdown lookup: (date, state) -> dict[category, count]
    cat_lookup = defaultdict(dict)
    for _, row in df_cat.iterrows():
        key = (row["trend_date"], row["state_name"])
        cat_lookup[key][row["category"]] = int(row["article_count"])
        
    # 3. Fetch topic counts to identify top topic
    topic_query = """
        SELECT 
            CAST(published_at AT TIME ZONE 'Asia/Kolkata' AS DATE) as trend_date,
            detected_state as state_name,
            topic_cluster,
            COUNT(*) as article_count
        FROM news_enriched
        WHERE published_at IS NOT NULL AND detected_state IS NOT NULL AND topic_cluster IS NOT NULL
          AND CAST(published_at AT TIME ZONE 'Asia/Kolkata' AS DATE) >= :start_date
          AND CAST(published_at AT TIME ZONE 'Asia/Kolkata' AS DATE) <= :end_date
        GROUP BY trend_date, detected_state, topic_cluster
    """
    df_topic = dm.fetch(topic_query, {"start_date": start_date, "end_date": end_date})
    df_topic = clean_dataframe_date(df_topic, "trend_date")
    
    # Build topic lookup to find the top topic: (date, state) -> (top_topic_label, max_count)
    topic_lookup = {}
    for _, row in df_topic.iterrows():
        key = (row["trend_date"], row["state_name"])
        current_topic = row["topic_cluster"]
        current_count = int(row["article_count"])
        
        if key not in topic_lookup:
            topic_lookup[key] = (current_topic, current_count)
        else:
            _, max_count = topic_lookup[key]
            if current_count > max_count:
                topic_lookup[key] = (current_topic, current_count)
                
    # Build lookup: (date, state) -> article_count for growth rate calculation
    counts_lookup = {}
    for _, row in df_basic.iterrows():
        counts_lookup[(row["trend_date"], row["state_name"])] = int(row["article_count"])
        
    records = []
    computed_at = datetime.now(timezone.utc)
    
    target_df = df_basic[df_basic["trend_date"].isin(target_dates)]
    for _, row in target_df.iterrows():
        t_date = row["trend_date"]
        state = row["state_name"]
        current_count = int(row["article_count"])
        
        prev_date = t_date - timedelta(days=1)
        prev_count = counts_lookup.get((prev_date, state), 0)
        
        growth_rate = calculate_growth_rate(current_count, prev_count)
        
        # Get category breakdown and top topic
        breakdown = cat_lookup.get((t_date, state), {})
        top_topic_tuple = topic_lookup.get((t_date, state))
        top_topic = top_topic_tuple[0] if top_topic_tuple else None
        
        records.append({
            "trend_date": t_date,
            "state_name": state,
            "article_count": current_count,
            "category_breakdown": json.dumps(breakdown),  # Serialize dict to JSON string
            "avg_sentiment": float(row["avg_sentiment"]) if pd.notna(row["avg_sentiment"]) else None,
            "top_topic": top_topic,
            "prev_day_count": prev_count,
            "growth_rate": growth_rate,
            "computed_at": computed_at
        })
        
    if not records:
        return 0
        
    return dm.upsert("fact_state_trends", records, conflict_cols=["trend_date", "state_name"])


def build_fact_source_coverage(
    dm: DatabaseManager, 
    start_date: date, 
    end_date: date,
    target_dates: list[date]
) -> int:
    """
    Build and populate fact_source_coverage.
    Aggregates daily article counts, unique categories, average sentiments,
    and identifies the top category and top topic per publisher on each target date.
    """
    log.info("Processing fact_source_coverage from %s to %s...", start_date, end_date)
    
    # 1. Fetch basic aggregates
    basic_query = """
        SELECT 
            CAST(published_at AT TIME ZONE 'Asia/Kolkata' AS DATE) as coverage_date,
            source_name,
            COUNT(*) as article_count,
            COUNT(DISTINCT category) as category_count,
            AVG(sentiment_score) as avg_sentiment
        FROM news_enriched
        WHERE published_at IS NOT NULL AND source_name IS NOT NULL
          AND CAST(published_at AT TIME ZONE 'Asia/Kolkata' AS DATE) >= :start_date
          AND CAST(published_at AT TIME ZONE 'Asia/Kolkata' AS DATE) <= :end_date
        GROUP BY coverage_date, source_name
    """
    df_basic = dm.fetch(basic_query, {"start_date": start_date, "end_date": end_date})
    if df_basic.empty:
        log.info("No source coverage data found for the date range.")
        return 0
        
    df_basic = clean_dataframe_date(df_basic, "coverage_date")
    
    # 2. Fetch category counts per source for top category
    cat_query = """
        SELECT 
            CAST(published_at AT TIME ZONE 'Asia/Kolkata' AS DATE) as coverage_date,
            source_name,
            category,
            COUNT(*) as article_count
        FROM news_enriched
        WHERE published_at IS NOT NULL AND source_name IS NOT NULL AND category IS NOT NULL
          AND CAST(published_at AT TIME ZONE 'Asia/Kolkata' AS DATE) >= :start_date
          AND CAST(published_at AT TIME ZONE 'Asia/Kolkata' AS DATE) <= :end_date
        GROUP BY coverage_date, source_name, category
    """
    df_cat = dm.fetch(cat_query, {"start_date": start_date, "end_date": end_date})
    df_cat = clean_dataframe_date(df_cat, "coverage_date")
    
    cat_lookup = {}
    for _, row in df_cat.iterrows():
        key = (row["coverage_date"], row["source_name"])
        current_cat = row["category"]
        current_count = int(row["article_count"])
        
        if key not in cat_lookup:
            cat_lookup[key] = (current_cat, current_count)
        else:
            _, max_count = cat_lookup[key]
            if current_count > max_count:
                cat_lookup[key] = (current_cat, current_count)
                
    # 3. Fetch topic counts per source for top topic
    topic_query = """
        SELECT 
            CAST(published_at AT TIME ZONE 'Asia/Kolkata' AS DATE) as coverage_date,
            source_name,
            topic_cluster,
            COUNT(*) as article_count
        FROM news_enriched
        WHERE published_at IS NOT NULL AND source_name IS NOT NULL AND topic_cluster IS NOT NULL
          AND CAST(published_at AT TIME ZONE 'Asia/Kolkata' AS DATE) >= :start_date
          AND CAST(published_at AT TIME ZONE 'Asia/Kolkata' AS DATE) <= :end_date
        GROUP BY coverage_date, source_name, topic_cluster
    """
    df_topic = dm.fetch(topic_query, {"start_date": start_date, "end_date": end_date})
    df_topic = clean_dataframe_date(df_topic, "coverage_date")
    
    topic_lookup = {}
    for _, row in df_topic.iterrows():
        key = (row["coverage_date"], row["source_name"])
        current_topic = row["topic_cluster"]
        current_count = int(row["article_count"])
        
        if key not in topic_lookup:
            topic_lookup[key] = (current_topic, current_count)
        else:
            _, max_count = topic_lookup[key]
            if current_count > max_count:
                topic_lookup[key] = (current_topic, current_count)
                
    records = []
    computed_at = datetime.now(timezone.utc)
    
    target_df = df_basic[df_basic["coverage_date"].isin(target_dates)]
    for _, row in target_df.iterrows():
        t_date = row["coverage_date"]
        source = row["source_name"]
        
        top_cat_tuple = cat_lookup.get((t_date, source))
        top_category = top_cat_tuple[0] if top_cat_tuple else None
        
        top_topic_tuple = topic_lookup.get((t_date, source))
        top_topic = top_topic_tuple[0] if top_topic_tuple else None
        
        records.append({
            "coverage_date": t_date,
            "source_name": source,
            "article_count": int(row["article_count"]),
            "category_count": int(row["category_count"]),
            "avg_sentiment": float(row["avg_sentiment"]) if pd.notna(row["avg_sentiment"]) else None,
            "top_category": top_category,
            "top_topic": top_topic,
            "computed_at": computed_at
        })
        
    if not records:
        return 0
        
    return dm.upsert("fact_source_coverage", records, conflict_cols=["coverage_date", "source_name"])


def build_fact_entity_mentions(
    dm: DatabaseManager, 
    start_date: date, 
    end_date: date,
    target_dates: list[date]
) -> int:
    """
    Build and populate fact_entity_mentions.
    Unnests JSONB lists of entities (people, orgs, locations) in PostgreSQL,
    aggregates mention counts, computes daily growth rates, and identifies top 
    co-occurring topic clusters per entity per day.
    """
    log.info("Processing fact_entity_mentions from %s to %s...", start_date, end_date)
    
    # 1. Fetch unnested aggregates for basic metrics
    basic_query = """
        WITH unnested_entities AS (
            SELECT 
                CAST(published_at AT TIME ZONE 'Asia/Kolkata' AS DATE) as mention_date,
                jsonb_array_elements_text(entities_people) as entity_name,
                'person' as entity_type,
                article_id,
                sentiment_score
            FROM news_enriched
            WHERE entities_people IS NOT NULL AND jsonb_typeof(entities_people) = 'array'
              AND CAST(published_at AT TIME ZONE 'Asia/Kolkata' AS DATE) >= :start_date
              AND CAST(published_at AT TIME ZONE 'Asia/Kolkata' AS DATE) <= :end_date
            UNION ALL
            SELECT 
                CAST(published_at AT TIME ZONE 'Asia/Kolkata' AS DATE) as mention_date,
                jsonb_array_elements_text(entities_orgs) as entity_name,
                'org' as entity_type,
                article_id,
                sentiment_score
            FROM news_enriched
            WHERE entities_orgs IS NOT NULL AND jsonb_typeof(entities_orgs) = 'array'
              AND CAST(published_at AT TIME ZONE 'Asia/Kolkata' AS DATE) >= :start_date
              AND CAST(published_at AT TIME ZONE 'Asia/Kolkata' AS DATE) <= :end_date
            UNION ALL
            SELECT 
                CAST(published_at AT TIME ZONE 'Asia/Kolkata' AS DATE) as mention_date,
                jsonb_array_elements_text(entities_locations) as entity_name,
                'location' as entity_type,
                article_id,
                sentiment_score
            FROM news_enriched
            WHERE entities_locations IS NOT NULL AND jsonb_typeof(entities_locations) = 'array'
              AND CAST(published_at AT TIME ZONE 'Asia/Kolkata' AS DATE) >= :start_date
              AND CAST(published_at AT TIME ZONE 'Asia/Kolkata' AS DATE) <= :end_date
        )
        SELECT 
            mention_date,
            entity_name,
            entity_type,
            COUNT(*) as mention_count,
            COUNT(DISTINCT article_id) as article_count,
            AVG(sentiment_score) as avg_sentiment
        FROM unnested_entities
        GROUP BY mention_date, entity_name, entity_type
    """
    df_basic = dm.fetch(basic_query, {"start_date": start_date, "end_date": end_date})
    if df_basic.empty:
        log.info("No entity mentions data found for the date range.")
        return 0
        
    df_basic = clean_dataframe_date(df_basic, "mention_date")
    
    # 2. Fetch co-occurring topics per entity
    topic_query = """
        WITH unnested_entities AS (
            SELECT 
                CAST(published_at AT TIME ZONE 'Asia/Kolkata' AS DATE) as mention_date,
                jsonb_array_elements_text(entities_people) as entity_name,
                'person' as entity_type,
                topic_cluster
            FROM news_enriched
            WHERE entities_people IS NOT NULL AND jsonb_typeof(entities_people) = 'array'
              AND CAST(published_at AT TIME ZONE 'Asia/Kolkata' AS DATE) >= :start_date
              AND CAST(published_at AT TIME ZONE 'Asia/Kolkata' AS DATE) <= :end_date
            UNION ALL
            SELECT 
                CAST(published_at AT TIME ZONE 'Asia/Kolkata' AS DATE) as mention_date,
                jsonb_array_elements_text(entities_orgs) as entity_name,
                'org' as entity_type,
                topic_cluster
            FROM news_enriched
            WHERE entities_orgs IS NOT NULL AND jsonb_typeof(entities_orgs) = 'array'
              AND CAST(published_at AT TIME ZONE 'Asia/Kolkata' AS DATE) >= :start_date
              AND CAST(published_at AT TIME ZONE 'Asia/Kolkata' AS DATE) <= :end_date
            UNION ALL
            SELECT 
                CAST(published_at AT TIME ZONE 'Asia/Kolkata' AS DATE) as mention_date,
                jsonb_array_elements_text(entities_locations) as entity_name,
                'location' as entity_type,
                topic_cluster
            FROM news_enriched
            WHERE entities_locations IS NOT NULL AND jsonb_typeof(entities_locations) = 'array'
              AND CAST(published_at AT TIME ZONE 'Asia/Kolkata' AS DATE) >= :start_date
              AND CAST(published_at AT TIME ZONE 'Asia/Kolkata' AS DATE) <= :end_date
        )
        SELECT 
            mention_date,
            entity_name,
            entity_type,
            topic_cluster,
            COUNT(*) as topic_count
        FROM unnested_entities
        WHERE topic_cluster IS NOT NULL
        GROUP BY mention_date, entity_name, entity_type, topic_cluster
    """
    df_topic = dm.fetch(topic_query, {"start_date": start_date, "end_date": end_date})
    df_topic = clean_dataframe_date(df_topic, "mention_date")
    
    # Build topics lookup: (date, entity, type) -> list of (topic_cluster, count)
    topic_lookup = defaultdict(list)
    for _, row in df_topic.iterrows():
        key = (row["mention_date"], row["entity_name"], row["entity_type"])
        topic_lookup[key].append((row["topic_cluster"], int(row["topic_count"])))
        
    # Build lookup: (date, entity, type) -> mention_count for growth rate
    counts_lookup = {}
    for _, row in df_basic.iterrows():
        counts_lookup[(row["mention_date"], row["entity_name"], row["entity_type"])] = int(row["mention_count"])
        
    records = []
    computed_at = datetime.now(timezone.utc)
    
    target_df = df_basic[df_basic["mention_date"].isin(target_dates)]
    for _, row in target_df.iterrows():
        t_date = row["mention_date"]
        entity = row["entity_name"]
        ent_type = row["entity_type"]
        current_mentions = int(row["mention_count"])
        
        prev_date = t_date - timedelta(days=1)
        prev_mentions = counts_lookup.get((prev_date, entity, ent_type), 0)
        
        growth_rate = calculate_growth_rate(current_mentions, prev_mentions)
        
        # Build co-occurring topics JSONB (sorted by co-occurrence count descending, keep top 5)
        topics_list = topic_lookup.get((t_date, entity, ent_type), [])
        topics_list.sort(key=lambda x: x[1], reverse=True)
        associated_topics = {topic: cnt for topic, cnt in topics_list[:5]}
        
        records.append({
            "mention_date": t_date,
            "entity_name": entity,
            "entity_type": ent_type,
            "mention_count": current_mentions,
            "article_count": int(row["article_count"]),
            "associated_topics": json.dumps(associated_topics),  # Serialize dict to JSON string
            "avg_sentiment": float(row["avg_sentiment"]) if pd.notna(row["avg_sentiment"]) else None,
            "prev_day_count": prev_mentions,
            "growth_rate": growth_rate,
            "computed_at": computed_at
        })
        
    if not records:
        return 0
        
    return dm.upsert("fact_entity_mentions", records, conflict_cols=["mention_date", "entity_name", "entity_type"])


def build_fact_emerging_topics(
    dm: DatabaseManager, 
    start_date: date, 
    end_date: date,
    target_dates: list[date]
) -> int:
    """
    Build and populate fact_emerging_topics.
    Calculates 7-day rolling baseline averages, determines emerging status
    (rapid growth spikes from baseline), extracts top keywords/sources,
    and identifies a sample headline for each emerging topic.
    """
    log.info("Processing fact_emerging_topics from %s to %s...", start_date, end_date)
    
    # 1. Fetch aggregated topic counts by date (to compute baselines)
    counts_query = """
        SELECT 
            CAST(published_at AT TIME ZONE 'Asia/Kolkata' AS DATE) as trend_date,
            topic_cluster,
            COUNT(*) as article_count
        FROM news_enriched
        WHERE published_at IS NOT NULL AND topic_cluster IS NOT NULL
          AND CAST(published_at AT TIME ZONE 'Asia/Kolkata' AS DATE) >= :start_date
          AND CAST(published_at AT TIME ZONE 'Asia/Kolkata' AS DATE) <= :end_date
        GROUP BY trend_date, topic_cluster
    """
    df_counts = dm.fetch(counts_query, {"start_date": start_date, "end_date": end_date})
    if df_counts.empty:
        log.info("No topic counts found to determine emerging status.")
        return 0
        
    df_counts = clean_dataframe_date(df_counts, "trend_date")
    
    # Build nested lookup: date -> topic -> article_count
    counts_lookup = defaultdict(lambda: defaultdict(int))
    for _, row in df_counts.iterrows():
        counts_lookup[row["trend_date"]][row["topic_cluster"]] = int(row["article_count"])
        
    # 2. Fetch raw articles details for keywords, sources, and sample headlines
    articles_query = """
        SELECT 
            CAST(ne.published_at AT TIME ZONE 'Asia/Kolkata' AS DATE) as published_date,
            ne.topic_cluster,
            ne.title,
            ne.source_name,
            ne.keywords,
            tc.similarity_score
        FROM news_enriched ne
        LEFT JOIN topic_cluster tc ON ne.article_id = tc.article_id
        WHERE ne.published_at IS NOT NULL AND ne.topic_cluster IS NOT NULL
          AND CAST(ne.published_at AT TIME ZONE 'Asia/Kolkata' AS DATE) >= :start_date
          AND CAST(ne.published_at AT TIME ZONE 'Asia/Kolkata' AS DATE) <= :end_date
    """
    df_articles = dm.fetch(articles_query, {"start_date": start_date, "end_date": end_date})
    df_articles = clean_dataframe_date(df_articles, "published_date")
    
    # Build lookup: (date, topic) -> list of article dicts
    articles_lookup = defaultdict(list)
    for _, row in df_articles.iterrows():
        key = (row["published_date"], row["topic_cluster"])
        articles_lookup[key].append({
            "title": row["title"],
            "source_name": row["source_name"],
            "keywords": row["keywords"],
            "similarity_score": float(row["similarity_score"]) if pd.notna(row["similarity_score"]) else 0.0
        })
        
    records = []
    computed_at = datetime.now(timezone.utc)
    
    # List of all unique topic clusters in the dataset
    all_topics = df_counts["topic_cluster"].unique()
    
    # Process only target dates
    for t_date in target_dates:
        for topic in all_topics:
            current_count = counts_lookup[t_date][topic]
            if current_count == 0:
                continue  # No articles for this topic on this date
                
            # Compute 7-day baseline: average count of previous 7 days [t-7, t-1]
            baseline_counts = [counts_lookup[t_date - timedelta(days=i)][topic] for i in range(1, 8)]
            baseline_avg = sum(baseline_counts) / 7.0
            
            # Growth rate relative to baseline
            if baseline_avg == 0:
                growth_rate = 100.0 if current_count > 0 else 0.0
            else:
                growth_rate = ((current_count - baseline_avg) / baseline_avg) * 100.0
            
            growth_rate = float(max(min(growth_rate, GROWTH_RATE_MAX), GROWTH_RATE_MIN))
            trend_score = calculate_trend_score(growth_rate, current_count)
            
            # Determine status
            if current_count < baseline_avg:
                status = "declining"
            elif baseline_avg <= 1.5 and current_count >= 2 and growth_rate >= EMERGING_GROWTH_THRESHOLD:
                status = "emerging"
            else:
                status = "trending"
                
            # Extract keywords, sources, and sample headline from current day articles
            day_articles = articles_lookup.get((t_date, topic), [])
            if not day_articles:
                continue
                
            # Keywords frequency aggregation
            kw_counts = defaultdict(int)
            for art in day_articles:
                kws = art["keywords"]
                if isinstance(kws, list):
                    for kw in kws:
                        kw_counts[kw.lower().strip()] += 1
                elif isinstance(kws, str):
                    try:
                        parsed_kws = json.loads(kws)
                        if isinstance(parsed_kws, list):
                            for kw in parsed_kws:
                                kw_counts[kw.lower().strip()] += 1
                    except Exception:
                        pass
            # Get top 5 keywords
            top_kws = sorted(kw_counts.items(), key=lambda x: x[1], reverse=True)[:5]
            top_keywords_dict = {k: v for k, v in top_kws}
            
            # Sources frequency aggregation
            src_counts = defaultdict(int)
            for art in day_articles:
                src_counts[art["source_name"]] += 1
            # Get top 3 sources
            top_srcs = sorted(src_counts.items(), key=lambda x: x[1], reverse=True)[:3]
            top_sources_dict = {k: v for k, v in top_srcs}
            
            # Sample headline (article with highest similarity score)
            best_article = max(day_articles, key=lambda x: x["similarity_score"])
            sample_headline = best_article["title"]
            
            records.append({
                "detection_date": t_date,
                "topic_cluster": topic,
                "article_count": current_count,
                "baseline_avg": round(baseline_avg, 2),
                "growth_rate": growth_rate,
                "trend_score": trend_score,
                "status": status,
                "top_keywords": json.dumps(top_keywords_dict),  # Serialize dict to JSON string
                "top_sources": json.dumps(top_sources_dict),    # Serialize dict to JSON string
                "sample_headline": sample_headline,
                "computed_at": computed_at
            })
            
    if not records:
        return 0
        
    return dm.upsert("fact_emerging_topics", records, conflict_cols=["detection_date", "topic_cluster"])


# =============================================================================
# SECTION 4 — PIPELINE EXECUTION
# =============================================================================

def run_fact_table_pipeline(
    rebuild_all: bool = False,
    single_date: Optional[date] = None,
    incremental_days: int = DEFAULT_INCREMENTAL_DAYS
) -> dict[str, int]:
    """
    Execute the Stage 9 Warehouse Fact Tables builder pipeline.
    
    1. Determines target dates to process.
    2. Computes the required source data window (adds lookback for rolling baseline).
    3. Runs each of the 6 builders.
    4. Returns a summary dictionary of rows upserted.
    """
    dm = DatabaseManager()
    
    # 1. Determine Target Dates
    if rebuild_all:
        log.info("Pipeline mode: REBUILD ALL. Finding min and max dates in news_enriched...")
        date_query = """
            SELECT 
                MIN(CAST(published_at AT TIME ZONE 'Asia/Kolkata' AS DATE)) as min_date,
                MAX(CAST(published_at AT TIME ZONE 'Asia/Kolkata' AS DATE)) as max_date
            FROM news_enriched
            WHERE published_at IS NOT NULL
        """
        res = dm.fetch_one(date_query)
        if not res or pd.isna(res["min_date"]) or pd.isna(res["max_date"]):
            log.warning("No enriched news data found. Exiting.")
            return {}
            
        min_date = pd.to_datetime(res["min_date"]).date()
        max_date = pd.to_datetime(res["max_date"]).date()
        target_dates = get_date_range(min_date, max_date)
        log.info("Rebuilding all %d dates: from %s to %s", len(target_dates), min_date, max_date)
    elif single_date:
        log.info("Pipeline mode: SINGLE DATE. Processing date: %s", single_date)
        target_dates = [single_date]
    else:
        # Incremental: last N days ending today (Asia/Kolkata timezone default)
        log.info("Pipeline mode: INCREMENTAL. Processing last %d days...", incremental_days)
        # Find max date present in news_enriched or fall back to system today
        max_query = "SELECT MAX(CAST(published_at AT TIME ZONE 'Asia/Kolkata' AS DATE)) as max_date FROM news_enriched"
        res = dm.fetch_one(max_query)
        if res and pd.notna(res["max_date"]):
            today = pd.to_datetime(res["max_date"]).date()
        else:
            # Fall back to Indian local date or system local date
            # Indian timezone is UTC + 5:30
            today = (datetime.now(timezone.utc) + timedelta(hours=5, minutes=30)).date()
            
        target_dates = [today - timedelta(days=i) for i in reversed(range(incremental_days))]
        log.info("Target dates to process: %s", ", ".join(str(d) for d in target_dates))
        
    if not target_dates:
        log.warning("No target dates determined for processing.")
        return {}
        
    # Sort target dates in ascending order
    target_dates.sort()
    
    # 2. Determine lookback range for baseline calculations (up to 7 days lookback)
    min_target = target_dates[0]
    max_target = target_dates[-1]
    
    start_lookup_date = min_target - timedelta(days=7)
    end_lookup_date = max_target
    
    log.info("Source data extraction window: %s to %s (lookback included)", start_lookup_date, end_lookup_date)
    
    # 3. Execute builders
    summary = {}
    try:
        summary["fact_topic_trends"] = build_fact_topic_trends(dm, start_lookup_date, end_lookup_date, target_dates)
        summary["fact_category_trends"] = build_fact_category_trends(dm, start_lookup_date, end_lookup_date, target_dates)
        summary["fact_state_trends"] = build_fact_state_trends(dm, start_lookup_date, end_lookup_date, target_dates)
        summary["fact_source_coverage"] = build_fact_source_coverage(dm, start_lookup_date, end_lookup_date, target_dates)
        summary["fact_entity_mentions"] = build_fact_entity_mentions(dm, start_lookup_date, end_lookup_date, target_dates)
        summary["fact_emerging_topics"] = build_fact_emerging_topics(dm, start_lookup_date, end_lookup_date, target_dates)
        
        log.info("=" * 55)
        log.info("FACT TABLES GENERATION COMPLETE")
        log.info("=" * 55)
        for tbl, count in summary.items():
            log.info("  %-25s : %d rows upserted", tbl, count)
        log.info("=" * 55)
        
    except Exception as exc:
        log.error("Failed to execute fact tables generation pipeline: %s", exc)
        raise
        
    return summary


# =============================================================================
# SECTION 5 — ENTRY POINT
# =============================================================================

def main() -> None:
    parser = argparse.ArgumentParser(description="Warehouse Fact Tables Generation Pipeline — Stage 9")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--all", action="store_true", help="Recalculate all dates in database from scratch")
    group.add_argument("--date", type=str, help="Process a single date (format: YYYY-MM-DD)")
    parser.add_argument("--days", type=int, default=DEFAULT_INCREMENTAL_DAYS, 
                        help=f"Number of incremental days to process (default: {DEFAULT_INCREMENTAL_DAYS})")
                        
    args = parser.parse_args()
    
    single_dt: Optional[date] = None
    if args.date:
        try:
            single_dt = datetime.strptime(args.date.strip(), "%Y-%m-%d").date()
        except ValueError:
            log.error("Invalid date format: '%s'. Please use YYYY-MM-DD.", args.date)
            sys.exit(1)
            
    try:
        summary = run_fact_table_pipeline(
            rebuild_all=args.all,
            single_date=single_dt,
            incremental_days=args.days
        )
        dispose_engine()
        sys.exit(0)
    except Exception:
        dispose_engine()
        sys.exit(1)


if __name__ == "__main__":
    main()
