# Live project link - 
# Olist Brazilian E-Commerce — Production Analytics Project

> End-to-end analytics pipeline: data ingestion → ETL → KPI engine → SQL analytics → Streamlit dashboard

---

## Business Value

- Identifies **R$2M+ retention opportunity** from repeat purchase gap
- Surfaces **top delivery failure routes** costing NPS points
- Provides **RFM customer segmentation** for targeted marketing
- Delivers **seller performance ranking** for marketplace quality control

---

## Tech Stack

| Layer | Technology |
|-------|-----------|
| Language | Python 3.10+ |
| Data Processing | Pandas, NumPy |
| Database | SQLite via SQLAlchemy |
| Visualization | Plotly, Seaborn |
| Dashboard | Streamlit |
| Logging | Loguru |
| BI Design | Power BI (plan included) |

---

## Project Structure
olist_analytics/
├── data/{raw, cleaned, processed}
├── database/analytics.db
├── logs/pipeline.log
├── scripts/
│   ├── config.py          # Paths, DB URL, file mappings
│   ├── utils.py           # Logging, timers, validators
│   ├── ingest_db.py       # CSV → SQLite (raw tables)
│   ├── transform.py       # Staging + fact table ETL
│   ├── kpi_engine.py      # All KPI computations
│   └── create_summary.py  # Advanced SQL analytics
├── dashboard/streamlit_app.py
├── reports/executive_report.md
├── requirements.txt
└── README.md

---

## Setup & Run

```bash
# 1. Clone and set up environment
python -m venv venv && source venv/bin/activate
pip install -r requirements.txt

# 2. Download dataset (Kaggle credentials required)
python -c "
import kagglehub
path = kagglehub.dataset_download('olistbr/brazilian-ecommerce')
print(path)
"
# Copy CSV files to data/raw/

# 3. Run the pipeline in order
python scripts/ingest_db.py
python scripts/transform.py
python scripts/kpi_engine.py
python scripts/create_summary.py

# 4. Launch dashboard
streamlit run dashboard/streamlit_app.py
```

---

## Key Insights (Resume-Ready)

- Built end-to-end analytics pipeline processing 100K+ orders across 9 normalized tables
- Engineered RFM customer segmentation revealing 60%+ at-risk customer base
- Identified delivery delay as #1 driver of negative reviews via correlation analysis
- Designed Streamlit dashboard with 5 analysis pages, interactive KPI cards, and CSV exports
- Quantified R$2M+ retention opportunity from 3%→8% repeat purchase improvement

---

## Power BI Dashboard Plan

**Page 1 — Executive Summary**
- KPI cards: Revenue, Orders, AOV, Review Score, Late Rate
- Line chart: Monthly revenue trend with YoY overlay
- Bar chart: Top 10 categories and states
- Slicer: Year, Month, State, Category

**Page 2 — Delivery Operations**
- Matrix: Seller state → Customer state with late % heatmap
- Histogram: Delivery delay distribution
- Bar: Day-of-week order volume
- KPI: Avg delivery days by state

**Page 3 — Customer Analytics**
- Donut: RFM segment distribution
- Scatter: Recency vs Monetary
- Table: Segment summary with drill-through
- KPI: Repeat rate, credit card %, AOV by segment

**DAX Measures:**
```dax
Total Revenue = SUM(fct_order_items[price])
AOV = DIVIDE([Total Revenue], DISTINCTCOUNT(fct_order_items[order_id]))
Late Delivery Rate = 
    DIVIDE(
        CALCULATE(COUNTROWS(stg_orders), stg_orders[is_late] = TRUE()),
        COUNTROWS(stg_orders)
    )
Avg Review Score = AVERAGE(stg_reviews[review_score])
MoM Revenue Growth = 
    VAR CurrentMonth = [Total Revenue]
    VAR PrevMonth = CALCULATE([Total Revenue], DATEADD(kpi_monthly_revenue[year_month], -1, MONTH))
    RETURN DIVIDE(CurrentMonth - PrevMonth, PrevMonth)
```
