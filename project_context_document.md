PROJECT CONTEXT DOCUMENT
GENAI-POWERED INDIAN NEWS INTELLIGENCE PLATFORM

PROJECT GOAL
Build a complete end-to-end Data Engineering + GenAI platform that continuously collects Indian news from multiple sources, processes and enriches the data, stores it in a centralized warehouse, performs analytics and trend detection, and enables natural-language querying through an LLM-powered analytics interface.

The project should demonstrate strong skills in:

• Data Ingestion
• ETL / ELT Pipelines
• Data Warehousing
• Data Modeling
• NLP Processing
• Analytics Engineering
• Power BI Reporting
• GenAI Integration
• Text-to-SQL Systems
• AI Insight Generation
• End-to-End Automation

The final system should allow a user to ask questions such as:

"Which states had the highest increase in political news during the last 30 days?"

and automatically receive:

• SQL-generated results
• Interactive visualizations
• AI-generated business insights

====================================================
IMPORTANT DESIGN DECISIONS FINALIZED
====================================================

1. AIRFLOW WILL NOT BE USED

The project must remain achievable within 9–12 days.

Automation will be handled using:

• Windows Task Scheduler

or

• Cron Jobs

instead of Airflow.

The objective is to demonstrate automation, not orchestration complexity.

----------------------------------------------------

2. MULTIPLE NEWS SOURCES MUST BE USED

Do NOT depend on a single news API.

Use a combination of:

• NewsAPI
• GNews
• NewsData.io

Optional:

• RSS Feeds
    - Times of India
    - The Hindu
    - NDTV
    - Indian Express

Reason:

Free API limitations.
More diverse news coverage.
Better analytics.
Improved trend detection.

----------------------------------------------------

3. DIFFERENT API JSON STRUCTURES MUST BE STANDARDIZED

Every source returns a different JSON format.

Before storage, all sources must be transformed into one common schema.

Example Unified Schema:

article_id
title
description
content
source_name
source_url
author
published_at
category
country
language
url
ingested_at

All incoming data must be mapped into this schema before insertion.

This standardization layer is one of the key Data Engineering components.

----------------------------------------------------

4. PYSPARK DECISION

PySpark may be used in the transformation layer.

However:

This project does not require Spark-scale data.

For portfolio purposes:

• Pandas is sufficient
• PySpark can be added to demonstrate Big Data skills

Recommended:

Use Pandas first.

Optionally create a PySpark version of transformation scripts for resume value.

----------------------------------------------------

5. DATA WAREHOUSE DECISION

Preferred warehouse:

PostgreSQL Database


For SQL analytics, PostgreSQL remains the cleaner option.

Raw Storage:
PostgreSQL

Analytics Warehouse:
PostgreSQL

If simplicity is preferred:

Use PostgreSQL only.

----------------------------------------------------

6. NLP PROCESSING LOCATION

NLP processing belongs AFTER ingestion and cleaning.

Pipeline:

API
→ Raw Storage
→ Cleaning Layer
→ NLP Layer
→ Analytics Tables

NLP should never run directly on incoming API responses.

----------------------------------------------------

7. GENAI MODEL DECISION

Recommended:

Google Gemini

Reasons:

• Free tier available
• Strong text generation
• Strong Text-to-SQL capability
• Easy API integration

Alternative:

Hugging Face Models

Good for:

• Sentiment Analysis
• Topic Classification
• Embeddings
• NER

Recommended hybrid approach:

Gemini:
    Text-to-SQL
    Insight Generation

Hugging Face:
    NLP Enrichment

----------------------------------------------------

8. ONE LAPTOP VS TWO LAPTOPS

For project implementation:

One laptop is enough.

Logical architecture:

Machine 1:
    Data Ingestion
    ETL
    NLP
    Warehouse
    Power BI
    Streamlit
    GenAI

All components can run on one system.

Two-machine architecture is unnecessary for this portfolio project.

====================================================
COMPLETE ARCHITECTURE
====================================================

News Sources
(NewsAPI + GNews + NewsData + RSS)

            ↓

Ingestion Layer

            ↓

Raw News Storage

            ↓

Cleaning Layer

            ↓

NLP Enrichment Layer

            ↓

Topic Clustering Layer

            ↓

Analytics Fact Tables

            ↓

Data Warehouse

            ↓

Power BI

AND

            ↓

GenAI Analytics Layer

            ↓

Text-to-SQL

            ↓

Visualization Engine

            ↓

Insight Generation

            ↓

Streamlit Interface

====================================================
PROJECT PHASES
====================================================

PHASE 0 — PROJECT SETUP

Create project structure:

project_root/

├── ingestion/
├── transformation/
├── analytics/
├── genai/
├── dashboard/
├── sql/
├── data/
├── docs/
├── notebooks/
├── requirements.txt
└── README.md

----------------------------------------------------

PHASE 1 — DEFINE BUSINESS QUESTIONS

Questions to answer:

• What topics are trending?
• Which topics are growing fastest?
• Which states generate most news?
• Which states are growing fastest?
• Which publishers contribute most?
• Which entities appear most frequently?
• Which topics dominate coverage?
• What emerging stories are appearing?

Every table must answer at least one business question.

----------------------------------------------------

PHASE 2 — SOURCE INGESTION

Create:

ingest_news.py

Workflow:

API
→ JSON
→ DataFrame
→ Standardized Schema
→ Database

Tasks:

• API calls
• Field extraction
• Schema mapping
• Timestamp creation
• Deduplication
• Storage

----------------------------------------------------

PHASE 3 — RAW STORAGE

Table:

raw_news

Purpose:

Landing zone.

No analytics should run here.

Store original standardized news.

----------------------------------------------------

PHASE 4 — DATA CLEANING

Create:

clean_news.py

Tasks:

• Remove duplicates
• Remove empty titles
• Remove empty content
• Standardize categories
• Validate URLs
• Convert timestamps
• Quality checks

Output:

clean_news

----------------------------------------------------

PHASE 5 — NLP ENRICHMENT

Libraries:

• spaCy
• Hugging Face Transformers

Tasks:

• Tokenization
• NER
• Keyword Extraction
• Topic Detection
• Sentiment Analysis

Outputs:

People
Organizations
Locations
Keywords
Sentiment

----------------------------------------------------

PHASE 6 — ENRICHED DATA MODEL

Table:

news_enriched

Columns:

article_id
title
category
source
published_at
keywords
entities
state
city
topic
sentiment

Purpose:

Primary analytics foundation.

All dashboards should use enriched data.

----------------------------------------------------

PHASE 7 — TOPIC CLUSTERING

Problem:

Many articles belong to the same story.

Examples:

Virat Kohli
RCB Match
IPL Final

should become:

IPL

Methods:

• Sentence Transformers
• Gemini Embeddings

Output:

topic_cluster

Every article receives a topic group.

----------------------------------------------------

PHASE 8 — TREND DETECTION

Create:

topic_daily_counts

Columns:

date
topic
article_count

Trend Formula:

trend_score =
growth_rate × article_count

Purpose:

Identify emerging stories automatically.

No LLM required here.

This is analytics logic.

----------------------------------------------------

PHASE 9 — ANALYTICS FACT TABLES

Create:

fact_topic_trends

fact_category_trends

fact_state_trends

fact_source_coverage

fact_entity_mentions

fact_emerging_topics

These tables power dashboards and AI analytics.

----------------------------------------------------

PHASE 10 — SQL ANALYTICS LAYER

Create reusable SQL files:

top_topics.sql

top_states.sql

top_publishers.sql

emerging_topics.sql

entity_analysis.sql

Store and test all queries.

----------------------------------------------------

PHASE 11 — POWER BI

Build dashboards:

Dashboard 1:
Overview

KPIs:
• Total Articles
• Total Sources
• Total Topics
• Total States

Dashboard 2:
Trending Topics

Dashboard 3:
Category Analysis

Dashboard 4:
State Analysis

Dashboard 5:
Publisher Analysis

----------------------------------------------------

PHASE 12 — GENAI TEXT-TO-SQL ENGINE

Create:

genai_service.py

Workflow:

User Question
↓
Gemini
↓
Generated SQL
↓
Validation
↓
Execution
↓
Results

Security:

Only allow:

SELECT

Block:

DELETE
DROP
UPDATE
INSERT
ALTER

----------------------------------------------------

PHASE 13 — AUTO VISUALIZATION ENGINE

Create:

chart_generator.py

Rules:

2 columns
→ Bar Chart

Time column
→ Line Chart

State column
→ Map

Technology:

Plotly

Charts generated automatically.

----------------------------------------------------

PHASE 14 — AI INSIGHT ENGINE

After SQL execution:

DataFrame Summary
↓
Gemini
↓
Insight Generation

Outputs:

• Key Findings
• Trends
• Growth Patterns
• Important Observations
• Executive Summary

----------------------------------------------------

PHASE 15 — STREAMLIT APPLICATION

Pages:

Page 1:
Overview Dashboard

Page 2:
Trend Analytics

Page 3:
State Analytics

Page 4:
Publisher Analytics

Page 5:
AI Analytics Chat

Workflow:

Question
↓
Gemini
↓
SQL
↓
Warehouse
↓
Results
↓
Visualization
↓
Insights

----------------------------------------------------

PHASE 16 — TESTING

Validate:

API → Warehouse

Warehouse → Analytics Tables

Analytics Tables → Power BI

Question → SQL

SQL → Charts

Charts → Insights

End-to-end system must function.

----------------------------------------------------

PHASE 17 — DOCUMENTATION

README must include:

• Objective
• Architecture
• Tech Stack
• Database Schema
• Pipeline Flow
• Dashboard Screenshots
• GenAI Workflow
• Setup Instructions
• Future Enhancements

====================================================
FINAL DATA FLOW
====================================================

NewsAPI
GNews
NewsData.io
RSS Feeds

        ↓

Python Ingestion

        ↓

raw_news

        ↓

clean_news

        ↓

NLP Processing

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

Power BI Dashboards

AND

        ↓

Streamlit

        ↓

Natural Language Question

        ↓

Gemini

        ↓

SQL Generation

        ↓

Warehouse Query

        ↓

Results

        ↓

Plotly Visualization

        ↓

AI Insight Generation

        ↓

Final User Output

(TABLE + CHART + INSIGHTS)

====================================================
PORTFOLIO VALUE
====================================================

This is not merely a News ETL Project.

It is a complete News Intelligence Platform demonstrating:

• Data Engineering
• ETL Pipelines
• Data Warehousing
• Analytics Engineering
• NLP
• Trend Detection
• Power BI
• GenAI
• Text-to-SQL
• AI Insight Generation
• Interactive Analytics Applications

The final outcome should resemble a production-grade AI-powered news intelligence system rather than a simple news dashboard.