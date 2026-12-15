# Enterprise Weather Intelligence & Environmental Risk Analytics Platform (V2)

An end-to-end environmental Data Engineering, Analytics Engineering, Business Intelligence, DevOps, and Cloud-Ready platform that ingests live weather, air quality, and forecast telemetry across **12 global cities**, processes records through a **Medallion Architecture (Bronze / Silver / Gold)** into **PostgreSQL 16** (with SQLite fallback), transforms models with **dbt Core**, evaluates **Composite Risk, Rolling Trends, Z-Score/IQR Anomalies, Forecast Accuracy, and Stateful Alerts**, serves data via **FastAPI**, and exports an **Enterprise 6-Page Power BI Semantic Model**.

> **Active V2 Production Platform:** `ingestion/`, `storage/`, `warehouse/`, `dbt_project/`, `analytics/`, `monitoring/`, `orchestration/`, `api/`, `powerbi/`, `powerbi_project_v2/`, `infrastructure/`.  
> **Legacy V1 Preserved Reference:** [`scripts/`](scripts/), [`powerbi_project/`](powerbi_project/), and [`data/processed/powerbi/`](data/processed/powerbi/) remain documented as archived V1 artifacts solely to preserve regression tests (`tests/test_*.py`).

---

## 1. Executive Summary

Organizations operating distributed offices, logistics hubs, and field teams need timely, trustworthy environmental intelligence across continents. This platform turns free Open-Meteo REST telemetry into an audited, idempotent data warehouse with **composite 0–100 risk prioritization**, **5-dimension data quality scoring**, **de-duplicated operational alerting**, and **executive-grade Power BI blueprints**.

---

## 2. Business Problem

Public meteorological and air-pollution APIs expose raw arrays across separate endpoints without historical persistence, physical-range auditing, forecast-issue vs. target-time provenance, unified AQI standard separation (US EPA vs. European EEA), or stateful incident lifecycle tracking. Relying directly on raw API JSON causes broken dashboards, double-counted rainfall, false alarms, and zero auditability.

---

## 3. Business Value

- **Single Source of Environmental Truth:** Monitors **12 configurable cities** (India: Coimbatore, Delhi, Chennai, Mumbai, Bengaluru; International: London, New York, Beijing, Tokyo, Dubai, Lahore, Singapore).
- **Lossless Auditability:** Immutable raw JSON Bronze payloads allow full warehouse replay without external API re-fetches.
- **Actionable Risk Prioritization:** Combines normalized AQI, particulate matter, heat/cold extremes, and rainfall anomalies into explainable risk scores and lifecycle alerts (`OPEN` → `ACKNOWLEDGED` → `ESCALATED` → `RESOLVED`).
- **Measured Reliability & Quality:** Every ingestion records a 5-dimension DQ report (`Completeness`, `Uniqueness`, `Validity`, `Freshness`, `Referential Integrity`) and pipeline SLA metrics.

---

## 4. Architecture Diagrams

### 4.1 System Architecture Diagram
```mermaid
flowchart TB
    subgraph Sources["External Free APIs (Open-Meteo)"]
        OMW["Weather API\n/v1/forecast"]
        OMA["Air Quality API\n/v1/air-quality"]
    end

    subgraph Orchestration["Ingestion & Orchestration"]
        CFG["config/cities.csv\n& thresholds.yaml"] --> ING["ingestion/ingestion_manager.py\n(Retries + Backoff + Partial Isolation)"]
        OMW --> ING
        OMA --> ING
        SCH["orchestration/scheduler.py\n(15-min Non-Overlapping Lock)"] --> ING
    end

    subgraph Medallion["Medallion Storage (Parquet + JSON)"]
        BRZ["Bronze Layer\nImmutable Raw JSON + Manifest"]
        SLV["Silver Layer\nUTC Parquet + rejected_records.parquet"]
        GLD["Gold Layer\nStar Schema Dimensions, Facts & Aggregates"]
        ING --> BRZ --> SLV --> GLD
    end

    subgraph Warehouse["PostgreSQL 16 Warehouse + dbt Core"]
        PG[("PostgreSQL (Port 5433)\nschemas: analytics, ops")]
        DBT["dbt_project\nStaging -> Intermediate -> Marts\n+ 27 Automated Tests"]
        GLD --> PG --> DBT
    end

    subgraph Consumers["Analytics, Alerting, API & BI"]
        ANA["analytics/\nRisk, Trends, Anomalies, Forecast Error"]
        ALT["monitoring/\nAlerts Lifecycle + 5D Data Quality"]
        API["FastAPI Service (:8000)\n8 Validated JSON Endpoints"]
        PBI["powerbi/datasets/*.csv\n25 DAX Measures + 6 Pages (Windows Desktop)"]
        PG --> ANA & ALT & API
        GLD --> PBI
    end
```

### 4.2 End-to-End Data Flow Diagram
```mermaid
flowchart LR
    A["API JSON"] --> B["Schema Check & HTTP 5xx/Timeout Retry"]
    B --> C["Bronze: Date/Source JSON + Request UUID"]
    C --> D["Silver: UTC Normalization & Physical Range Bounds"]
    D -->|Valid| E["Deduplicated Parquet Facts"]
    D -->|Invalid| R["Dead-Letter rejected_records.parquet"]
    E --> F["Gold: Dim/Fact Parquet + Forecasts Joined on Exact Target Time"]
    F --> G["PostgreSQL Bulk ON CONFLICT Upsert (500-row chunks)"]
    G --> H["dbt Core Marts + Analytics + Stateful Alerts + Power BI CSVs"]
```

### 4.3 Warehouse ER & Star Schema Diagram
```mermaid
erDiagram
    dim_city ||--o{ fact_weather : "city_id"
    dim_city ||--o{ fact_air_quality : "city_id"
    dim_city ||--o{ fact_forecast : "city_id"
    dim_city ||--o{ fact_environmental_alerts : "city_id"
    dim_city ||--o{ fact_environmental_risk : "city_id"
    dim_date ||--o{ fact_weather : "date_key"
    dim_date ||--o{ fact_air_quality : "date_key"
    dim_date ||--o{ fact_forecast : "date_key"
    dim_time ||--o{ fact_weather : "time_key"
    dim_time ||--o{ fact_air_quality : "time_key"
    fact_environmental_alerts ||--o{ fact_alert_history : "alert_id"
```

### 4.4 CI/CD Pipeline Diagram
```mermaid
flowchart LR
    PUSH["Git Push / PR"] --> CHK["Checkout + Python 3.12"]
    CHK --> RUFF["Ruff Lint & Format Check"]
    RUFF --> UT["Pytest Unit"]
    UT --> IT["Pytest Integration"]
    IT --> DQT["Pytest Data Quality"]
    DQT --> DOC["Docker Build (Non-Root)"]
    DOC --> SEC["Bandit SAST Scan (-ll)"]
    SEC --> ART["Upload JUnit Test Artifacts"]
```

### 4.5 Optional AWS Cloud Deployment Diagram (Terraform — Unapplied)
```mermaid
flowchart LR
    EB["EventBridge\n(15-min Schedule)"] --> ECS["ECS Fargate Task\n(appuser Container)"]
    SM["Secrets Manager\n(DB Credentials)"] --> ECS
    ECS --> S3["S3 Medallion Lake\n(SSE-AES256, Private)"]
    ECS --> RDS["RDS PostgreSQL 16\n(Private, Encrypted)"]
    ECS --> CW["CloudWatch Logs"]
    IAM["Scoped IAM Role"] -.-> ECS
```

---

## 5. Technology Stack

- **Core Python (`3.14.4`, `3.10+` compatible):** `pandas`, `numpy`, `pyarrow`, `requests`, `pyyaml`, `schedule`, `python-dotenv`
- **Analytical Warehouse & Modeling:** `PostgreSQL 16` (`postgres:16-alpine`), `SQLAlchemy`, `psycopg2-binary`, `SQLite` fallback, `dbt Core 1.9` (`dbt-postgres`)
- **Serving & Validation:** `FastAPI`, `Pydantic v2`, `uvicorn`
- **Business Intelligence:** Power BI Desktop (Windows), Power Query (M), DAX, Star Schema + RLS
- **DevOps, Testing & Security:** `Docker`, `Docker Compose`, `GitHub Actions`, `pytest`, `ruff`, `bandit`, `Terraform >= 1.6`

---

## 6. System Requirements

- **OS:** Linux (developed/verified on Ubuntu `x86_64`) or macOS/Windows (WSL2) for backend; **Windows required** for Microsoft Power BI Desktop `.pbix` authoring
- **Resources:** Resource-efficient for an 8–12 GiB laptop (Postgres capped at `384m` RAM, FastAPI capped at `512m` RAM)
- **Tools:** Python 3.10+, Docker + Docker Compose, Git

---

## 7. Installation

```bash
git clone <repository-url>
cd "Live Weather and Air Quality Monitor"
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

---

## 8. Environment Setup

1. Copy `.env.example` to `.env` (`.env` is gitignored and excluded by `.dockerignore`) and set `POSTGRES_PASSWORD` (required by `docker-compose.yml` with no hardcoded fallback) plus optional `API_KEY`:
   ```bash
   cp .env.example .env
   # Edit .env and set strong values for POSTGRES_PASSWORD and API_KEY
   ```
2. Default local PostgreSQL runs on host port **`5433`** (intentionally mapped away from default `5432` to avoid port conflicts):
   ```bash
   export DATABASE_URL="postgresql+psycopg2://weather_app:<your-postgres-password>@localhost:5433/weather_intelligence"
   ```

---

## 9. Data Sources

- **Open-Meteo Weather API:** `https://api.open-meteo.com/v1/forecast` (`temperature_2m`, `apparent_temperature`, `relative_humidity_2m`, `precipitation`, `rain`, `wind_speed_10m`, `wind_direction_10m`, `weather_code`)
- **Open-Meteo Air Quality API:** `https://air-quality-api.open-meteo.com/v1/air-quality` (`pm2_5`, `pm10`, `european_aqi`, `us_aqi`, `nitrogen_dioxide`, `ozone`, `carbon_monoxide`, `sulphur_dioxide`)
- **City Registry:** Configurable in [`config/cities.csv`](config/cities.csv) (12 verified cities).

---

## 10. Medallion Architecture

- **Bronze (`storage/bronze/`):** Immutable JSON payloads organized by `YYYY-MM-DD/<source>/<city>_<timestamp>_<uuid>.json` plus Parquet ingestion manifests.
- **Silver (`storage/silver/`):** UTC-normalized, deduplicated, physical-range-validated Parquet files (`weather_observations.parquet`, `air_quality_observations.parquet`, `weather_forecasts.parquet`), routing invalid rows cleanly to `rejected_records.parquet`.
- **Gold (`storage/gold/`):** Star-schema dimensions (`dim_city`, `dim_date`, `dim_time`, `dim_pollutant`), facts (`fact_weather`, `fact_air_quality`, `fact_forecast`, `environmental_risk_metrics`, `anomalies`), aggregates (`daily_city_metrics`, `monthly_city_metrics`, `pollution_trends`), and Power BI CSV mirrors.

---

## 11. Data Warehouse

PostgreSQL `16` schema defined in [`warehouse/schemas/001_init_schemas.sql`](warehouse/schemas/001_init_schemas.sql):
- `analytics` schema: `dim_city`, `dim_date`, `dim_time`, `dim_pollutant`, `fact_weather`, `fact_air_quality`, `fact_forecast`, `fact_environmental_alerts` (with partial unique active index), `fact_alert_history`, `fact_environmental_risk`, `fact_anomalies`.
- `ops` schema: `pipeline_runs`, `data_quality_reports`.
- **Automatic Fallback:** If PostgreSQL is offline, [`warehouse/warehouse_manager.py`](warehouse/warehouse_manager.py) adapts DDL cleanly to SQLite.

---

## 12. dbt Models

Implemented inside [`dbt_project/`](dbt_project/):
- **Sources & Seeds:** `pollutant_thresholds_seed.csv` + source freshness thresholds across `fact_weather`, `fact_air_quality`, `fact_forecast`.
- **Staging (`stg_*`):** Standardized views over weather, air quality, and forecast tables.
- **Intermediate (`int_*`):** Hourly joined weather/AQ telemetry and daily city summaries.
- **Marts (`mart_*`):** `mart_city_latest_snapshot`, `mart_daily_city_metrics`, `mart_forecast_accuracy`, `mart_environmental_risk`.
- **Verified dbt Results:** `dbt seed` (`PASS=1`), `dbt source freshness` (`PASS=3`), `dbt run` (`9/9 OK`), `dbt test` (`27/27 PASS`, `0` errors), and `dbt docs generate` catalog created.

---

## 13. Analytics Methodology

- **US EPA vs. EEA European AQI Separation:** US EPA AQI (`0–500+`) and European AQI (`0–100+`) are computed and classified independently in [`analytics/metrics/aqi_standards.py`](analytics/metrics/aqi_standards.py).
- **Composite Environmental Risk Score (`0–100`):** Transparent weighted blend (US AQI `0.30`, PM2.5 `0.25`, PM10 `0.15`, temperature extremes `0.15`, rainfall anomaly `0.15`) in [`analytics/risk_scoring/risk_scorer.py`](analytics/risk_scoring/risk_scorer.py), clearly labeled as an internal analytical index and never a medical/government index.
- **Anomaly Detection:** Rolling mean, rolling standard deviation, Z-score, IQR fence, and sudden spike detection ignoring missing `NaN` values ([`analytics/anomaly_detection/detector.py`](analytics/anomaly_detection/detector.py)).
- **Forecast Evaluation:** Joins forecasts strictly on exact `(city_id, forecast_target_time_utc == observation_time_utc)` to compute MAE, RMSE, MAPE, and forecast bias by city and horizon ([`analytics/forecasting/forecast_evaluator.py`](analytics/forecasting/forecast_evaluator.py)).

---

## 14. Live Project Links & Power BI Hosting

- **GitHub Repository:** https://github.com/dhinak0210-pixel/weather-intelligence-platform
- **Power BI V2 Report (6 Pages, Fabric Service):** https://app.powerbi.com/groups/6feeb303-6670-4098-b08d-6948eb5ddb4b/reports/1ed28e59-ca54-4111-a8fb-d0a7215dd687
- **Power BI V1 Report (5 Pages, Fabric Service):** https://app.powerbi.com/groups/6feeb303-6670-4098-b08d-6948eb5ddb4b/reports/7765ad3b-880c-462d-8c2c-5a9a1588b78a
- **Power BI / Fabric Workspace:** https://app.powerbi.com/groups/6feeb303-6670-4098-b08d-6948eb5ddb4b
- **Local FastAPI Swagger UI & Health:** `http://localhost:8000/docs` and `http://localhost:8000/health`
- **Datasets & PBIR Assets:** `14` `v2_*` Delta Lake tables in `weather_air_lakehouse.Lakehouse`, DirectLake semantic model `Weather_Intelligence_V2_Model`, `17` CSV exports in [`powerbi/datasets/`](powerbi/datasets/), [`powerbi/dax/enterprise_measures.dax`](powerbi/dax/enterprise_measures.dax), [`powerbi/power_query/enterprise_queries.m`](powerbi/power_query/enterprise_queries.m), and PBIR project [`powerbi_project_v2/`](powerbi_project_v2/).
- *Platform Disclosure:* Microsoft Power BI Desktop is Windows-only and headless browser screenshots (`az` prerequisite) could not run on Linux; schema validation (`powerbi-report-author validate`: `0` errors), DirectLake framing, and live `executeQueries` DAX checks passed.

---

## 15. Dashboard Visual Architecture (6 Report Pages)

1. **Executive Environmental Overview:** Global map (Bubble Map), composite risk score, highest pollution city, average US/EU AQI, active alerts, temperature/rainfall KPIs, freshness badge.
2. **Air Quality Intelligence:** PM2.5 / PM10 / AQI trends, rankings, anomaly highlights, 24h vs. 7d vs. 30d comparisons.
3. **Weather Intelligence:** Temperature, rainfall (filtering `hourly_observed` to avoid 15-min snapshot double-counting), humidity, wind speed, extreme indicators.
4. **Forecast Performance:** Forecast vs. actual curves, MAE, RMSE, bias, error by horizon & city.
5. **Environmental Risk & Alerts:** Risk ranking, open/escalated/resolved alert distribution, spike detection, city drill-through.
6. **City Intelligence:** Selected city profile, historical pollution/weather/risk/anomaly & active alert drill-through target.

---

## 16. API Documentation

FastAPI service ([`api/main.py`](api/main.py)) exposing 8 validated endpoints (`GET /health`, `/api/v1/cities`, `/api/v1/weather`, `/api/v1/air-quality`, `/api/v1/alerts`, `/api/v1/environmental-risk`, `/api/v1/pipeline-status`, `/api/v1/data-quality`), all verified `HTTP 200` in `49.1–84.5 ms` against live PostgreSQL. Full specification in [`docs/api_documentation.md`](docs/api_documentation.md).

---

## 17. Docker Deployment

```bash
# Start lightweight PostgreSQL 16 warehouse (384m cap)
docker compose up -d postgres

# Run full enterprise pipeline into PostgreSQL (using credentials configured in .env)
set -a && source .env && set +a
.venv/bin/python -m orchestration.pipeline

# Optional: Launch containerized FastAPI + PostgreSQL together
docker compose --profile full up -d --build
```
Local image verified (`docker build -t weather-intelligence-platform:local .` in `15s`, running cleanly as non-root `appuser`). Optional Prometheus/Grafana compose stack is in [`infrastructure/docker/docker-compose.observability.yml`](infrastructure/docker/docker-compose.observability.yml).

---

## 18. CI/CD

11-stage workflow in [`.github/workflows/ci.yml`](.github/workflows/ci.yml) (verified green on GitHub Actions): Checkout → Python 3.12 + runtime/`requirements-dbt.txt` → Ruff check & format check (incl. `scripts/` & `tests/`) → Unit & offline V1 tests → Integration tests → Data Quality & E2E tests → `dbt parse` & `docker compose config -q` → Docker build → Bandit scan across V1 + V2 → JUnit artifact upload.

---

## 19. Monitoring

- **Health & Execution Telemetry:** [`monitoring/health_check.py`](monitoring/health_check.py), [`monitoring/pipeline_metrics.py`](monitoring/pipeline_metrics.py), `ops.pipeline_runs`.
- **Alert Engine:** Deduplicated active alerts, automatic severity escalation, resolution tracking, and transition history in [`monitoring/alerts.py`](monitoring/alerts.py).
- **Operations Runbook:** [`docs/operations_runbook.md`](docs/operations_runbook.md).

---

## 20. Security

- Configurable `X-API-Key` auth (`401`) on `/api/v1/*`, `CORSMiddleware`, per-IP sliding-window rate limiting (`429`), `${POSTGRES_PASSWORD:?}` enforced in `docker-compose.yml`, parameterized SQL everywhere, non-root Docker user, `.gitignore` + `.dockerignore` credential isolation, and verified **0 Bandit SAST findings** across `5,240` lines (`0` `#nosec` bypasses). Details documented in [`docs/security.md`](docs/security.md).

---

## 21. Testing & Measured Benchmarks

- **Pytest:** `30 / 30 PASSED` spanning V2 Unit (7), Integration + FastAPI Security (2), Data Quality (1), E2E + Bronze Recovery (1), and V1 Regression (19).
- **dbt Core:** `dbt seed` (`PASS=1`), `dbt source freshness` (`PASS=3`), `dbt run` (`9/9 OK`), `dbt test` (`27 / 27 PASS`, `0` errors).
- **Ruff & Bandit:** `All checks passed!` across all Python dirs (`scripts/` & `tests/` included), `0` Bandit findings.
- **Forecast Verification:** `48` matched live forecast-actual hours (`MAE = 0.0458°C`, `RMSE = 0.1671°C`, `Bias = -0.0292°C`).
- Full details in [`docs/testing_report.md`](docs/testing_report.md).

---

## 22. Known Limitations

1. **Power BI Desktop `.pbix` & UI RLS Sign-Off:** Power BI Desktop is Windows-only; while `Weather_Intelligence_V2_Model` defines all 4 RLS roles and `Weather Intelligence` is live in Fabric, interactive "View as Role" / "Test as role" verification must be executed in Windows Desktop or Power BI Service UI.
2. **AWS Infrastructure:** Complete Terraform modules (VPC, private subnets, SGs, RDS, S3, ECS, Secrets Manager, EventBridge) passed `terraform fmt` & `terraform validate` statically and remain unapplied to avoid cloud charges.
3. **Production Perimeter TLS:** FastAPI enforces `X-API-Key` when `API_KEY` is set; add HTTPS TLS termination at a reverse proxy / AWS ALB before internet exposure.

---

## 23. Future Roadmap & Additional Documentation

- **Roadmap:** Execute Windows `.pbix` build & RLS validation, add Prometheus `/metrics` endpoint to FastAPI for live Grafana scraping, and optionally enable multi-month seasonal trend archival.
- **Enterprise Docs:** [`docs/enterprise_audit.md`](docs/enterprise_audit.md) | [`docs/interview_preparation.md`](docs/interview_preparation.md) (55+ Q&A) | [`docs/data_dictionary.md`](docs/data_dictionary.md) | [`docs/deployment_guide.md`](docs/deployment_guide.md) | [`infrastructure/deployment/aws_cost_awareness.md`](infrastructure/deployment/aws_cost_awareness.md)
