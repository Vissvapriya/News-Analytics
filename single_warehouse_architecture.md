# ARCHITECTURE DOCUMENT

PROJECT:
GenAI-Powered Indian News Intelligence Platform

=================================================
HIGH LEVEL ARCHITECTURE
=================================================

                    ┌────────────────────┐
                    │   News Sources     │
                    │--------------------│
                    │ NewsAPI            │
                    │ GNews              │
                    │ NewsData.io        │
                    │ RSS Feeds          │
                    └─────────┬──────────┘
                              │
                              ▼

                    ┌────────────────────┐
                    │ Ingestion Layer    │
                    │--------------------│
                    │ Python             │
                    │ requests           │
                    │ Scheduler/Cron     │
                    └─────────┬──────────┘
                              │
                              ▼

                    ┌────────────────────┐
                    │ raw_news           │
                    │ PostgreSQL         │
                    └─────────┬──────────┘
                              │
                              ▼

                    ┌────────────────────┐
                    │ Cleaning Layer     │
                    │--------------------│
                    │ Pandas             │
                    │ Data Validation    │
                    │ Deduplication      │
                    └─────────┬──────────┘
                              │
                              ▼

                    ┌────────────────────┐
                    │ clean_news         │
                    │ PostgreSQL         │
                    └─────────┬──────────┘
                              │
                              ▼

                    ┌────────────────────┐
                    │ NLP Layer          │
                    │--------------------│
                    │ spaCy              │
                    │ Transformers       │
                    │ Sentiment          │
                    │ Entity Extraction  │
                    │ Keywords           │
                    └─────────┬──────────┘
                              │
                              ▼

                    ┌────────────────────┐
                    │ news_enriched      │
                    │ PostgreSQL         │
                    └─────────┬──────────┘
                              │
                              ▼

                    ┌────────────────────┐
                    │ Topic Clustering   │
                    │--------------------│
                    │ Sentence           │
                    │ Transformers       │
                    └─────────┬──────────┘
                              │
                              ▼

                    ┌────────────────────┐
                    │ Trend Detection    │
                    │--------------------│
                    │ Growth Rate        │
                    │ Volume Analysis    │
                    │ Recency Score      │
                    └─────────┬──────────┘
                              │
                              ▼

            ┌─────────────────────────────────┐
            │ Analytics Warehouse Layer       │
            ├─────────────────────────────────┤
            │ fact_topic_trends               │
            │ fact_category_trends            │
            │ fact_state_trends               │
            │ fact_source_coverage            │
            │ fact_entity_mentions            │
            │ fact_emerging_topics            │
            └──────────────┬──────────────────┘
                           │
            ┌──────────────┴──────────────┐
            │                             │
            ▼                             ▼

 ┌────────────────────┐      ┌────────────────────┐
 │ Power BI           │      │ Streamlit App      │
 │ Dashboards         │      │ AI Analytics UI    │
 └────────────────────┘      └─────────┬──────────┘
                                       │
                                       ▼

                          ┌────────────────────┐
                          │ Gemini Layer       │
                          │--------------------│
                          │ Text-to-SQL        │
                          │ Insight Generation │
                          └─────────┬──────────┘
                                    │
                                    ▼

                          ┌────────────────────┐
                          │ PostgreSQL         │
                          │ Query Execution    │
                          └─────────┬──────────┘
                                    │
                                    ▼

                          ┌────────────────────┐
                          │ Plotly Engine      │
                          │ Auto Charts        │
                          └─────────┬──────────┘
                                    │
                                    ▼

                          ┌────────────────────┐
                          │ Final Output       │
                          │--------------------│
                          │ Table              │
                          │ Chart              │
                          │ AI Insights        │
                          └────────────────────┘

=================================================
DATA FLOW
=================================================

News APIs
    ↓
Ingestion
    ↓
raw_news
    ↓
clean_news
    ↓
news_enriched
    ↓
Topic Clustering
    ↓
Trend Detection
    ↓
Analytics Fact Tables
    ↓
PostgreSQL Warehouse
    ↓
Power BI

AND

    ↓
Streamlit
    ↓
Gemini Text-to-SQL
    ↓
Warehouse Query
    ↓
Plotly Visualization
    ↓
AI Insights