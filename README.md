# GenAI-Powered Indian News Intelligence Platform

A production-grade news analytics platform that ingests multi-source Indian news,
enriches it with NLP and GenAI, and surfaces insights through dashboards and a
conversational AI analytics interface.

---

## Architecture Overview

```
News APIs → Ingestion → PostgreSQL (raw) → Cleaning → Enrichment (NLP)
         → Topic Clustering → Fact Tables → Streamlit Dashboard
         → GenAI Layer (Text-to-SQL, Auto-Viz, Insight Engine)
```

---

## Project Structure

```
├── ingestion/          # API clients and raw ingestion scripts
├── transformation/     # Cleaning, NLP enrichment pipelines
├── analytics/          # Topic clustering, trend detection, fact tables
├── genai/              # Text-to-SQL, chart generation, insight engine
├── dashboard/          # Streamlit application
├── sql/                # DDL and analytical SQL scripts
├── data/               # Local data files (gitignored)
├── docs/               # Architecture diagrams and documentation
├── logs/               # Rotating application logs (gitignored)
├── notebooks/          # Exploratory analysis notebooks
├── config.py           # Centralised typed configuration
├── db_config.py        # SQLAlchemy engine and session factory
├── logging_config.py   # Logging setup
├── requirements.txt
└── .env.example
```

---

## Setup

### 1. Clone the repository
```bash
git clone <repo-url>
cd GenAI-Powered-News-Intelligence
```

### 2. Create and activate virtual environment
```bash
python -m venv .venv

# Windows
.venv\Scripts\activate

# macOS / Linux
source .venv/bin/activate
```

### 3. Install dependencies
```bash
pip install --upgrade pip
pip install -r requirements.txt
python -m spacy download en_core_web_sm
```

### 4. Configure environment
```bash
cp .env.example .env
# Edit .env and fill in your credentials
```

### 5. Create PostgreSQL database
```sql
CREATE DATABASE news_warehouse;
```

### 6. Verify database connection
```bash
python -c "from database.test_connection import test_connection; test_connection()"
```

### 7. Apply database schema and build fact tables
```bash
python run_schema.py
python analytics/build_fact_tables.py --all
```

### 8. Launch the Streamlit dashboard
```bash
python automation/run_dashboard.py
# or (recommended — sets PYTHONPATH automatically):
streamlit run streamlit_app.py
```

Open `http://localhost:8501` in your browser.

**Dashboards:** Executive Overview · Trending Topics · Category Analysis · State Analysis · Publisher Analysis · AI Analytics

Set `GEMINI_API_KEY` in `.env` to enable the AI Analytics page (Text-to-SQL).

---

## Stages

| Stage | Description | Status |
|-------|-------------|--------|
| 1  | Project Initialization | ✅ Done |
| 2  | Database Schema Design | ✅ Done |
| 3  | Multi-Source Ingestion | 🔜 |
| 4  | Ingestion Automation | 🔜 |
| 5  | Data Cleaning | 🔜 |
| 6  | NLP Enrichment | 🔜 |
| 7  | Topic Clustering | 🔜 |
| 8  | Trend Detection | 🔜 |
| 9  | Analytics Fact Tables | 🔜 |
| 10 | SQL Analytics Layer | 🔜 |
| 11 | Streamlit Dashboards | ✅ Done |
| 12 | Text-to-SQL (GenAI) | ✅ Done |
| 13 | Auto Visualization | ✅ Done |
| 14 | AI Insight Engine | ✅ Done |
| 15 | Streamlit Application | ✅ Done |
| 16 | End-to-End Testing | 🔜 |
| 17 | Documentation | 🔜 |

---

## News Sources

- [NewsAPI](https://newsapi.org/)
- [GNews](https://gnews.io/)
- [NewsData.io](https://newsdata.io/)

---

## Tech Stack

- Python 3.11+, PostgreSQL, SQLAlchemy
- spaCy, HuggingFace Transformers, Sentence Transformers
- Google Gemini, OpenAI / AWS Bedrock
- Streamlit, Plotly
- APScheduler

---

## License

MIT
