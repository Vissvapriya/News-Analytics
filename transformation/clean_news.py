"""
transformation/clean_news.py
-----------------------------
Data Quality & Cleaning Pipeline — Stage 5

Reads from  : raw_news
Writes to   : clean_news

Pipeline stages (in order):
    1.  Extract          — load unprocessed rows from raw_news
    2.  Deduplicate      — 4-level dedup strategy
    3.  Validate title   — reject null / short / whitespace titles
    4.  Validate content — handle placeholders, preserve partial articles
    5.  Validate URL     — reject malformed article and source URLs
    6.  Validate timestamps — ensure UTC-aware published_at / ingested_at
    7.  Clean text       — normalise whitespace in text fields
    8.  Standardize category — map raw values to canonical categories
    9.  Standardize publisher — normalise source_name variants
    10. Build output     — assemble clean_news columns + quality flags
    11. Write            — upsert into clean_news (idempotent)

Usage:
    python transformation/clean_news.py

Returns a QualityMetrics summary at completion.
"""

from __future__ import annotations

import os
import re
import sys
from dataclasses import dataclass, field, asdict
from datetime import datetime, timezone
from typing import Optional
from urllib.parse import urlparse

import pandas as pd
import psycopg2

# ── path bootstrap ────────────────────────────────────────────────────────────
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from config import get_db_settings
from logging_config import setup_logging, get_logger

setup_logging()
log = get_logger(__name__)

# =============================================================================
# SECTION 1 — CONFIGURATION
# =============================================================================

# ── title validation ──────────────────────────────────────────────────────────
MIN_TITLE_LENGTH: int = 5

# ── content placeholder patterns (case-insensitive) ──────────────────────────
CONTENT_PLACEHOLDER_PATTERNS: list[str] = [
    r"available only in paid plan",
    r"content available for subscriber",
    r"premium content",
    r"subscribe to read",
    r"full article available",
    r"read the full story",
    r"\[subscription required\]",
    r"this content is for premium",
]
_PLACEHOLDER_RE = re.compile(
    "|".join(CONTENT_PLACEHOLDER_PATTERNS), re.IGNORECASE
)

# ── category standardisation map ─────────────────────────────────────────────
# Keys are lowercased raw values. Values are canonical display labels.
CATEGORY_MAP: dict[str, str] = {
    # Politics
    "politics": "Politics", "political": "Politics",
    "government": "Politics", "governance": "Politics",
    "policy": "Politics", "election": "Politics",
    "parliament": "Politics",
    # Sports
    "sports": "Sports", "sport": "Sports",
    "cricket": "Sports", "football": "Sports",
    "ipl": "Sports", "olympics": "Sports",
    # Business
    "business": "Business", "finance": "Business",
    "economy": "Business", "market": "Business",
    "stock": "Business", "banking": "Business",
    "startup": "Business", "corporate": "Business",
    # Technology
    "technology": "Technology", "tech": "Technology",
    "science": "Technology", "innovation": "Technology",
    "ai": "Technology", "digital": "Technology",
    # Entertainment
    "entertainment": "Entertainment", "movies": "Entertainment",
    "cinema": "Entertainment", "bollywood": "Entertainment",
    "music": "Entertainment", "television": "Entertainment",
    "celebrity": "Entertainment",
    # Health
    "health": "Health", "medical": "Health",
    "healthcare": "Health", "medicine": "Health",
    "fitness": "Health", "wellness": "Health",
    # Education
    "education": "Education", "school": "Education",
    "university": "Education", "exam": "Education",
    # World
    "world": "World", "international": "World",
    "global": "World", "foreign": "World",
    # Crime
    "crime": "Crime", "law": "Crime",
    "court": "Crime", "police": "Crime", "legal": "Crime",
    # Environment
    "environment": "Environment", "climate": "Environment",
    "nature": "Environment", "weather": "Environment",
    # Top / General (APIs often return these)
    "top": "General", "general": "General",
    "nation": "General", "india": "General",
    "domestic": "General", "national": "General",
    "other": "Other",
}
DEFAULT_CATEGORY: str = "Other"

# ── publisher standardisation map ────────────────────────────────────────────
# Keys are lowercased / stripped source_name variants.
PUBLISHER_MAP: dict[str, str] = {
    # Times of India
    "toi": "Times of India",
    "times of india": "Times of India",
    "timesofindia": "Times of India",
    "times of india - toi": "Times of India",
    # NDTV
    "ndtv": "NDTV",
    "ndtv news": "NDTV",
    "ndtv.com": "NDTV",
    # The Hindu
    "the hindu": "The Hindu",
    "thehindu": "The Hindu",
    "the hindu news": "The Hindu",
    # Hindustan Times
    "hindustan times": "Hindustan Times",
    "hindustantimes": "Hindustan Times",
    "ht": "Hindustan Times",
    # Indian Express
    "the indian express": "Indian Express",
    "indian express": "Indian Express",
    "indianexpress": "Indian Express",
    # India Today
    "india today": "India Today",
    "indiatoday": "India Today",
    # Republic World
    "republic world": "Republic World",
    "republic tv": "Republic World",
    # Mint
    "mint": "Mint",
    "live mint": "Mint",
    "livemint": "Mint",
    # Economic Times
    "economic times": "Economic Times",
    "the economic times": "Economic Times",
    "economictimes": "Economic Times",
    # News18
    "news18": "News18",
    "news 18": "News18",
    # Zee News
    "zee news": "Zee News",
    "zeenews": "Zee News",
    # ANI
    "ani": "ANI",
    "asian news international": "ANI",
    # PTI
    "pti": "PTI",
    "press trust of india": "PTI",
    # BBC
    "bbc": "BBC",
    "bbc news": "BBC",
    "bbc.com": "BBC",
    # Reuters
    "reuters": "Reuters",
    # Al Jazeera
    "al jazeera": "Al Jazeera",
    "aljazeera": "Al Jazeera",
}

# ── write batch size ──────────────────────────────────────────────────────────
WRITE_BATCH_SIZE: int = 500

# ── columns read from raw_news ────────────────────────────────────────────────
RAW_COLUMNS: list[str] = [
    "article_id", "title", "description", "content",
    "source_name", "source_url", "author", "url",
    "published_at", "category", "country", "language", "ingested_at",
]

# =============================================================================
# SECTION 2 — QUALITY METRICS
# =============================================================================

@dataclass
class QualityMetrics:
    """Accumulates quality statistics throughout the pipeline."""
    raw_record_count            : int = 0
    already_clean_count         : int = 0   # skipped — already in clean_news
    duplicate_records_removed   : int = 0
    empty_title_removed         : int = 0
    missing_content_removed     : int = 0   # both desc + content empty
    restricted_content_count    : int = 0   # placeholder content nulled out
    invalid_url_removed         : int = 0
    invalid_timestamp_removed   : int = 0
    category_standardized_count : int = 0
    publisher_standardized_count: int = 0
    clean_record_count          : int = 0
    processing_start_time       : str = ""
    processing_end_time         : str = ""
    pipeline_duration_seconds   : float = 0.0
    success_rate_percentage     : float = 0.0

    def log_summary(self) -> None:
        log.info("=" * 55)
        log.info("CLEANING PIPELINE METRICS")
        log.info("=" * 55)
        log.info("  Raw records extracted     : %d", self.raw_record_count)
        log.info("  Already in clean_news     : %d", self.already_clean_count)
        log.info("  Duplicates removed        : %d", self.duplicate_records_removed)
        log.info("  Empty title removed       : %d", self.empty_title_removed)
        log.info("  Missing content removed   : %d", self.missing_content_removed)
        log.info("  Restricted content nulled : %d", self.restricted_content_count)
        log.info("  Invalid URL removed       : %d", self.invalid_url_removed)
        log.info("  Invalid timestamp removed : %d", self.invalid_timestamp_removed)
        log.info("  Categories standardized   : %d", self.category_standardized_count)
        log.info("  Publishers standardized   : %d", self.publisher_standardized_count)
        log.info("  Clean records written     : %d", self.clean_record_count)
        log.info("  Success rate              : %.1f%%", self.success_rate_percentage)
        log.info("  Duration                  : %.2fs", self.pipeline_duration_seconds)
        log.info("=" * 55)

# =============================================================================
# SECTION 3 — DATABASE HELPERS
# =============================================================================

def _get_conn() -> psycopg2.extensions.connection:
    """Return a new psycopg2 connection from environment settings."""
    s = get_db_settings()
    return psycopg2.connect(
        host=s.host, port=s.port,
        dbname=s.name, user=s.user, password=s.password,
    )


def extract_raw_news(conn) -> pd.DataFrame:
    """
    Load raw_news rows that have NOT yet been written to clean_news.
    Uses a LEFT JOIN so re-runs only process new arrivals.
    Uses SQLAlchemy engine for pd.read_sql compatibility.
    """
    from database.connection import get_engine
    sql = f"""
        SELECT {', '.join(f'r.{c}' for c in RAW_COLUMNS)}
        FROM   raw_news r
        LEFT JOIN clean_news c USING (article_id)
        WHERE  c.article_id IS NULL
        ORDER  BY r.ingested_at ASC
    """
    with get_engine().connect() as sa_conn:
        df = pd.read_sql(sql, sa_conn)
    log.info("Extracted %d unprocessed rows from raw_news.", len(df))
    return df


def write_clean_news(records: list[dict], conn) -> int:
    """
    Upsert clean records into clean_news in batches.
    ON CONFLICT (article_id) DO UPDATE — idempotent.
    Returns total rows written.
    """
    if not records:
        return 0

    sql = """
        INSERT INTO clean_news (
            article_id, title, description, content,
            source_name, source_url, author, url,
            published_at, category, country, language,
            cleaned_at, has_content, is_duplicate
        ) VALUES (
            %(article_id)s, %(title)s, %(description)s, %(content)s,
            %(source_name)s, %(source_url)s, %(author)s, %(url)s,
            %(published_at)s, %(category)s, %(country)s, %(language)s,
            %(cleaned_at)s, %(has_content)s, %(is_duplicate)s
        )
        ON CONFLICT (article_id) DO UPDATE SET
            title        = EXCLUDED.title,
            description  = EXCLUDED.description,
            content      = EXCLUDED.content,
            category     = EXCLUDED.category,
            source_name  = EXCLUDED.source_name,
            cleaned_at   = EXCLUDED.cleaned_at,
            has_content  = EXCLUDED.has_content,
            is_duplicate = EXCLUDED.is_duplicate
    """

    total = 0
    try:
        cursor = conn.cursor()
        conn.autocommit = False
        for i in range(0, len(records), WRITE_BATCH_SIZE):
            batch = records[i: i + WRITE_BATCH_SIZE]
            cursor.executemany(sql, batch)
            total += len(batch)
            log.debug("Wrote batch of %d rows to clean_news.", len(batch))
        conn.commit()
        cursor.close()
    except Exception:
        conn.rollback()
        raise

    log.info("Upserted %d rows into clean_news.", total)
    return total

# =============================================================================
# SECTION 4 — VALIDATION FUNCTIONS
# =============================================================================

# ── Rule 1: Deduplication ─────────────────────────────────────────────────────

def deduplicate(df: pd.DataFrame, metrics: QualityMetrics) -> pd.DataFrame:
    """
    4-level deduplication strategy.

    Priority 1 : article_id      (exact match)
    Priority 2 : url             (same article, different source record)
    Priority 3 : title+source    (same headline from same publisher)
    Priority 4 : title+date      (same headline on same day)

    Keep the most recently ingested record among duplicates.
    """
    before = len(df)
    df = df.sort_values("ingested_at", ascending=False)

    # P1: exact article_id
    df = df.drop_duplicates(subset=["article_id"], keep="first")

    # P2: url
    df = df.drop_duplicates(subset=["url"], keep="first")

    # P3: title + source_name
    df["_title_lower"] = df["title"].str.lower().str.strip()
    df["_source_lower"] = df["source_name"].str.lower().str.strip()
    df = df.drop_duplicates(subset=["_title_lower", "_source_lower"], keep="first")

    # P4: title + published_at date
    df["_pub_date"] = pd.to_datetime(df["published_at"], utc=True, errors="coerce").dt.date
    df = df.drop_duplicates(subset=["_title_lower", "_pub_date"], keep="first")

    # drop temp columns
    df = df.drop(columns=["_title_lower", "_source_lower", "_pub_date"])

    removed = before - len(df)
    metrics.duplicate_records_removed += removed
    if removed:
        log.info("Deduplication: removed %d duplicate records.", removed)
    return df.reset_index(drop=True)


# ── Rule 2: Title Validation ──────────────────────────────────────────────────

def validate_title(df: pd.DataFrame, metrics: QualityMetrics) -> pd.DataFrame:
    """
    Reject articles where title is:
        - NULL / NaN
        - empty or whitespace-only
        - shorter than MIN_TITLE_LENGTH characters after stripping
    """
    before = len(df)

    # coerce to string, strip, treat "None"/"nan" strings as empty
    df["title"] = df["title"].fillna("").astype(str).str.strip()
    df = df[
        (df["title"].str.len() >= MIN_TITLE_LENGTH) &
        (~df["title"].str.lower().isin(["none", "nan", ""]))
    ]

    removed = before - len(df)
    metrics.empty_title_removed += removed
    if removed:
        log.info("Title validation: removed %d articles with invalid titles.", removed)
    return df.reset_index(drop=True)


# ── Rule 3: Content Validation ────────────────────────────────────────────────

def validate_content(df: pd.DataFrame, metrics: QualityMetrics) -> pd.DataFrame:
    """
    Content validation rules:

    1. Null both description AND content → reject
    2. Content matches placeholder pattern → null content, flag restricted,
       keep article if description is usable
    3. Description usable alone → keep article (has_content=False but retained)
    """
    before = len(df)
    df = df.copy()

    # normalise: convert NaN to None-like empty string for processing
    df["content"]     = df["content"].fillna("").astype(str).str.strip()
    df["description"] = df["description"].fillna("").astype(str).str.strip()

    # Detect placeholder content
    is_placeholder = df["content"].apply(
        lambda x: bool(_PLACEHOLDER_RE.search(x)) if x else False
    )
    metrics.restricted_content_count += int(is_placeholder.sum())
    if is_placeholder.sum():
        log.info(
            "Content: nulled %d placeholder content values.",
            int(is_placeholder.sum()),
        )
    # Null out placeholder content
    df.loc[is_placeholder, "content"] = ""

    # Reject only if BOTH description and content are empty
    has_desc    = df["description"].str.len() > 0
    has_content = df["content"].str.len() > 0
    keep_mask   = has_desc | has_content

    removed = (~keep_mask).sum()
    metrics.missing_content_removed += int(removed)
    if removed:
        log.info(
            "Content validation: removed %d articles with no usable text.",
            int(removed),
        )
    df = df[keep_mask]

    # Restore None for empty strings (DB accepts NULL)
    df["content"]     = df["content"].replace("", None)
    df["description"] = df["description"].replace("", None)

    return df.reset_index(drop=True)


# ── Rule 4: URL Validation ────────────────────────────────────────────────────

_VALID_SCHEMES = {"http", "https"}


def _is_valid_url(url: str) -> bool:
    """Return True if url has a valid scheme and a non-empty netloc."""
    try:
        parsed = urlparse(str(url).strip())
        return parsed.scheme in _VALID_SCHEMES and bool(parsed.netloc)
    except Exception:
        return False


def validate_urls(df: pd.DataFrame, metrics: QualityMetrics) -> pd.DataFrame:
    """
    Reject articles with malformed article URLs.
    Null out invalid source_urls (non-fatal — source_url is nullable).
    """
    before = len(df)

    # Article URL — mandatory: reject if invalid
    valid_url = df["url"].fillna("").apply(_is_valid_url)
    removed = (~valid_url).sum()
    metrics.invalid_url_removed += int(removed)
    if removed:
        log.info("URL validation: removed %d articles with invalid URLs.", int(removed))
    df = df[valid_url]

    # Source URL — optional: null out if invalid
    df = df.copy()
    invalid_source_url = df["source_url"].fillna("").apply(
        lambda u: bool(u) and not _is_valid_url(u)
    )
    df.loc[invalid_source_url, "source_url"] = None

    return df.reset_index(drop=True)


# ── Rule 5 & 7: Timestamp Validation ─────────────────────────────────────────

_DATETIME_FORMATS: list[str] = [
    "%Y-%m-%dT%H:%M:%SZ",
    "%Y-%m-%dT%H:%M:%S%z",
    "%Y-%m-%dT%H:%M:%S.%fZ",
    "%Y-%m-%d %H:%M:%S",
    "%a, %d %b %Y %H:%M:%S %z",
    "%Y-%m-%d",
]


def _parse_utc(value) -> Optional[datetime]:
    """Parse value to a UTC-aware datetime. Returns None on failure."""
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return None
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
    if hasattr(value, "to_pydatetime"):  # pandas Timestamp
        dt = value.to_pydatetime()
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    for fmt in _DATETIME_FORMATS:
        try:
            dt = datetime.strptime(str(value).strip(), fmt)
            return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
        except (ValueError, TypeError):
            continue
    return None


def validate_timestamps(df: pd.DataFrame, metrics: QualityMetrics) -> pd.DataFrame:
    """
    Parse and validate published_at and ingested_at.
    Reject rows where published_at cannot be resolved to a valid UTC datetime.
    ingested_at defaults to now() if missing.
    """
    before = len(df)
    df = df.copy()
    now_utc = datetime.now(timezone.utc)

    df["published_at"] = df["published_at"].apply(_parse_utc)
    df["ingested_at"]  = df["ingested_at"].apply(
        lambda v: _parse_utc(v) or now_utc
    )

    # Reject rows with unparseable published_at
    invalid = df["published_at"].isna()
    removed = invalid.sum()
    metrics.invalid_timestamp_removed += int(removed)
    if removed:
        log.info(
            "Timestamp validation: removed %d articles with invalid published_at.",
            int(removed),
        )
    df = df[~invalid]

    return df.reset_index(drop=True)

# =============================================================================
# SECTION 5 — STANDARDISATION FUNCTIONS
# =============================================================================

# ── Rule 8: Text Cleaning ─────────────────────────────────────────────────────

_MULTI_SPACE_RE      = re.compile(r" {2,}")
_MULTI_NEWLINE_RE    = re.compile(r"\n{3,}")
_LEADING_SPECIAL_RE  = re.compile(r"^[^\w\"'(]+")
_TRAILING_SPECIAL_RE = re.compile(r"[^\w\"'.!?)]+$")


def _clean_text_field(value: Optional[str]) -> Optional[str]:
    """
    Lightweight text normalisation — no NLP.
        - Strip leading/trailing whitespace
        - Collapse multiple spaces to one
        - Normalise excessive newlines
        - Remove leading/trailing punctuation clutter
    """
    if not value or not isinstance(value, str):
        return value
    v = value.strip()
    v = _MULTI_SPACE_RE.sub(" ", v)
    v = _MULTI_NEWLINE_RE.sub("\n\n", v)
    v = v.replace("\r\n", "\n").replace("\r", "\n")
    v = _LEADING_SPECIAL_RE.sub("", v)
    v = _TRAILING_SPECIAL_RE.sub("", v)
    return v.strip() or None


def clean_text_fields(df: pd.DataFrame) -> pd.DataFrame:
    """Apply lightweight text cleaning to title, description, content, author."""
    df = df.copy()
    for col in ["title", "description", "content", "author"]:
        if col in df.columns:
            df[col] = df[col].apply(_clean_text_field)
    return df


# ── Rule 5: Category Standardisation ─────────────────────────────────────────

def standardize_categories(
    df: pd.DataFrame, metrics: QualityMetrics
) -> pd.DataFrame:
    """
    Map raw category values to canonical labels using CATEGORY_MAP.
    Unknown values become DEFAULT_CATEGORY.
    """
    df = df.copy()
    count = 0

    def _map_category(raw: Optional[str]) -> str:
        if not raw or not isinstance(raw, str):
            return DEFAULT_CATEGORY
        key = raw.strip().lower()
        canonical = CATEGORY_MAP.get(key, DEFAULT_CATEGORY)
        return canonical

    original = df["category"].copy()
    df["category"] = df["category"].apply(_map_category)
    count = int((df["category"] != original.fillna(DEFAULT_CATEGORY)).sum())
    metrics.category_standardized_count += count
    if count:
        log.info("Category: standardized %d values.", count)
    return df


# ── Rule 6: Publisher Standardisation ────────────────────────────────────────

def standardize_publishers(
    df: pd.DataFrame, metrics: QualityMetrics
) -> pd.DataFrame:
    """
    Normalise source_name variants to canonical publisher names.
    Unknown publishers retain their original value.
    """
    df = df.copy()
    count = 0

    def _map_publisher(raw: Optional[str]) -> Optional[str]:
        if not raw or not isinstance(raw, str):
            return raw
        key = raw.strip().lower()
        return PUBLISHER_MAP.get(key, raw.strip())

    original = df["source_name"].copy()
    df["source_name"] = df["source_name"].apply(_map_publisher)
    count = int((df["source_name"] != original).sum())
    metrics.publisher_standardized_count += count
    if count:
        log.info("Publisher: standardized %d values.", count)
    return df

# =============================================================================
# SECTION 6 — OUTPUT BUILDER
# =============================================================================

def build_output_records(df: pd.DataFrame) -> list[dict]:
    """
    Assemble the final list of dicts for insertion into clean_news.
    Sets has_content and is_duplicate quality flags.
    """
    cleaned_at = datetime.now(timezone.utc)
    records: list[dict] = []

    for _, row in df.iterrows():
        has_content = bool(
            (row.get("content")     and str(row["content"]).strip()) or
            (row.get("description") and str(row["description"]).strip())
        )

        records.append({
            "article_id"  : str(row["article_id"]),
            "title"       : str(row["title"]),
            "description" : row.get("description") or None,
            "content"     : row.get("content") or None,
            "source_name" : str(row["source_name"]),
            "source_url"  : row.get("source_url") or None,
            "author"      : row.get("author") or None,
            "url"         : str(row["url"]),
            "published_at": row["published_at"],
            "category"    : row.get("category") or DEFAULT_CATEGORY,
            "country"     : str(row.get("country") or "in"),
            "language"    : str(row.get("language") or "en"),
            "cleaned_at"  : cleaned_at,
            "has_content" : has_content,
            "is_duplicate": False,   # duplicates were removed in stage 2
        })

    return records

# =============================================================================
# SECTION 7 — MAIN PIPELINE
# =============================================================================

def run_cleaning() -> QualityMetrics:
    """
    Execute the full cleaning pipeline.

    Returns a populated QualityMetrics instance.
    """
    metrics    = QualityMetrics()
    started_at = datetime.now(timezone.utc)
    metrics.processing_start_time = started_at.isoformat()

    log.info("=" * 55)
    log.info("Data Cleaning Pipeline started at %s", started_at.isoformat())
    log.info("=" * 55)

    conn = None
    try:
        conn = _get_conn()

        # ── Step 1: Extract ───────────────────────────────────────────────────
        df = extract_raw_news(conn)
        metrics.raw_record_count = len(df)

        if df.empty:
            log.info("No new records to process. clean_news is up to date.")
            metrics.clean_record_count = 0
            _finalise_metrics(metrics, started_at)
            return metrics

        # ── Step 2: Deduplicate ───────────────────────────────────────────────
        log.info("Step 2: Deduplication ...")
        df = deduplicate(df, metrics)

        # ── Step 3: Validate titles ───────────────────────────────────────────
        log.info("Step 3: Title validation ...")
        df = validate_title(df, metrics)
        if df.empty:
            log.warning("No records remain after title validation.")
            _finalise_metrics(metrics, started_at)
            return metrics

        # ── Step 4: Validate content ──────────────────────────────────────────
        log.info("Step 4: Content validation ...")
        df = validate_content(df, metrics)
        if df.empty:
            log.warning("No records remain after content validation.")
            _finalise_metrics(metrics, started_at)
            return metrics

        # ── Step 5: Validate URLs ─────────────────────────────────────────────
        log.info("Step 5: URL validation ...")
        df = validate_urls(df, metrics)
        if df.empty:
            log.warning("No records remain after URL validation.")
            _finalise_metrics(metrics, started_at)
            return metrics

        # ── Step 6: Validate timestamps ───────────────────────────────────────
        log.info("Step 6: Timestamp validation ...")
        df = validate_timestamps(df, metrics)
        if df.empty:
            log.warning("No records remain after timestamp validation.")
            _finalise_metrics(metrics, started_at)
            return metrics

        # ── Step 7: Clean text ────────────────────────────────────────────────
        log.info("Step 7: Text cleaning ...")
        df = clean_text_fields(df)

        # ── Step 8: Standardize categories ───────────────────────────────────
        log.info("Step 8: Category standardization ...")
        df = standardize_categories(df, metrics)

        # ── Step 9: Standardize publishers ───────────────────────────────────
        log.info("Step 9: Publisher standardization ...")
        df = standardize_publishers(df, metrics)

        # ── Step 10: Build output ─────────────────────────────────────────────
        log.info("Step 10: Building output records ...")
        records = build_output_records(df)

        # ── Step 11: Write to clean_news ──────────────────────────────────────
        log.info("Step 11: Writing %d records to clean_news ...", len(records))
        inserted = write_clean_news(records, conn)
        metrics.clean_record_count = inserted

    except psycopg2.OperationalError as exc:
        log.error("Database connection error: %s", exc)
        raise
    except psycopg2.DatabaseError as exc:
        log.error("Database error during cleaning pipeline: %s", exc)
        raise
    except KeyError as exc:
        log.error("Schema mismatch — missing column: %s", exc)
        raise
    except Exception as exc:
        log.error("Unexpected error in cleaning pipeline: %s", exc)
        raise
    finally:
        if conn:
            conn.close()

    _finalise_metrics(metrics, started_at)
    metrics.log_summary()
    return metrics


def _finalise_metrics(metrics: QualityMetrics, started_at: datetime) -> None:
    """Calculate derived metrics and set timestamps."""
    finished_at = datetime.now(timezone.utc)
    metrics.processing_end_time      = finished_at.isoformat()
    metrics.pipeline_duration_seconds = round(
        (finished_at - started_at).total_seconds(), 2
    )
    if metrics.raw_record_count > 0:
        metrics.success_rate_percentage = round(
            (metrics.clean_record_count / metrics.raw_record_count) * 100, 1
        )

# =============================================================================
# SECTION 8 — ENTRY POINT
# =============================================================================

def main() -> None:
    try:
        metrics = run_cleaning()
        log.info(
            "Cleaning complete. %d/%d records written. Success rate: %.1f%%",
            metrics.clean_record_count,
            metrics.raw_record_count,
            metrics.success_rate_percentage,
        )
        sys.exit(0)
    except Exception as exc:
        log.error("Cleaning pipeline failed: %s", exc)
        sys.exit(1)


if __name__ == "__main__":
    main()
