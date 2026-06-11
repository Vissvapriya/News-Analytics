# Schema Documentation
## GenAI-Powered Indian News Intelligence Platform — Stage 2

---

## Layer Overview

```
raw_news          ← API landing zone (append-only)
    ↓
clean_news        ← validated, deduplicated, normalised
    ↓
news_enriched     ← NLP output (entities, keywords, sentiment, topic)
    ↓
fact_*            ← pre-aggregated analytics tables (Power BI / Streamlit)
```

---

## 1. `raw_news`

**Layer:** Ingestion Landing Zone
**Purpose:** Stores every article received from all API sources after field-level
standardisation. Never modified after insert. Acts as an audit log and reprocessing
source if downstream pipelines need to be re-run.

| Column | Type | Notes |
|---|---|---|
| article_id | TEXT PK | SHA-256 hash of `(source_name + url)` — deterministic dedup key |
| title | TEXT NOT NULL | |
| description | TEXT | |
| content | TEXT | full body where available |
| source_name | TEXT NOT NULL | e.g. `"The Hindu"` |
| source_url | TEXT | homepage of publisher |
| author | TEXT | |
| url | TEXT NOT NULL | canonical article URL |
| published_at | TIMESTAMPTZ | always stored in UTC |
| category | TEXT | as provided by the API |
| country | TEXT | default `'in'` |
| language | TEXT | default `'en'` |
| ingested_at | TIMESTAMPTZ | pipeline insert time |
| api_source | TEXT | `'newsapi'` / `'gnews'` / `'newsdata'` / `'rss'` |

**Key indexes:** `ingested_at`, `published_at`, `api_source`

---

## 2. `clean_news`

**Layer:** Cleaning / Quality Layer
**Purpose:** Deduplicated, validated articles ready for NLP processing.
`has_content` and `is_duplicate` flags allow the NLP pipeline to skip low-quality
records without deleting them.

| Column | Type | Notes |
|---|---|---|
| article_id | TEXT PK | same id preserved from `raw_news` |
| … (core fields) | | same structure as `raw_news` |
| cleaned_at | TIMESTAMPTZ | when the cleaning job ran |
| has_content | BOOLEAN | TRUE if `content` is non-empty |
| is_duplicate | BOOLEAN | TRUE if a near-duplicate was found |

**Key indexes:** `published_at`, `source_name`, `category`, `has_content`

---

## 3. `news_enriched`

**Layer:** NLP Enrichment Layer
**Purpose:** The primary analytics foundation. Every downstream fact table is built
by aggregating from `news_enriched`. Stores all NLP outputs as structured columns.
JSONB is used for multi-value outputs (keywords, entities) to avoid a separate
junction table at this scale.

| Column | Type | Notes |
|---|---|---|
| article_id | TEXT PK | FK to `clean_news` |
| title | TEXT | |
| category | TEXT | |
| source_name | TEXT | |
| published_at | TIMESTAMPTZ | |
| keywords | JSONB | `["inflation","rbi"]` |
| entities_people | JSONB | `["Modi","Kejriwal"]` |
| entities_orgs | JSONB | `["ISRO","Tata"]` |
| entities_locations | JSONB | `["Mumbai","Bengaluru"]` |
| detected_state | TEXT | normalised to official state name |
| detected_city | TEXT | |
| topic_cluster | TEXT | human-readable topic label |
| topic_cluster_id | INTEGER | numeric cluster id |
| sentiment_label | TEXT | `positive` / `negative` / `neutral` |
| sentiment_score | NUMERIC(5,4) | -1.0 to 1.0 |
| embedding_model | TEXT | model name used for clustering |
| enriched_at | TIMESTAMPTZ | |

**Key indexes:** `published_at`, `topic_cluster`, `detected_state`, `category`,
`source_name`, composite `(topic_cluster, published_at)`,
`(detected_state, published_at)`, GIN on `keywords`, `entities_people`, `entities_orgs`

---

## 4. `fact_topic_trends`

**Layer:** Analytics Warehouse
**Purpose:** Pre-aggregated daily article counts per topic cluster. Powers the
"Trending Topics" dashboard page and the AI chat engine's trend queries.
`growth_rate` and `trend_score` are computed by `trend_detection.py`.

| Column | Type | Notes |
|---|---|---|
| id | SERIAL PK | |
| trend_date | DATE | |
| topic_cluster | TEXT | |
| article_count | INTEGER | total articles that day |
| avg_sentiment | NUMERIC(5,4) | |
| positive / negative / neutral_count | INTEGER | sentiment breakdown |
| prev_day_count | INTEGER | populated by trend pipeline |
| growth_rate | NUMERIC(8,4) | `(today - prev) / prev × 100` |
| trend_score | NUMERIC(10,4) | `growth_rate × article_count` |

**Business question:** *"What topics are trending and how fast are they growing?"*

---

## 5. `fact_category_trends`

**Layer:** Analytics Warehouse
**Purpose:** Daily volume per editorial category (politics, sports, business, tech…).
Answers coverage-mix and category-dominance questions.

| Column | Type | Notes |
|---|---|---|
| id | SERIAL PK | |
| trend_date | DATE | |
| category | TEXT | |
| article_count | INTEGER | |
| source_count | INTEGER | distinct sources covering this category |
| avg_sentiment | NUMERIC(5,4) | |
| prev_day_count | INTEGER | |
| growth_rate | NUMERIC(8,4) | |

**Business question:** *"Which categories dominate Indian news coverage?"*

---

## 6. `fact_state_trends`

**Layer:** Analytics Warehouse
**Purpose:** Daily article volume per Indian state. Powers the choropleth map in
Power BI and the State Analytics page in Streamlit.
`category_breakdown` is stored as JSONB to avoid a wide pivot table.

| Column | Type | Notes |
|---|---|---|
| id | SERIAL PK | |
| trend_date | DATE | |
| state_name | TEXT | official state name |
| article_count | INTEGER | |
| category_breakdown | JSONB | `{"politics":12,"sports":4}` |
| avg_sentiment | NUMERIC(5,4) | |
| top_topic | TEXT | dominant topic that day |
| prev_day_count | INTEGER | |
| growth_rate | NUMERIC(8,4) | |

**Business question:** *"Which states generate the most news? Which are growing fastest?"*

---

## 7. `fact_source_coverage`

**Layer:** Analytics Warehouse
**Purpose:** Daily contribution metrics per news publisher. Reveals source bias,
category specialisation, and coverage breadth.

| Column | Type | Notes |
|---|---|---|
| id | SERIAL PK | |
| coverage_date | DATE | |
| source_name | TEXT | |
| article_count | INTEGER | |
| category_count | INTEGER | distinct categories covered |
| avg_sentiment | NUMERIC(5,4) | |
| top_category | TEXT | |
| top_topic | TEXT | |

**Business question:** *"Which publishers contribute the most? Do sources specialise?"*

---

## 8. `fact_entity_mentions`

**Layer:** Analytics Warehouse
**Purpose:** Daily mention frequency per named entity, split by type
(person / org / location). Powers entity spotlight and People-in-the-News features.

| Column | Type | Notes |
|---|---|---|
| id | SERIAL PK | |
| mention_date | DATE | |
| entity_name | TEXT | |
| entity_type | TEXT | `'person'` / `'org'` / `'location'` |
| mention_count | INTEGER | total mentions across all articles |
| article_count | INTEGER | distinct articles mentioning the entity |
| associated_topics | JSONB | top co-occurring topics |
| avg_sentiment | NUMERIC(5,4) | sentiment of articles mentioning entity |
| prev_day_count | INTEGER | |
| growth_rate | NUMERIC(8,4) | |

**Business question:** *"Which entities appear most? Who is rising in the news?"*

---

## 9. `fact_emerging_topics`

**Layer:** Analytics Warehouse
**Purpose:** Identifies topics that have spiked beyond a statistical threshold
compared to their 7-day rolling baseline. This is the "breaking news radar" table.

| Column | Type | Notes |
|---|---|---|
| id | SERIAL PK | |
| detection_date | DATE | |
| topic_cluster | TEXT | |
| article_count | INTEGER | |
| baseline_avg | NUMERIC(8,2) | 7-day rolling mean |
| growth_rate | NUMERIC(8,4) | |
| trend_score | NUMERIC(10,4) | |
| status | TEXT | `'emerging'` / `'trending'` / `'declining'` |
| top_keywords | JSONB | `["budget","fiscal","deficit"]` |
| top_sources | JSONB | top 3 sources covering it |
| sample_headline | TEXT | one representative headline |

**Business question:** *"What breaking stories should I pay attention to right now?"*

---

## Index Strategy

| Pattern | Index Type | Rationale |
|---|---|---|
| Date-range filters | B-tree DESC | Time-series dashboard queries |
| Composite (entity, date) | B-tree | Fact table time-series drill-downs |
| JSONB array containment | GIN | `keywords @> '["rbi"]'` style queries |
| Sort-by-count leaderboards | B-tree DESC on count | Top-N queries without sort step |
| Status filters | B-tree | Low-cardinality but frequent filter |

---

## JSONB Design Rationale

JSONB is used instead of normalised junction tables for:
- `keywords`, `entities_*` in `news_enriched`
- `category_breakdown`, `top_keywords`, `top_sources`, `associated_topics` in fact tables

**Reason:** At this stage the number of keywords/entities per article is bounded and
variable. GIN indexes make JSONB containment queries fast. If query volume grows,
these can be normalised into junction tables without changing the upstream pipeline.
