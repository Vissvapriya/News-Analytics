"""
transformation/enrich_news.py
-------------------------------
NLP Enrichment Pipeline — Stage 6

Reads from  : clean_news  (in batches of BATCH_SIZE)
Writes to   : news_enriched

Per article:
    1. Build text  (content > description > title fallback)
    2. Extract entities  (spaCy NER)
    3. Extract keywords  (spaCy POS)
    4. Analyse sentiment (HuggingFace)
    5. Detect Indian state / city from locations
    6. Upsert into news_enriched

Usage:
    python transformation/enrich_news.py

One failed article never stops the batch — errors are logged and skipped.
"""

from __future__ import annotations

import json
import os
import sys
from datetime import datetime, timezone
from typing import Optional

import pandas as pd
import psycopg2

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from transformation.entity_extractor  import extract_entities
from transformation.keyword_extractor import extract_keywords
from transformation.sentiment         import analyze_sentiment
from config          import get_db_settings
from database.connection import get_engine
from logging_config  import setup_logging, get_logger

setup_logging()
log = get_logger(__name__)

# =============================================================================
# SECTION 1 — CONFIGURATION
# =============================================================================

BATCH_SIZE: int = 100

# ── Indian States & Union Territories ────────────────────────────────────────
INDIAN_STATES: set[str] = {
    "andhra pradesh", "arunachal pradesh", "assam", "bihar", "chhattisgarh",
    "goa", "gujarat", "haryana", "himachal pradesh", "jharkhand", "karnataka",
    "kerala", "madhya pradesh", "maharashtra", "manipur", "meghalaya",
    "mizoram", "nagaland", "odisha", "punjab", "rajasthan", "sikkim",
    "tamil nadu", "telangana", "tripura", "uttar pradesh", "uttarakhand",
    "west bengal",
    # Union Territories
    "andaman and nicobar islands", "chandigarh", "dadra and nagar haveli",
    "daman and diu", "delhi", "jammu and kashmir", "ladakh", "lakshadweep",
    "puducherry",
}

# ── City → State mapping ──────────────────────────────────────────────────────
CITY_TO_STATE: dict[str, str] = {
    # Maharashtra
    "mumbai": "Maharashtra",    "pune": "Maharashtra",
    "nagpur": "Maharashtra",    "nashik": "Maharashtra",
    "aurangabad": "Maharashtra","thane": "Maharashtra",
    # Tamil Nadu
    "chennai": "Tamil Nadu",    "coimbatore": "Tamil Nadu",
    "madurai": "Tamil Nadu",    "trichy": "Tamil Nadu",
    "salem": "Tamil Nadu",      "tirunelveli": "Tamil Nadu",
    # Karnataka
    "bengaluru": "Karnataka",   "bangalore": "Karnataka",
    "mysuru": "Karnataka",      "mysore": "Karnataka",
    "hubli": "Karnataka",       "mangaluru": "Karnataka",
    # Delhi
    "new delhi": "Delhi",       "delhi": "Delhi",
    # Uttar Pradesh
    "lucknow": "Uttar Pradesh", "kanpur": "Uttar Pradesh",
    "agra": "Uttar Pradesh",    "varanasi": "Uttar Pradesh",
    "allahabad": "Uttar Pradesh","prayagraj": "Uttar Pradesh",
    "noida": "Uttar Pradesh",   "ghaziabad": "Uttar Pradesh",
    # West Bengal
    "kolkata": "West Bengal",   "calcutta": "West Bengal",
    "howrah": "West Bengal",    "durgapur": "West Bengal",
    # Gujarat
    "ahmedabad": "Gujarat",     "surat": "Gujarat",
    "vadodara": "Gujarat",      "rajkot": "Gujarat",
    # Rajasthan
    "jaipur": "Rajasthan",      "jodhpur": "Rajasthan",
    "udaipur": "Rajasthan",     "kota": "Rajasthan",
    # Punjab
    "ludhiana": "Punjab",       "amritsar": "Punjab",
    "chandigarh": "Punjab",     "jalandhar": "Punjab",
    # Haryana
    "gurgaon": "Haryana",       "gurugram": "Haryana",
    "faridabad": "Haryana",     "rohtak": "Haryana",
    # Telangana
    "hyderabad": "Telangana",   "warangal": "Telangana",
    "secunderabad": "Telangana",
    # Andhra Pradesh
    "visakhapatnam": "Andhra Pradesh", "vizag": "Andhra Pradesh",
    "vijayawada": "Andhra Pradesh",
    # Kerala
    "thiruvananthapuram": "Kerala", "kochi": "Kerala",
    "kozhikode": "Kerala",     "thrissur": "Kerala",
    # Bihar
    "patna": "Bihar",           "gaya": "Bihar",
    # Odisha
    "bhubaneswar": "Odisha",    "cuttack": "Odisha",
    # Assam
    "guwahati": "Assam",        "dispur": "Assam",
    # Jharkhand
    "ranchi": "Jharkhand",      "jamshedpur": "Jharkhand",
    # Madhya Pradesh
    "bhopal": "Madhya Pradesh", "indore": "Madhya Pradesh",
    "jabalpur": "Madhya Pradesh", "gwalior": "Madhya Pradesh",
    # Chhattisgarh
    "raipur": "Chhattisgarh",   "bilaspur": "Chhattisgarh",
    # Himachal Pradesh
    "shimla": "Himachal Pradesh","dharamsala": "Himachal Pradesh",
    # Uttarakhand
    "dehradun": "Uttarakhand",  "haridwar": "Uttarakhand",
    # Jammu & Kashmir
    "srinagar": "Jammu and Kashmir", "jammu": "Jammu and Kashmir",
}

# ── State name aliases → canonical state names ────────────────────────────────
STATE_ALIASES: dict[str, str] = {
    "andhra"           : "Andhra Pradesh",
    "ap"               : "Andhra Pradesh",
    "arunachal"        : "Arunachal Pradesh",
    "mp"               : "Madhya Pradesh",
    "up"               : "Uttar Pradesh",
    "wb"               : "West Bengal",
    "j&k"              : "Jammu and Kashmir",
    "j and k"          : "Jammu and Kashmir",
    "uttaranchal"      : "Uttarakhand",
    "orissa"           : "Odisha",
    "pondicherry"      : "Puducherry",
    "bombay"           : "Maharashtra",
    "madras"           : "Tamil Nadu",
    "calcutta"         : "West Bengal",
    "bengalore"        : "Karnataka",
}

# ── Canonical title-cased state map (for output) ─────────────────────────────
_STATE_TITLE_MAP: dict[str, str] = {s: s.title() for s in INDIAN_STATES}
_STATE_TITLE_MAP.update({
    "andaman and nicobar islands": "Andaman and Nicobar Islands",
    "dadra and nagar haveli"     : "Dadra and Nagar Haveli",
    "jammu and kashmir"          : "Jammu and Kashmir",
})

# =============================================================================
# SECTION 2 — TEXT BUILDER
# =============================================================================

def build_nlp_text(row: pd.Series) -> str:
    """
    Assemble the text to pass to NLP models.

    Priority: content > description > title
    System never fails due to missing text.
    """
    parts: list[str] = []

    title       = str(row.get("title") or "").strip()
    description = str(row.get("description") or "").strip()
    content     = str(row.get("content") or "").strip()

    if content and content.lower() not in ("none", "nan"):
        parts.append(content)
    if description and description.lower() not in ("none", "nan"):
        parts.append(description)
    if title and title.lower() not in ("none", "nan"):
        parts.insert(0, title)   # always include title at the front

    return " ".join(parts).strip() or title


# =============================================================================
# SECTION 3 — LOCATION DETECTION
# =============================================================================

def detect_location(locations: list[str]) -> dict[str, Optional[str]]:
    """
    Detect Indian state and city from a list of NER location strings.

    Returns
    -------
    dict with keys: detected_state, detected_city
    Both default to None if no match is found.
    """
    detected_state: Optional[str] = None
    detected_city : Optional[str] = None

    for loc in locations:
        if not loc:
            continue
        loc_lower = loc.lower().strip()

        # Check city map first (more specific)
        if loc_lower in CITY_TO_STATE and detected_city is None:
            detected_city  = loc.strip()
            detected_state = CITY_TO_STATE[loc_lower]

        # Check direct state match
        elif loc_lower in INDIAN_STATES and detected_state is None:
            detected_state = _STATE_TITLE_MAP.get(loc_lower, loc.strip().title())

        # Check state aliases
        elif loc_lower in STATE_ALIASES and detected_state is None:
            detected_state = STATE_ALIASES[loc_lower]

        if detected_state and detected_city:
            break   # found both — stop searching

    return {
        "detected_state": detected_state,
        "detected_city" : detected_city,
    }


# =============================================================================
# SECTION 4 — DATABASE HELPERS
# =============================================================================

def _get_conn():
    """Return a new psycopg2 connection."""
    s = get_db_settings()
    return psycopg2.connect(
        host=s.host, port=s.port,
        dbname=s.name, user=s.user, password=s.password,
    )


def fetch_batch(offset: int, batch_size: int) -> pd.DataFrame:
    """
    Fetch a batch of clean_news rows that are NOT yet in news_enriched.
    Uses SQLAlchemy engine for pd.read_sql compatibility.
    """
    sql = """
        SELECT c.article_id, c.title, c.description, c.content,
               c.source_name, c.published_at, c.category
        FROM   clean_news c
        LEFT JOIN news_enriched e USING (article_id)
        WHERE  e.article_id IS NULL
        ORDER  BY c.published_at ASC
        LIMIT  :batch_size OFFSET :offset
    """
    try:
        engine = get_engine()
        with engine.connect() as conn:
            from sqlalchemy import text
            result = conn.execute(
                text(sql),
                {"batch_size": batch_size, "offset": offset}
            )
            rows    = result.fetchall()
            columns = list(result.keys())
            return pd.DataFrame(rows, columns=columns)
    except Exception as exc:
        log.error("Failed to fetch batch (offset=%d): %s", offset, exc)
        return pd.DataFrame()


def count_pending() -> int:
    """Return number of clean_news rows not yet enriched."""
    try:
        engine = get_engine()
        with engine.connect() as conn:
            from sqlalchemy import text
            result = conn.execute(text(
                "SELECT COUNT(*) FROM clean_news c "
                "LEFT JOIN news_enriched e USING (article_id) "
                "WHERE e.article_id IS NULL"
            ))
            return result.scalar() or 0
    except Exception as exc:
        log.error("count_pending failed: %s", exc)
        return 0


def write_enriched(records: list[dict], conn) -> int:
    """
    Upsert enriched records into news_enriched.
    ON CONFLICT (article_id) DO UPDATE — idempotent.
    """
    if not records:
        return 0

    sql = """
        INSERT INTO news_enriched (
            article_id, title, category, source_name, published_at,
            keywords, entities_people, entities_orgs, entities_locations,
            detected_state, detected_city,
            sentiment_label, sentiment_score,
            enriched_at
        ) VALUES (
            %(article_id)s, %(title)s, %(category)s, %(source_name)s,
            %(published_at)s,
            %(keywords)s, %(entities_people)s, %(entities_orgs)s,
            %(entities_locations)s,
            %(detected_state)s, %(detected_city)s,
            %(sentiment_label)s, %(sentiment_score)s,
            %(enriched_at)s
        )
        ON CONFLICT (article_id) DO UPDATE SET
            keywords           = EXCLUDED.keywords,
            entities_people    = EXCLUDED.entities_people,
            entities_orgs      = EXCLUDED.entities_orgs,
            entities_locations = EXCLUDED.entities_locations,
            detected_state     = EXCLUDED.detected_state,
            detected_city      = EXCLUDED.detected_city,
            sentiment_label    = EXCLUDED.sentiment_label,
            sentiment_score    = EXCLUDED.sentiment_score,
            enriched_at        = EXCLUDED.enriched_at
    """
    total = 0
    try:
        cursor = conn.cursor()
        conn.autocommit = False
        cursor.executemany(sql, records)
        total = len(records)
        conn.commit()
        cursor.close()
    except Exception:
        conn.rollback()
        raise
    return total


# =============================================================================
# SECTION 5 — ARTICLE PROCESSOR
# =============================================================================

def process_article(row: pd.Series, enriched_at: datetime) -> Optional[dict]:
    """
    Run the full NLP pipeline on a single article row.

    Returns a dict ready for DB insertion, or None on failure.
    """
    article_id = str(row.get("article_id", ""))

    try:
        # ── Build text ────────────────────────────────────────────────────────
        text = build_nlp_text(row)

        # ── Entity extraction ─────────────────────────────────────────────────
        entities  = extract_entities(text)
        people    = entities.get("people", [])
        orgs      = entities.get("organizations", [])
        locations = entities.get("locations", [])

        # ── Keyword extraction ────────────────────────────────────────────────
        keywords  = extract_keywords(text)

        # ── Sentiment analysis ────────────────────────────────────────────────
        # Use title + description for sentiment (cleaner signal than full content)
        sentiment_text = " ".join(filter(None, [
            str(row.get("title") or ""),
            str(row.get("description") or ""),
        ])).strip()
        sentiment = analyze_sentiment(sentiment_text or text)

        # ── Location detection ────────────────────────────────────────────────
        location_info = detect_location(locations)

        return {
            "article_id"        : article_id,
            "title"             : str(row.get("title") or ""),
            "category"          : str(row.get("category") or "Other"),
            "source_name"       : str(row.get("source_name") or ""),
            "published_at"      : row.get("published_at"),
            "keywords"          : json.dumps(keywords),
            "entities_people"   : json.dumps(people),
            "entities_orgs"     : json.dumps(orgs),
            "entities_locations": json.dumps(locations),
            "detected_state"    : location_info.get("detected_state"),
            "detected_city"     : location_info.get("detected_city"),
            "sentiment_label"   : sentiment.get("sentiment", "neutral"),
            "sentiment_score"   : sentiment.get("score", 0.0),
            "enriched_at"       : enriched_at,
        }

    except Exception as exc:
        log.error("Failed to process article %s: %s", article_id, exc)
        return None


# =============================================================================
# SECTION 6 — MAIN PIPELINE
# =============================================================================

def run_enrichment() -> dict:
    """
    Execute the NLP enrichment pipeline.

    Returns a summary dict with processing statistics.
    """
    started_at = datetime.now(timezone.utc)
    log.info("=" * 55)
    log.info("NLP Enrichment Pipeline started at %s", started_at.isoformat())
    log.info("=" * 55)

    total_pending  = count_pending()
    log.info("Articles pending enrichment: %d", total_pending)

    if total_pending == 0:
        log.info("news_enriched is up to date. Nothing to process.")
        return _summary(started_at, 0, 0, 0)

    total_processed = 0
    total_inserted  = 0
    total_failed    = 0
    offset          = 0
    enriched_at     = datetime.now(timezone.utc)

    conn = _get_conn()

    try:
        while True:
            # ── Fetch batch ───────────────────────────────────────────────────
            df = fetch_batch(offset=offset, batch_size=BATCH_SIZE)

            if df.empty:
                log.info("No more records to process.")
                break

            log.info(
                "Processing batch: offset=%d, size=%d ...",
                offset, len(df),
            )

            # ── Process each article ──────────────────────────────────────────
            batch_records: list[dict] = []
            for _, row in df.iterrows():
                result = process_article(row, enriched_at)
                if result:
                    batch_records.append(result)
                    total_processed += 1
                else:
                    total_failed += 1

            # ── Write batch ───────────────────────────────────────────────────
            if batch_records:
                try:
                    inserted = write_enriched(batch_records, conn)
                    total_inserted += inserted
                    log.info(
                        "Batch written: %d records | "
                        "cumulative: processed=%d, inserted=%d, failed=%d",
                        inserted, total_processed, total_inserted, total_failed,
                    )
                except Exception as exc:
                    log.error("Batch write failed at offset %d: %s", offset, exc)
                    # Re-open connection for next batch
                    try:
                        conn.close()
                    except Exception:
                        pass
                    conn = _get_conn()

            offset += BATCH_SIZE

            # Stop if we've processed fewer rows than batch size (last batch)
            if len(df) < BATCH_SIZE:
                break

    finally:
        try:
            conn.close()
        except Exception:
            pass

    summary = _summary(started_at, total_processed, total_inserted, total_failed)
    _log_summary(summary)
    return summary


def _summary(
    started_at: datetime,
    processed: int,
    inserted: int,
    failed: int,
) -> dict:
    finished_at = datetime.now(timezone.utc)
    duration    = round((finished_at - started_at).total_seconds(), 2)
    success_rate = round(processed / max(processed + failed, 1) * 100, 1)
    return {
        "total_processed" : processed,
        "total_inserted"  : inserted,
        "total_failed"    : failed,
        "success_rate"    : success_rate,
        "duration_s"      : duration,
        "started_at"      : started_at.isoformat(),
        "finished_at"     : finished_at.isoformat(),
    }


def _log_summary(s: dict) -> None:
    log.info("=" * 55)
    log.info("NLP ENRICHMENT PIPELINE COMPLETE")
    log.info("=" * 55)
    log.info("  Processed  : %d articles", s["total_processed"])
    log.info("  Inserted   : %d articles", s["total_inserted"])
    log.info("  Failed     : %d articles", s["total_failed"])
    log.info("  Success    : %.1f%%",       s["success_rate"])
    log.info("  Duration   : %.2fs",        s["duration_s"])
    log.info("=" * 55)


# =============================================================================
# SECTION 7 — ENTRY POINT
# =============================================================================

def main() -> None:
    try:
        summary = run_enrichment()
        sys.exit(0 if summary["total_failed"] == 0 else 1)
    except Exception as exc:
        log.error("Enrichment pipeline failed: %s", exc)
        sys.exit(1)


if __name__ == "__main__":
    main()