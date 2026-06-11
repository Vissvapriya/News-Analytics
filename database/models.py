"""
database/models.py
------------------
SQLAlchemy ORM model foundation.

Defines the DeclarativeBase and maps every warehouse table so that
future stages can choose ORM or raw SQL — both paths are supported.

Tables defined here must stay in sync with sql/create_tables.sql.
"""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Optional

try:
    from sqlalchemy import (
        Boolean, CheckConstraint, Date, DateTime, Integer,
        Numeric, String, Text, UniqueConstraint,
    )
    from sqlalchemy import TIMESTAMP
    from sqlalchemy.dialects.postgresql import JSONB
    from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
except Exception:
    # SQLAlchemy not installed in the environment; provide lightweight
    # placeholders so modules importing models do not fail at import-time.
    def _coltype(*a, **k):
        return None

    Boolean = _coltype
    CheckConstraint = lambda *a, **k: None
    Date = DateTime = Integer = Numeric = String = Text = _coltype
    UniqueConstraint = lambda *a, **k: None
    TIMESTAMP = _coltype
    JSONB = dict

    class DeclarativeBase(object):
        pass

    class Mapped:
        pass

    def mapped_column(*args, **kwargs):
        return None


# ── base ──────────────────────────────────────────────────────────────────────

class Base(DeclarativeBase):
    """Shared declarative base — all ORM models inherit from this."""
    pass


# ── layer 1: raw ingestion ────────────────────────────────────────────────────

class RawNews(Base):
    """
    Append-only API landing zone.
    One row per article exactly as received after field standardisation.
    """
    __tablename__ = "raw_news"

    article_id  : Mapped[str]            = mapped_column(Text, primary_key=True)
    title       : Mapped[str]            = mapped_column(Text, nullable=False)
    description : Mapped[Optional[str]]  = mapped_column(Text)
    content     : Mapped[Optional[str]]  = mapped_column(Text)
    source_name : Mapped[str]            = mapped_column(Text, nullable=False)
    source_url  : Mapped[Optional[str]]  = mapped_column(Text)
    author      : Mapped[Optional[str]]  = mapped_column(Text)
    url         : Mapped[str]            = mapped_column(Text, nullable=False)
    published_at: Mapped[datetime]       = mapped_column(TIMESTAMP(timezone=True), nullable=False)
    category    : Mapped[Optional[str]]  = mapped_column(Text)
    country     : Mapped[str]            = mapped_column(Text, default="in")
    language    : Mapped[str]            = mapped_column(Text, default="en")
    ingested_at : Mapped[datetime]       = mapped_column(TIMESTAMP(timezone=True), nullable=False)
    api_source  : Mapped[str]            = mapped_column(Text, nullable=False)


# ── layer 2: cleaning ─────────────────────────────────────────────────────────

class CleanNews(Base):
    """
    Deduplicated, validated articles ready for NLP processing.
    Preserves article_id from raw_news.
    """
    __tablename__ = "clean_news"

    article_id   : Mapped[str]           = mapped_column(Text, primary_key=True)
    title        : Mapped[str]           = mapped_column(Text, nullable=False)
    description  : Mapped[Optional[str]] = mapped_column(Text)
    content      : Mapped[Optional[str]] = mapped_column(Text)
    source_name  : Mapped[str]           = mapped_column(Text, nullable=False)
    source_url   : Mapped[Optional[str]] = mapped_column(Text)
    author       : Mapped[Optional[str]] = mapped_column(Text)
    url          : Mapped[str]           = mapped_column(Text, nullable=False)
    published_at : Mapped[datetime]      = mapped_column(TIMESTAMP(timezone=True), nullable=False)
    category     : Mapped[Optional[str]] = mapped_column(Text)
    country      : Mapped[str]           = mapped_column(Text, nullable=False, default="in")
    language     : Mapped[str]           = mapped_column(Text, nullable=False, default="en")
    cleaned_at   : Mapped[datetime]      = mapped_column(TIMESTAMP(timezone=True), nullable=False)
    has_content  : Mapped[bool]          = mapped_column(Boolean, nullable=False, default=False)
    is_duplicate : Mapped[bool]          = mapped_column(Boolean, nullable=False, default=False)


# ── layer 3: NLP enrichment ───────────────────────────────────────────────────

class NewsEnriched(Base):
    """
    NLP output layer — one row per clean article.
    Primary analytics foundation for all dashboards and fact tables.
    """
    __tablename__ = "news_enriched"

    article_id         : Mapped[str]             = mapped_column(Text, primary_key=True)
    title              : Mapped[str]             = mapped_column(Text, nullable=False)
    category           : Mapped[Optional[str]]   = mapped_column(Text)
    source_name        : Mapped[str]             = mapped_column(Text, nullable=False)
    published_at       : Mapped[datetime]        = mapped_column(TIMESTAMP(timezone=True), nullable=False)
    keywords           : Mapped[Optional[dict]]  = mapped_column(JSONB)
    entities_people    : Mapped[Optional[dict]]  = mapped_column(JSONB)
    entities_orgs      : Mapped[Optional[dict]]  = mapped_column(JSONB)
    entities_locations : Mapped[Optional[dict]]  = mapped_column(JSONB)
    detected_state     : Mapped[Optional[str]]   = mapped_column(Text)
    detected_city      : Mapped[Optional[str]]   = mapped_column(Text)
    topic_cluster      : Mapped[Optional[str]]   = mapped_column(Text)
    topic_cluster_id   : Mapped[Optional[int]]   = mapped_column(Integer)
    sentiment_label    : Mapped[Optional[str]]   = mapped_column(
        Text,
        CheckConstraint("sentiment_label IN ('positive','negative','neutral')")
    )
    sentiment_score    : Mapped[Optional[Decimal]] = mapped_column(Numeric(5, 4))
    embedding_model    : Mapped[Optional[str]]   = mapped_column(Text)
    enriched_at        : Mapped[datetime]        = mapped_column(TIMESTAMP(timezone=True), nullable=False)


# ── layer 4: analytics fact tables ───────────────────────────────────────────

class FactTopicTrends(Base):
    """Daily article volume + growth metrics per topic cluster."""
    __tablename__ = "fact_topic_trends"
    __table_args__ = (UniqueConstraint("trend_date", "topic_cluster"),)

    id             : Mapped[int]             = mapped_column(Integer, primary_key=True, autoincrement=True)
    trend_date     : Mapped[date]            = mapped_column(Date, nullable=False)
    topic_cluster  : Mapped[str]             = mapped_column(Text, nullable=False)
    article_count  : Mapped[int]             = mapped_column(Integer, nullable=False, default=0)
    avg_sentiment  : Mapped[Optional[Decimal]] = mapped_column(Numeric(5, 4))
    positive_count : Mapped[int]             = mapped_column(Integer, nullable=False, default=0)
    negative_count : Mapped[int]             = mapped_column(Integer, nullable=False, default=0)
    neutral_count  : Mapped[int]             = mapped_column(Integer, nullable=False, default=0)
    prev_day_count : Mapped[Optional[int]]   = mapped_column(Integer)
    growth_rate    : Mapped[Optional[Decimal]] = mapped_column(Numeric(8, 4))
    trend_score    : Mapped[Optional[Decimal]] = mapped_column(Numeric(10, 4))
    computed_at    : Mapped[datetime]        = mapped_column(TIMESTAMP(timezone=True), nullable=False)


class FactCategoryTrends(Base):
    """Daily article volume per editorial category."""
    __tablename__ = "fact_category_trends"
    __table_args__ = (UniqueConstraint("trend_date", "category"),)

    id             : Mapped[int]             = mapped_column(Integer, primary_key=True, autoincrement=True)
    trend_date     : Mapped[date]            = mapped_column(Date, nullable=False)
    category       : Mapped[str]             = mapped_column(Text, nullable=False)
    article_count  : Mapped[int]             = mapped_column(Integer, nullable=False, default=0)
    source_count   : Mapped[int]             = mapped_column(Integer, nullable=False, default=0)
    avg_sentiment  : Mapped[Optional[Decimal]] = mapped_column(Numeric(5, 4))
    prev_day_count : Mapped[Optional[int]]   = mapped_column(Integer)
    growth_rate    : Mapped[Optional[Decimal]] = mapped_column(Numeric(8, 4))
    computed_at    : Mapped[datetime]        = mapped_column(TIMESTAMP(timezone=True), nullable=False)


class FactStateTrends(Base):
    """Daily article volume per Indian state — drives the choropleth map."""
    __tablename__ = "fact_state_trends"
    __table_args__ = (UniqueConstraint("trend_date", "state_name"),)

    id                 : Mapped[int]             = mapped_column(Integer, primary_key=True, autoincrement=True)
    trend_date         : Mapped[date]            = mapped_column(Date, nullable=False)
    state_name         : Mapped[str]             = mapped_column(Text, nullable=False)
    article_count      : Mapped[int]             = mapped_column(Integer, nullable=False, default=0)
    category_breakdown : Mapped[Optional[dict]]  = mapped_column(JSONB)
    avg_sentiment      : Mapped[Optional[Decimal]] = mapped_column(Numeric(5, 4))
    top_topic          : Mapped[Optional[str]]   = mapped_column(Text)
    prev_day_count     : Mapped[Optional[int]]   = mapped_column(Integer)
    growth_rate        : Mapped[Optional[Decimal]] = mapped_column(Numeric(8, 4))
    computed_at        : Mapped[datetime]        = mapped_column(TIMESTAMP(timezone=True), nullable=False)


class FactSourceCoverage(Base):
    """Daily publisher contribution metrics."""
    __tablename__ = "fact_source_coverage"
    __table_args__ = (UniqueConstraint("coverage_date", "source_name"),)

    id             : Mapped[int]             = mapped_column(Integer, primary_key=True, autoincrement=True)
    coverage_date  : Mapped[date]            = mapped_column(Date, nullable=False)
    source_name    : Mapped[str]             = mapped_column(Text, nullable=False)
    article_count  : Mapped[int]             = mapped_column(Integer, nullable=False, default=0)
    category_count : Mapped[int]             = mapped_column(Integer, nullable=False, default=0)
    avg_sentiment  : Mapped[Optional[Decimal]] = mapped_column(Numeric(5, 4))
    top_category   : Mapped[Optional[str]]   = mapped_column(Text)
    top_topic      : Mapped[Optional[str]]   = mapped_column(Text)
    computed_at    : Mapped[datetime]        = mapped_column(TIMESTAMP(timezone=True), nullable=False)


class FactEntityMentions(Base):
    """Daily named-entity mention frequency (person / org / location)."""
    __tablename__ = "fact_entity_mentions"
    __table_args__ = (UniqueConstraint("mention_date", "entity_name", "entity_type"),)

    id               : Mapped[int]             = mapped_column(Integer, primary_key=True, autoincrement=True)
    mention_date     : Mapped[date]            = mapped_column(Date, nullable=False)
    entity_name      : Mapped[str]             = mapped_column(Text, nullable=False)
    entity_type      : Mapped[str]             = mapped_column(
        Text, nullable=False,
        # check constraint mirrors the DDL in create_tables.sql
    )
    mention_count    : Mapped[int]             = mapped_column(Integer, nullable=False, default=0)
    article_count    : Mapped[int]             = mapped_column(Integer, nullable=False, default=0)
    associated_topics: Mapped[Optional[dict]]  = mapped_column(JSONB)
    avg_sentiment    : Mapped[Optional[Decimal]] = mapped_column(Numeric(5, 4))
    prev_day_count   : Mapped[Optional[int]]   = mapped_column(Integer)
    growth_rate      : Mapped[Optional[Decimal]] = mapped_column(Numeric(8, 4))
    computed_at      : Mapped[datetime]        = mapped_column(TIMESTAMP(timezone=True), nullable=False)


class FactEmergingTopics(Base):
    """Topics that spike beyond their 7-day rolling baseline."""
    __tablename__ = "fact_emerging_topics"
    __table_args__ = (UniqueConstraint("detection_date", "topic_cluster"),)

    id              : Mapped[int]             = mapped_column(Integer, primary_key=True, autoincrement=True)
    detection_date  : Mapped[date]            = mapped_column(Date, nullable=False)
    topic_cluster   : Mapped[str]             = mapped_column(Text, nullable=False)
    article_count   : Mapped[int]             = mapped_column(Integer, nullable=False, default=0)
    baseline_avg    : Mapped[Optional[Decimal]] = mapped_column(Numeric(8, 2))
    growth_rate     : Mapped[Optional[Decimal]] = mapped_column(Numeric(8, 4))
    trend_score     : Mapped[Optional[Decimal]] = mapped_column(Numeric(10, 4))
    status          : Mapped[str]             = mapped_column(Text, nullable=False)
    top_keywords    : Mapped[Optional[dict]]  = mapped_column(JSONB)
    top_sources     : Mapped[Optional[dict]]  = mapped_column(JSONB)
    sample_headline : Mapped[Optional[str]]   = mapped_column(Text)
    computed_at     : Mapped[datetime]        = mapped_column(TIMESTAMP(timezone=True), nullable=False)
