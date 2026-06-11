"""
analytics/topic_clustering.py
-------------------------------
Topic Clustering Engine — Stage 7

Reads from  : news_enriched
Writes to   : topic_cluster  (full rebuild per run)
Back-fills  : news_enriched.topic_cluster, news_enriched.topic_cluster_id

Pipeline:
    1. Load enriched articles from news_enriched
    2. Build rich article representations (title + keywords + entities + category)
    3. Generate sentence embeddings  (all-MiniLM-L6-v2)
    4. Cluster via HDBSCAN (falls back to Agglomerative if noise > threshold)
    5. Assign outliers to nearest cluster by cosine similarity
    6. Generate human-readable topic labels per cluster
    7. Write assignments to topic_cluster table
    8. Back-fill topic_cluster + topic_cluster_id in news_enriched
    9. Log analytics summary

Usage:
    python analytics/topic_clustering.py

Idempotent — safe to re-run at any time.
"""

from __future__ import annotations

import json
import os
import sys
import threading
from collections import Counter, defaultdict
from datetime import datetime, timezone
from typing import Optional

import numpy as np
import pandas as pd
import psycopg2
from sklearn.metrics.pairwise import cosine_similarity
from sklearn.preprocessing import normalize

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from config import get_db_settings
from database.connection import get_engine
from logging_config import setup_logging, get_logger

setup_logging()
log = get_logger(__name__)

# =============================================================================
# SECTION 1 — CONFIGURATION
# =============================================================================

# ── Embedding ─────────────────────────────────────────────────────────────────
EMBEDDING_MODEL   : str = "all-MiniLM-L6-v2"
EMBEDDING_BATCH   : int = 64        # articles per embedding batch

# ── HDBSCAN ───────────────────────────────────────────────────────────────────
HDBSCAN_MIN_CLUSTER_SIZE : int   = 2     # minimum articles to form a cluster
HDBSCAN_MIN_SAMPLES      : int   = 1     # controls noise sensitivity
HDBSCAN_METRIC           : str   = "euclidean"

# ── Fallback: Agglomerative Clustering ───────────────────────────────────────
# Used when HDBSCAN noise ratio exceeds MAX_NOISE_RATIO
MAX_NOISE_RATIO          : float = 0.40  # 40% noise → fall back
AGGLOMERATIVE_N_CLUSTERS : int   = 15    # default cluster count for fallback
AGGLOMERATIVE_LINKAGE    : str   = "ward"

# ── Label generation ──────────────────────────────────────────────────────────
MAX_LABEL_TOKENS  : int = 3     # tokens to combine into a label
TOP_TERMS_PER_CLUSTER : int = 20  # candidate terms per cluster

# ── DB write ──────────────────────────────────────────────────────────────────
WRITE_BATCH_SIZE  : int = 500

# ── Domain priority map ───────────────────────────────────────────────────────
# If any of these tokens appear in the cluster's top terms,
# use the mapped label instead of the raw token.
# Longer/more specific matches take priority.
DOMAIN_LABEL_MAP : dict[str, str] = {
    # Cricket / Sports
    "ipl"         : "IPL Cricket",
    "rcb"         : "IPL Cricket",
    "csk"         : "IPL Cricket",
    "kohli"       : "IPL Cricket",
    "bcci"        : "IPL Cricket",
    "cricket"     : "Cricket",
    "fifa"        : "Football",
    "football"    : "Football",
    "olympics"    : "Olympics",
    # Finance
    "sensex"      : "Indian Stock Market",
    "nifty"       : "Indian Stock Market",
    "bse"         : "Indian Stock Market",
    "nse"         : "Indian Stock Market",
    "rbi"         : "RBI Monetary Policy",
    "repo"        : "RBI Monetary Policy",
    "inflation"   : "Inflation & Economy",
    "gdp"         : "India GDP",
    # Politics
    "bjp"         : "Indian Politics",
    "congress"    : "Indian Politics",
    "modi"        : "Indian Politics",
    "parliament"  : "Indian Parliament",
    "election"    : "Indian Elections",
    "lok sabha"   : "Indian Parliament",
    # Technology
    "ai"          : "Artificial Intelligence",
    "openai"      : "Artificial Intelligence",
    "chatgpt"     : "Artificial Intelligence",
    "llm"         : "Artificial Intelligence",
    "startup"     : "Indian Startups",
    "isro"        : "ISRO Space Program",
    # Health
    "covid"       : "COVID-19",
    "vaccine"     : "Healthcare",
    "hospital"    : "Healthcare",
    # Business
    "reliance"    : "Reliance Industries",
    "tata"        : "Tata Group",
    "adani"       : "Adani Group",
    "ipo"         : "IPO & Markets",
    # Defence
    "army"        : "India Defence",
    "military"    : "India Defence",
    "border"      : "India Border Security",
    # Environment
    "climate"     : "Climate & Environment",
    "cyclone"     : "Natural Disasters",
    "flood"       : "Natural Disasters",
    "earthquake"  : "Natural Disasters",
}

# =============================================================================
# SECTION 2 — EMBEDDING MODEL SINGLETON
# =============================================================================

_embedder      = None
_embedder_lock = threading.Lock()


def _get_embedder():
    """Return singleton SentenceTransformer model."""
    global _embedder
    if _embedder is not None:
        return _embedder
    with _embedder_lock:
        if _embedder is not None:
            return _embedder
        log.info("Loading embedding model: %s", EMBEDDING_MODEL)
        from sentence_transformers import SentenceTransformer
        _embedder = SentenceTransformer(EMBEDDING_MODEL)
        log.info("Embedding model loaded.")
    return _embedder


# =============================================================================
# SECTION 3 — ARTICLE REPRESENTATION BUILDER
# =============================================================================

def build_article_text(row: pd.Series) -> str:
    """
    Build a semantically rich text representation for embedding.

    Combines: title + category + keywords + entities (people, orgs, locations)

    Richer input = better cluster separation.
    Content is intentionally excluded — it adds noise for clustering.
    The NLP metadata (keywords, entities) already captures semantics.
    """
    parts: list[str] = []

    # Title — always first and highest weight (repeat for emphasis)
    title = str(row.get("title") or "").strip()
    if title and title.lower() not in ("none", "nan", ""):
        parts.append(title)
        parts.append(title)   # repeat title to increase its weight in the embedding

    # Category — adds domain signal
    category = str(row.get("category") or "").strip()
    if category and category.lower() not in ("none", "nan", "other", ""):
        parts.append(category)

    # Keywords — direct semantic signal from NLP stage
    keywords = _parse_json_field(row.get("keywords"))
    if keywords:
        parts.append(" ".join(keywords[:8]))

    # Named entities — people + orgs are strong topic discriminators
    people = _parse_json_field(row.get("entities_people"))
    orgs   = _parse_json_field(row.get("entities_orgs"))
    locs   = _parse_json_field(row.get("entities_locations"))

    all_entities = (people or [])[:3] + (orgs or [])[:3] + (locs or [])[:2]
    if all_entities:
        parts.append(" ".join(all_entities))

    return " ".join(parts).strip() or title or "general news"


def _parse_json_field(value) -> list[str]:
    """Safely parse a JSONB field (string or list) into a list."""
    if value is None:
        return []
    if isinstance(value, list):
        return [str(v) for v in value if v]
    try:
        parsed = json.loads(str(value))
        if isinstance(parsed, list):
            return [str(v) for v in parsed if v]
    except (json.JSONDecodeError, TypeError):
        pass
    return []


# =============================================================================
# SECTION 4 — EMBEDDING GENERATION
# =============================================================================

def generate_embeddings(texts: list[str]) -> np.ndarray:
    """
    Generate L2-normalised sentence embeddings in batches.

    L2 normalisation converts cosine similarity to dot-product,
    which is faster and compatible with HDBSCAN's euclidean metric.

    Parameters
    ----------
    texts : list of article representation strings

    Returns
    -------
    np.ndarray of shape (n_articles, embedding_dim), float32, L2-normalised
    """
    log.info("Generating embeddings for %d articles ...", len(texts))
    model  = _get_embedder()

    embeddings = model.encode(
        texts,
        batch_size=EMBEDDING_BATCH,
        show_progress_bar=False,
        convert_to_numpy=True,
        normalize_embeddings=True,   # L2 normalise at encode time
    )

    log.info("Embeddings generated: shape=%s", embeddings.shape)
    return embeddings.astype(np.float32)


# =============================================================================
# SECTION 5 — CLUSTERING
# =============================================================================

def cluster_hdbscan(embeddings: np.ndarray) -> np.ndarray:
    """
    Primary clustering via HDBSCAN.

    HDBSCAN is chosen because:
    - Number of topics is unknown beforehand
    - Handles varying cluster densities (Indian news has very dense politics
      clusters and sparse niche clusters)
    - Noise points are explicitly identified (label = -1)
    - No need to specify K

    Returns label array where -1 = noise/outlier.
    """
    import hdbscan
    log.info(
        "Running HDBSCAN (min_cluster_size=%d, min_samples=%d) ...",
        HDBSCAN_MIN_CLUSTER_SIZE, HDBSCAN_MIN_SAMPLES,
    )
    clusterer = hdbscan.HDBSCAN(
        min_cluster_size=HDBSCAN_MIN_CLUSTER_SIZE,
        min_samples=HDBSCAN_MIN_SAMPLES,
        metric=HDBSCAN_METRIC,
        cluster_selection_method="eom",    # excess of mass — stable clusters
        prediction_data=True,
    )
    labels = clusterer.fit_predict(embeddings)
    n_clusters  = len(set(labels)) - (1 if -1 in labels else 0)
    n_noise     = int((labels == -1).sum())
    noise_ratio = n_noise / max(len(labels), 1)

    log.info(
        "HDBSCAN: %d clusters, %d noise points (%.1f%% noise)",
        n_clusters, n_noise, noise_ratio * 100,
    )
    return labels


def cluster_agglomerative(embeddings: np.ndarray, n_clusters: int) -> np.ndarray:
    """
    Fallback clustering via Agglomerative (Ward linkage).

    Used when HDBSCAN noise ratio exceeds MAX_NOISE_RATIO.
    No noise points — every article gets assigned.

    Ward linkage minimises within-cluster variance, producing
    compact, roughly equal-sized clusters.
    """
    from sklearn.cluster import AgglomerativeClustering
    log.info(
        "Running Agglomerative Clustering (n_clusters=%d, linkage=%s) ...",
        n_clusters, AGGLOMERATIVE_LINKAGE,
    )
    clusterer = AgglomerativeClustering(
        n_clusters=n_clusters,
        linkage=AGGLOMERATIVE_LINKAGE,
    )
    labels = clusterer.fit_predict(embeddings)
    log.info("Agglomerative: %d clusters, 0 noise.", n_clusters)
    return labels


def run_clustering(embeddings: np.ndarray) -> np.ndarray:
    """
    Run HDBSCAN. Fall back to Agglomerative if noise ratio is too high.

    Returns final integer label array (no -1 values after noise assignment).
    """
    labels = cluster_hdbscan(embeddings)

    noise_ratio = (labels == -1).sum() / max(len(labels), 1)
    if noise_ratio > MAX_NOISE_RATIO:
        log.warning(
            "HDBSCAN noise ratio %.1f%% exceeds threshold %.0f%%. "
            "Falling back to Agglomerative Clustering.",
            noise_ratio * 100, MAX_NOISE_RATIO * 100,
        )
        # Choose n_clusters: try to match non-noise cluster count from HDBSCAN
        n_existing = len(set(labels)) - 1   # minus noise class
        n_clusters = max(n_existing, AGGLOMERATIVE_N_CLUSTERS)
        labels = cluster_agglomerative(embeddings, n_clusters)
    else:
        # Assign noise points to nearest cluster centroid
        labels = _assign_noise_to_nearest(embeddings, labels)

    return labels


def _assign_noise_to_nearest(
    embeddings: np.ndarray,
    labels: np.ndarray,
) -> np.ndarray:
    """
    Assign HDBSCAN noise points (label=-1) to the nearest cluster centroid.

    Uses cosine similarity (dot product of L2-normed vectors) for speed.
    Ensures no article remains unlabeled.
    """
    noise_mask    = labels == -1
    n_noise       = noise_mask.sum()

    if n_noise == 0:
        return labels

    log.info("Assigning %d noise points to nearest cluster ...", n_noise)

    cluster_ids   = sorted(set(labels[~noise_mask]))
    centroids     = np.array([
        embeddings[labels == cid].mean(axis=0) for cid in cluster_ids
    ])
    centroids     = normalize(centroids, norm="l2")

    noise_embeds  = embeddings[noise_mask]
    # Cosine similarity = dot product for L2-normed vectors
    similarities  = noise_embeds @ centroids.T   # (n_noise, n_clusters)
    nearest       = similarities.argmax(axis=1)

    new_labels    = labels.copy()
    noise_indices = np.where(noise_mask)[0]
    for i, idx in enumerate(noise_indices):
        new_labels[idx] = cluster_ids[nearest[i]]

    return new_labels


# =============================================================================
# SECTION 6 — TOPIC LABEL GENERATION
# =============================================================================

def generate_topic_labels(
    df: pd.DataFrame,
    labels: np.ndarray,
) -> dict[int, str]:
    """
    Generate human-readable topic labels for each cluster.

    Algorithm:
    1. Pool all keywords + entity tokens from every article in the cluster
    2. Count token frequency
    3. Check top tokens against DOMAIN_LABEL_MAP (specific domain labels take priority)
    4. Fall back to title-word analysis if domain map has no match
    5. Combine top tokens into a readable label

    Returns
    -------
    dict mapping cluster_id (int) → label (str)
    """
    cluster_labels: dict[int, str] = {}
    unique_ids = sorted(set(labels))

    for cid in unique_ids:
        mask    = labels == cid
        cluster = df[mask]
        label   = _label_for_cluster(cluster, cid)
        cluster_labels[cid] = label
        log.debug("Cluster %d (%d articles) -> '%s'", cid, mask.sum(), label)

    return cluster_labels


def _label_for_cluster(cluster: pd.DataFrame, cid: int) -> str:
    """Generate a single label string for one cluster's articles."""
    token_counts: Counter = Counter()

    for _, row in cluster.iterrows():
        # Collect keywords
        for kw in _parse_json_field(row.get("keywords")):
            token_counts[kw.lower().strip()] += 2   # weight=2

        # Collect org entities (strongest topic signal)
        for ent in _parse_json_field(row.get("entities_orgs")):
            token_counts[ent.lower().strip()] += 3   # weight=3

        # Collect people entities
        for ent in _parse_json_field(row.get("entities_people")):
            # Only last name — reduces noise
            last = ent.strip().split()[-1].lower() if ent.strip() else ""
            if last:
                token_counts[last] += 2

        # Collect location entities
        for loc in _parse_json_field(row.get("entities_locations")):
            token_counts[loc.lower().strip()] += 1

        # Collect title words (content words only)
        title = str(row.get("title") or "")
        for word in title.lower().split():
            word = word.strip(".,!?\"':-")
            if len(word) >= 4 and word.isalpha():
                token_counts[word] += 1

    if not token_counts:
        cat = str(cluster.iloc[0].get("category") or "General")
        return f"{cat} News"

    top_tokens = [tok for tok, _ in token_counts.most_common(TOP_TERMS_PER_CLUSTER)]

    # ── Priority 1: domain map lookup ────────────────────────────────────────
    for token in top_tokens:
        if token in DOMAIN_LABEL_MAP:
            return DOMAIN_LABEL_MAP[token]

    # ── Priority 2: multi-word domain map ────────────────────────────────────
    all_text = " ".join(top_tokens)
    for phrase, mapped in DOMAIN_LABEL_MAP.items():
        if " " in phrase and phrase in all_text:
            return mapped

    # ── Priority 3: combine top meaningful tokens ─────────────────────────────
    # Filter out generic noise tokens
    generic = {
        "india", "indian", "news", "report", "said", "says",
        "government", "minister", "state", "year", "new", "also",
        "people", "country", "time", "day",
    }
    meaningful = [t for t in top_tokens if t not in generic and len(t) >= 4]

    if not meaningful:
        meaningful = top_tokens

    # Capitalise and join top-N tokens
    label_tokens = meaningful[:MAX_LABEL_TOKENS]
    label = " ".join(t.title() for t in label_tokens)

    # Append category if label is very short
    if len(label) < 5:
        cat = str(cluster.iloc[0].get("category") or "General")
        label = f"{cat} News"

    return label


# =============================================================================
# SECTION 7 — SIMILARITY SCORING
# =============================================================================

def compute_similarity_scores(
    embeddings: np.ndarray,
    labels: np.ndarray,
) -> np.ndarray:
    """
    Compute each article's cosine similarity to its cluster centroid.

    Returns a float array of similarity scores (0.0 – 1.0).
    Used to identify articles that are strong cluster representatives
    vs. loosely assigned members.
    """
    scores = np.zeros(len(labels), dtype=np.float32)
    unique_ids = set(labels)

    for cid in unique_ids:
        mask     = labels == cid
        members  = embeddings[mask]
        centroid = members.mean(axis=0, keepdims=True)
        centroid = normalize(centroid, norm="l2")
        sims     = (members @ centroid.T).flatten()
        scores[mask] = np.clip(sims, 0.0, 1.0)

    return scores


# =============================================================================
# SECTION 8 — DATABASE OPERATIONS
# =============================================================================

def _get_conn():
    """Return a new psycopg2 connection."""
    s = get_db_settings()
    return psycopg2.connect(
        host=s.host, port=s.port,
        dbname=s.name, user=s.user, password=s.password,
    )


def load_enriched_articles() -> pd.DataFrame:
    """
    Load all articles from news_enriched with their NLP metadata.
    Uses SQLAlchemy engine for pd.read_sql compatibility.
    """
    sql = """
        SELECT
            article_id,
            title,
            category,
            source_name,
            published_at,
            keywords,
            entities_people,
            entities_orgs,
            entities_locations
        FROM news_enriched
        ORDER BY published_at DESC
    """
    try:
        engine = get_engine()
        with engine.connect() as conn:
            from sqlalchemy import text
            result  = conn.execute(text(sql))
            rows    = result.fetchall()
            columns = list(result.keys())
            df = pd.DataFrame(rows, columns=columns)
        log.info("Loaded %d articles from news_enriched.", len(df))
        return df
    except Exception as exc:
        log.error("Failed to load articles: %s", exc)
        raise


def write_topic_clusters(records: list[dict], conn) -> int:
    """
    Upsert topic cluster assignments.
    ON CONFLICT (article_id) DO UPDATE — idempotent.
    """
    if not records:
        return 0

    sql = """
        INSERT INTO topic_cluster (
            article_id, topic_id, topic_label,
            cluster_size, similarity_score, assigned_at
        ) VALUES (
            %(article_id)s, %(topic_id)s, %(topic_label)s,
            %(cluster_size)s, %(similarity_score)s, %(assigned_at)s
        )
        ON CONFLICT (article_id) DO UPDATE SET
            topic_id         = EXCLUDED.topic_id,
            topic_label      = EXCLUDED.topic_label,
            cluster_size     = EXCLUDED.cluster_size,
            similarity_score = EXCLUDED.similarity_score,
            assigned_at      = EXCLUDED.assigned_at
    """
    total = 0
    try:
        cursor = conn.cursor()
        conn.autocommit = False
        for i in range(0, len(records), WRITE_BATCH_SIZE):
            batch = records[i: i + WRITE_BATCH_SIZE]
            cursor.executemany(sql, batch)
            total += len(batch)
        conn.commit()
        cursor.close()
        log.info("Wrote %d topic cluster assignments.", total)
    except Exception:
        conn.rollback()
        raise
    return total


def backfill_news_enriched(records: list[dict], conn) -> int:
    """
    Update news_enriched.topic_cluster and topic_cluster_id
    so the enrichment table is always the single analytics source.
    """
    if not records:
        return 0

    sql = """
        UPDATE news_enriched SET
            topic_cluster    = %(topic_label)s,
            topic_cluster_id = %(topic_id)s,
            embedding_model  = %(embedding_model)s
        WHERE article_id = %(article_id)s
    """
    # Add embedding_model to each record
    for r in records:
        r["embedding_model"] = EMBEDDING_MODEL

    total = 0
    try:
        cursor = conn.cursor()
        conn.autocommit = False
        for i in range(0, len(records), WRITE_BATCH_SIZE):
            batch = records[i: i + WRITE_BATCH_SIZE]
            cursor.executemany(sql, batch)
            total += len(batch)
        conn.commit()
        cursor.close()
        log.info("Back-filled topic info into %d news_enriched rows.", total)
    except Exception:
        conn.rollback()
        raise
    return total


# =============================================================================
# SECTION 9 — ANALYTICS SUMMARY
# =============================================================================

def compute_analytics(
    df: pd.DataFrame,
    labels: np.ndarray,
    topic_label_map: dict[int, str],
) -> dict:
    """
    Compute and log cluster analytics.

    Returns a summary dict for downstream use.
    """
    unique_ids    = sorted(set(labels))
    n_topics      = len(unique_ids)
    cluster_sizes = Counter(labels.tolist())

    singletons    = sum(1 for s in cluster_sizes.values() if s == 1)
    largest_id    = cluster_sizes.most_common(1)[0][0]
    largest_size  = cluster_sizes.most_common(1)[0][1]
    avg_size      = sum(cluster_sizes.values()) / max(n_topics, 1)

    top10 = [
        (topic_label_map.get(cid, f"Cluster_{cid}"), cluster_sizes[cid])
        for cid, _ in cluster_sizes.most_common(10)
    ]

    log.info("=" * 55)
    log.info("TOPIC CLUSTERING ANALYTICS")
    log.info("=" * 55)
    log.info("  Total articles   : %d", len(df))
    log.info("  Total topics     : %d", n_topics)
    log.info("  Largest topic    : '%s' (%d articles)",
             topic_label_map.get(largest_id, "?"), largest_size)
    log.info("  Avg cluster size : %.1f", avg_size)
    log.info("  Singleton topics : %d", singletons)
    log.info("  Embedding model  : %s", EMBEDDING_MODEL)
    log.info("  Top 10 topics:")
    for rank, (label, size) in enumerate(top10, 1):
        log.info("    %2d. %-35s  (%d articles)", rank, label, size)
    log.info("=" * 55)

    return {
        "total_articles"  : len(df),
        "total_topics"    : n_topics,
        "largest_topic"   : topic_label_map.get(largest_id, "?"),
        "largest_size"    : largest_size,
        "avg_cluster_size": round(avg_size, 1),
        "singleton_topics": singletons,
        "top10_topics"    : top10,
        "embedding_model" : EMBEDDING_MODEL,
    }


# =============================================================================
# SECTION 10 — MAIN PIPELINE
# =============================================================================

def run_clustering_pipeline() -> dict:
    """
    Execute the full topic clustering pipeline.

    Returns a summary dict with analytics metrics.
    """
    started_at = datetime.now(timezone.utc)
    log.info("=" * 55)
    log.info("Topic Clustering Pipeline started at %s", started_at.isoformat())
    log.info("=" * 55)

    # ── Step 1: Load articles ─────────────────────────────────────────────────
    df = load_enriched_articles()
    if df.empty:
        log.warning("No articles in news_enriched. Exiting.")
        return {"total_articles": 0, "total_topics": 0}

    if len(df) < HDBSCAN_MIN_CLUSTER_SIZE:
        log.warning(
            "Only %d articles — too few for clustering. "
            "Assigning all to 'General News'.", len(df),
        )
        df["_topic_id"]    = 0
        df["_topic_label"] = "General News"
        return _write_and_summarise(df, np.zeros(len(df), dtype=int),
                                    {0: "General News"},
                                    np.ones(len(df), dtype=np.float32),
                                    started_at)

    # ── Step 2: Build article representations ────────────────────────────────
    log.info("Step 2: Building article representations ...")
    texts = [build_article_text(row) for _, row in df.iterrows()]

    # ── Step 3: Generate embeddings ───────────────────────────────────────────
    log.info("Step 3: Generating embeddings ...")
    embeddings = generate_embeddings(texts)

    # ── Step 4: Cluster ───────────────────────────────────────────────────────
    log.info("Step 4: Running clustering ...")
    labels = run_clustering(embeddings)

    # ── Step 5: Generate topic labels ─────────────────────────────────────────
    log.info("Step 5: Generating topic labels ...")
    topic_label_map = generate_topic_labels(df, labels)

    # ── Step 6: Compute similarity scores ─────────────────────────────────────
    log.info("Step 6: Computing similarity scores ...")
    scores = compute_similarity_scores(embeddings, labels)

    return _write_and_summarise(df, labels, topic_label_map, scores, started_at)


def _write_and_summarise(
    df           : pd.DataFrame,
    labels       : np.ndarray,
    topic_label_map : dict[int, str],
    scores       : np.ndarray,
    started_at   : datetime,
) -> dict:
    """Write results to DB and return analytics summary."""

    assigned_at   = datetime.now(timezone.utc)
    cluster_sizes = Counter(labels.tolist())

    # ── Build output records ──────────────────────────────────────────────────
    records: list[dict] = []
    for i, (_, row) in enumerate(df.iterrows()):
        cid = int(labels[i])
        records.append({
            "article_id"      : str(row["article_id"]),
            "topic_id"        : cid,
            "topic_label"     : topic_label_map.get(cid, f"Topic_{cid}"),
            "cluster_size"    : cluster_sizes[cid],
            "similarity_score": round(float(scores[i]), 4),
            "assigned_at"     : assigned_at,
        })

    # ── Write to topic_cluster ────────────────────────────────────────────────
    conn = _get_conn()
    try:
        log.info("Step 7: Writing %d topic assignments to topic_cluster ...", len(records))
        write_topic_clusters(records, conn)

        log.info("Step 8: Back-filling news_enriched ...")
        backfill_news_enriched(records, conn)
    finally:
        conn.close()

    # ── Analytics ─────────────────────────────────────────────────────────────
    summary = compute_analytics(df, labels, topic_label_map)
    finished_at = datetime.now(timezone.utc)
    summary["duration_s"]   = round((finished_at - started_at).total_seconds(), 2)
    summary["started_at"]   = started_at.isoformat()
    summary["finished_at"]  = finished_at.isoformat()

    log.info("Topic Clustering Pipeline complete in %.2fs.", summary["duration_s"])
    return summary


# =============================================================================
# SECTION 11 — ENTRY POINT
# =============================================================================

def main() -> None:
    try:
        summary = run_clustering_pipeline()
        log.info(
            "Clustering done: %d topics from %d articles.",
            summary.get("total_topics", 0),
            summary.get("total_articles", 0),
        )
        sys.exit(0)
    except Exception as exc:
        log.error("Topic clustering pipeline failed: %s", exc)
        sys.exit(1)


if __name__ == "__main__":
    main()
