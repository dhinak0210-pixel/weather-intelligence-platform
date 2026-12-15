# Setup, Operations & Demo Guide

## 1. Prerequisites

- **Backend / Pipeline (Linux, macOS, or Windows):**
  - Python `3.10+` (verified on Python `3.14.4`)
  - Git
  - Internet access to `api.open-meteo.com` and `air-quality-api.open-meteo.com` (no API key required)
- **Visualization (Windows Only):**
  - Microsoft Power BI Desktop (free download from Microsoft Store or powerbi.microsoft.com)

---

## 2. Installation Instructions

```bash
# 1. Clone or enter the project directory
cd "Live Weather and Air Quality Monitor"

# 2. Create and activate Python virtual environment
python3 -m venv .venv
source .venv/bin/activate        # On Windows PowerShell: .venv\Scripts\Activate.ps1

# 3. Install dependencies
pip install -r requirements.txt

# 4. Copy .env.example to .env and configure credentials (required for Docker Compose)
cp .env.example .env
# Edit .env and set POSTGRES_PASSWORD (no fallback password in docker-compose.yml) and optional API_KEY
```

---

## 3. Running the Pipeline

### One-Time Manual Pipeline Execution
```bash
# Step 1: Ingest weather, air quality, and forecast data for all cities in data/cities.csv
python -m scripts.ingest

# Step 2: Evaluate environmental alert thresholds (creates/updates/resolves alerts)
python -m scripts.alert_engine

# Step 3: Compute analytical summaries & dimension tables
python -m scripts.transform
python -m scripts.calculate_metrics

# Step 4: Export clean star-schema CSVs for Power BI
python -m scripts.export_powerbi
```

### Automated 15-Minute Scheduler
```bash
# Run continuously every 15 minutes with alerts + Power BI export after each run
python -m scripts.scheduler --with-pipeline

# Run a quick 2-cycle verification test (5-second interval)
python -m scripts.scheduler --interval-seconds 5 --max-runs 2 --with-pipeline
```

### Running the Automated QA Test Suite
```bash
pytest -v
```

---

## 4. Connecting Microsoft Power BI Desktop (Windows)

> Power BI Desktop is Windows-only. Copy the project folder (or sync `data/processed/powerbi/`) to a Windows machine to build and refresh the `.pbix` report.

1. Open **Power BI Desktop** → **Home → Get Data → Blank Query** → **Advanced Editor**.
2. Create the `DataFolderPath` parameter from `reports/power_query.m` and set it to your Windows path (e.g., `C:\weather-air-monitor\data\processed\powerbi`).
3. Create the 7 queries (`cities`, `date_dimension`, `weather_readings`, `air_quality_readings`, `forecast`, `alerts`, `ingestion_runs`) using the M scripts in `reports/power_query.m`.
4. Click **Close & Apply**.
5. Open **Model View** and verify the 8 one-to-many (`1 : *`, Single cross-filter) relationships defined in `reports/data_dictionary.md`.
6. Right-click `date_dimension` → **Mark as date table** → choose `date`.
7. In **Data View**, select `cities[latitude]` → **Data category: Latitude**, and `cities[longitude]` → **Data category: Longitude**.
8. Create a **New Table** `MetricSelector` and add all 14+ DAX measures from `reports/dax_measures.dax`.
9. Build the 5 report pages following `reports/dashboard_design.md`.
10. Whenever `python -m scripts.export_powerbi` runs, click **Refresh** in Power BI Desktop to pull the newest readings.

---

## 5. Portfolio Demo Script (5-Minute Walkthrough)

1. **Show `data/cities.csv`**: Explain configurable multi-region monitoring across 11 cities.
2. **Run `python -m scripts.ingest` twice**: Show live API ingestion on Run 1 vs. `0` duplicate inserts on Run 2.
3. **Inspect `db/weather.db` & `docs/ingest_log.txt`**: Highlight UTC timestamps, foreign keys, and fault-tolerant logging.
4. **Run `python -m scripts.alert_engine`**: Show active real-world alerts (e.g., Beijing PM2.5 Critical, Delhi/Mumbai/Lahore Unhealthy AQI) and deduplication on re-run.
5. **Run `pytest -v`**: Demonstrate 19 passing unit + integration tests.
6. **Walk through `reports/dax_measures.dax` & `reports/dashboard_design.md`**: Explain the star schema, US vs. EU AQI distinction, and 5-page enterprise dashboard design.
