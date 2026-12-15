# MNC Technical Interview Preparation Guide

**Project:** Enterprise Weather Intelligence & Environmental Risk Analytics Platform (V2)

---

## Part 1: Project Pitch & Behavioral Narratives

### 1.1 Two-Minute Elevator Pitch
> "I built an end-to-end Weather Intelligence and Environmental Risk Analytics Platform that monitors live weather and air quality across 12 global cities—5 in India and 7 internationally—using Open-Meteo's Weather and Air Quality APIs. Rather than stopping at simple scripts, I architected a full Medallion Data Engineering pipeline: raw JSON payloads land immutably in a Bronze layer with request UUIDs and manifests, get cleaned, deduplicated, UTC-normalized, and range-validated into a Silver Parquet layer with explicit rejected-record tracking, and feed a dimensional Gold star schema loaded into PostgreSQL via idempotent `ON CONFLICT` upserts. On top of the warehouse, I added dbt Core models with 27 automated schema and custom integrity tests, an analytics layer covering 0–100 composite environmental risk scoring, rolling trends, Z-score/IQR anomaly detection, and exact-timestamp forecast accuracy evaluation (MAE, RMSE, MAPE, bias). I also built a stateful alert engine that deduplicates and escalates ongoing incidents, a 5-dimension data quality monitor, a paginated FastAPI service, Docker Compose deployment, GitHub Actions CI with Ruff and Bandit, Power BI semantic/DAX/M artifacts, and unapplied Terraform templates for optional AWS deployment."

### 1.2 Five-Minute Technical Walkthrough
1. **Ingestion & Resilience (`ingestion/`):** Explain retry with exponential backoff (`tenacity`-free custom loop over `requests.Session`), explicit timeouts (`15s`), partial-city fault isolation (if 1 of 12 cities fails, the remaining 11 commit cleanly and the run logs `PARTIAL_SUCCESS`), and historical backfills.
2. **Medallion Storage (`storage/`):** Walk through Bronze (`<date>/<source>/<city>_<timestamp>_<uuid>.json` + Parquet manifest), Silver (physical bound validation—e.g. humidity `0..100%`, PM2.5 `>= 0`, rejecting bad rows into `rejected_records.parquet`—while keeping valid extreme weather), and Gold (`dim_city`, `dim_date`, `dim_time`, `dim_pollutant`, `fact_weather`, `fact_air_quality`, `fact_forecast`).
3. **PostgreSQL & dbt (`warehouse/`, `dbt_project/`):** Highlight `BIGSERIAL` surrogate key sequence syncing combined with composite natural keys `(city_id, observation_time_utc)` for idempotency, SQLAlchemy connection pooling (`pool_size=5, pool_pre_ping=True`), and dbt staging → intermediate → marts + freshness checks + 27 dbt tests.
4. **Analytics & Alerting (`analytics/`, `monitoring/`):** Explain why Forecast vs. Actual joins strictly on `(city_id, forecast_target_time_utc == observation_time_utc)` and preserves issue timestamps (`forecast_generated_at_utc`), why 15-minute `current` snapshots are separated from `hourly_observed` rows to avoid double-counting rainfall, and how Postgres partial unique indexes enforce active alert deduplication.
5. **BI, API, DevOps & Quality (`powerbi/`, `api/`, `tests/`):** Describe the 25 DAX measures, regional RLS specs, FastAPI endpoints with Pydantic bounds and SQLite fallback, Ruff/Bandit/Pytest in GitHub Actions, and explicit documentation of Linux vs. Windows Power BI boundaries.

### 1.3 Architecture Walkthrough (End-to-End Lifecycle)
`Open-Meteo REST APIs` → `ingestion.connectors (HTTP + retries + schema checks)` → `Bronze (Immutable JSON + Manifest)` → `Silver (Cleaned Parquet + rejected_records.parquet)` → `Gold (Star Schema Parquet + Aggregates)` → `WarehouseManager (PostgreSQL 16 schemas analytics & ops)` → `dbt Core (Staging → Intermediate → Marts + 27 Tests)` → `Analytics (Risk, Trends, Anomalies, Forecast Error)` + `Alerts & DQ Engine` → `Power BI CSV Datasets / FastAPI v1 Endpoints`.

### 1.4 STAR-Format Experience Story
- **Situation:** During early warehouse reloads against PostgreSQL, a second pipeline run triggered `UniqueViolation` on `fact_weather_pkey` (`weather_id`) and FastAPI queries returned `relation "pipeline_runs" does not exist` under pooled connections.
- **Task:** Make incremental warehouse reloads strictly idempotent across restarts and ensure multi-schema resolution (`analytics`, `ops`, `public`) remained reliable inside SQLAlchemy connection pools without weakening Bandit SQL safety rules.
- **Action:** Removed synthetic positional `weather_id`/`aq_id`/`forecast_id` columns during warehouse upserts so PostgreSQL `BIGSERIAL` sequences generate surrogate keys while conflict resolution triggers on natural composite keys, added pre-insert `setval()` synchronization, and moved schema `search_path` from an uncommitted DBAPI `connect` listener to libpq startup `connect_args={"options": "-csearch_path=analytics,ops,public"}`.
- **Result:** Subsequent live 12-city pipeline runs and warehouse reloads succeeded in `1.61s` with `0` duplicate errors, all 8 FastAPI endpoints returned HTTP `200` in `49–85 ms`, and Bandit passed `3,071` lines with `0` medium/high issues and `0` `#nosec` suppressions.

### 1.5 Verified Resume Bullet Points
- Architected an end-to-end Medallion (Bronze/Silver/Gold) environmental data platform ingesting Open-Meteo weather and air quality feeds across 12 global cities into PostgreSQL 16, processing ~1,900+ hourly/forecast records per run in ~11.3s.
- Built 9 dbt Core staging, intermediate, and mart models with source freshness checks, custom AQI macros, and 27 passing automated data quality and referential integrity tests.
- Engineered explainable composite risk scoring, Z-score/IQR anomaly detection, exact-timestamp forecast error evaluation (MAE/RMSE/Bias), and a deduplicated stateful alert engine backed by partial unique indexes.
- Exposed 8 validated FastAPI REST endpoints (`49–85 ms` latency on PostgreSQL) and automated a 10-stage CI/CD quality gate (Ruff, Pytest — 27 tests, Docker non-root build, Bandit SAST with 0 findings).

---

## Part 2: 55+ Technical Interview Questions & Answers

### Section A: Python & API Engineering (Q1–Q10)

1. **How do you make external API integrations resilient to transient failures?**
   Use explicit request timeouts (`15s`), retry only on transient failures (`Timeout`, `ConnectionError`, HTTP `429`/`502`/`503`/`504`) with exponential backoff, never swallow invalid `{"error": true}` JSON payloads, and isolate failures per city so one city timing out marks a `PARTIAL_SUCCESS` instead of aborting the whole batch.
2. **When would you choose `asyncio`/`httpx` over synchronous `requests` with connection pooling?**
   For 12 cities (~24 HTTP requests taking `~8.9s`), synchronous `requests.Session` with TCP keep-alive is simple, debuggable, and gentle on API rate limits. If scaling to 500+ cities, `asyncio` + `httpx.AsyncClient` with an `asyncio.Semaphore` (concurrency limit + token-bucket rate limiter) avoids overwhelming Open-Meteo while slashing wall-clock latency.
3. **Why separate extraction (`extractors/`) from connectivity (`connectors/`) and validation (`validators/`)?**
   Separation of concerns allows unit-testing schema normalization and coordinate/range validation offline with zero HTTP mocks, and swapping connectors (e.g., adding another weather provider) without rewriting downstream Silver logic.
4. **How do you prevent SQL injection in Python?**
   Always pass bound parameters (`text("SELECT ... WHERE city = :city"), {"city": city}` in SQLAlchemy; `?` tuples in `sqlite3`) and restrict dynamic identifiers (if any) to strict hardcoded allowlists—verified automatically using `bandit` (`B608`).
5. **Why did you move from a DBAPI `connect` event listener to `connect_args` for PostgreSQL `search_path`?**
   Executing `SET search_path` in a psycopg2 DBAPI `connect` callback starts an uncommitted transaction; when SQLAlchemy's connection pool runs `ROLLBACK` on connection checkout/checkin, session-level `SET` changes are reverted. Passing `connect_args={"options": "-csearch_path=analytics,ops,public"}` sets it at protocol startup permanently for that backend session.
6. **How do you handle missing values (`NaN` / `None`) safely across Pandas, Parquet, PostgreSQL, and JSON?**
   Convert `pd.isna(v)` explicitly to Python `None` before SQL binding or Pydantic serialization, because IEEE `float('nan')` violates JSON RFC 8259 and converts poorly in SQL drivers.
7. **Why exclude `15-minute current` snapshots when aggregating 24-hour rainfall?**
   Open-Meteo returns both `current` (15-min interval) and `hourly` arrays. Summing `rain_mm` across mixed `record_type` values double-counts precipitation; downstream SQL, Python metrics, and DAX explicitly filter `record_type = 'hourly_observed'` (or `'observed'`).
8. **How do you make a Python scheduler safe against overlapping runs?**
   Guard job execution with a non-blocking `threading.Lock().acquire(blocking=False)` (or distributed lock/flock in multi-host setups) so if an ingestion cycle runs longer than 15 minutes due to network retries, the next trigger skips cleanly and logs a warning instead of racing on files and DB rows.
9. **What is the role of Pydantic in your FastAPI layer?**
   FastAPI uses Pydantic models (`Responses` schemas) and `Query(...)` bounds (`limit` `1..500`, `offset >= 0`, regex-constrained `status`) for automatic input validation, structured error `422` responses, OpenAPI docs, and consistent JSON serialization.
10. **How do you keep logging secure and structured?**
    Centralize logger configuration (`monitoring/logging_config.py`), attach `run_id` correlation context, emit to both stream and rotating/append file, and never log credentials, passwords, or raw connection strings containing passwords.

### Section B: Data Engineering & Medallion Architecture (Q11–Q22)

11. **What is the Medallion Architecture and why did you adopt it?**
    It structures pipelines into Bronze (immutable raw source payloads), Silver (cleaned, standardized, typed, deduplicated tables with rejected-row capture), and Gold (dimensional star schemas and domain aggregates). Reprocessing bugs in Silver/Gold never requires re-calling upstream APIs because Bronze stays intact.
12. **ETL vs. ELT — where does this platform sit?**
    It uses a hybrid pattern: **EL** into Bronze and PostgreSQL/Parquet, plus **T** inside Python/Silver (for schema validation & physical bounds) and **ELT** inside PostgreSQL using dbt Core (staging → intermediate → Gold marts).
13. **How do you make pipelines idempotent?**
    Every layer handles re-runs without duplicating facts: Silver deduplicates on `(city, country, observation_time_utc)` preferring newest `ingested_at_utc`, Gold uses natural keys + composite uniqueness, and PostgreSQL loads use `INSERT ... ON CONFLICT DO NOTHING / DO UPDATE` over natural composite keys.
14. **Why store Bronze as raw JSON instead of only CSV?**
    Upstream schema drift (new fields, type shifts, API error messages) would break rigid flat tables; immutable raw JSON + request metadata (`request_id`, `status_code`, `ingested_at_utc`) gives full auditability and lossless Bronze replay (`orchestration/recovery.py`).
15. **How do you handle bad/corrupt records without failing an entire batch?**
    Silver validation routes out-of-range or null-key rows (e.g., `humidity > 100%` or `pm2_5 < 0`) to `storage/silver/rejected_records.parquet` (dead-letter pattern) and surfaces counts to the Data Quality reporter while valid records proceed.
16. **How do you distinguish true extreme weather from sensor/API errors?**
    Use conservative physical bounds in Silver (e.g., Earth temperature `-90°C..+60°C`, humidity `0..100%`) rather than aggressively dropping statistical outliers; statistical outliers (Z-score `|z| >= 2.5` or `1.5*IQR`) are preserved in Silver/Gold and surfaced separately in `fact_anomalies`.
17. **What are the 5 dimensions in your Data Quality framework?**
    Completeness (non-null required metrics), Uniqueness (duplicate ratio before dedup), Validity (physical & schema pass rate vs. rejected records), Freshness (hours since latest observation vs. SLA threshold), and Referential Integrity (all fact `city_id` values present in `dim_city`), weighted into `overall_dq_score` (`0–100`).
18. **How do you handle historical backfills safely alongside incremental runs?**
    `ingestion/backfill.py` writes historical windows into Bronze/Silver using the exact observation timestamp `observation_time_utc` from the API rather than ingestion time, and `WarehouseManager` upserts cleanly into the same star schema without overwriting newer observations or generating duplicate alerts.
19. **Why use Apache Parquet for Bronze manifests, Silver, and Gold layers?**
    Parquet is columnar, strongly typed, compressed (~5–10x smaller than CSV/JSON), fast to project specific columns in Pandas/PyArrow, and preserves UTC timestamps cleanly across stages.
20. **How should forecast vs. actual evaluation avoid data leakage or mismatched comparisons?**
    Each forecast row preserves both `forecast_generated_at_utc` (issue time) and `forecast_target_time_utc` (valid time), plus `forecast_lead_time_hours`. Evaluation joins strictly on `(city_id, forecast_target_time_utc == observation_time_utc)` and keeps lead time as an analytical dimension.
21. **Why is missing data NOT treated as an anomaly in `analytics/anomaly_detection/`?**
    Dropping `NaN` values before rolling mean/std and IQR calculations prevents null gaps or zero-imputation artifacts from masquerading as sudden `-100%` spikes.
22. **Why separate US AQI from European AQI calculations?**
    US EPA AQI spans `0–500+` across 6 health categories using 24h pollutant concentration breakpoints, whereas EEA European AQI uses `0–100+` (`Good`, `Fair`, `Moderate`, `Poor`, `Very Poor`, `Extremely Poor`). Applying US thresholds to European AQI severely understates pollution risk.

### Section C: SQL, Data Warehousing & dbt Core (Q23–Q34)

23. **Why model the Gold layer as a Star Schema?**
    Separating descriptive dimensions (`dim_city`, `dim_date`, `dim_time`, `dim_pollutant`) from numeric measurements (`fact_weather`, `fact_air_quality`, `fact_forecast`, `fact_environmental_alerts`, `fact_environmental_risk`) minimizes join depth, avoids redundant string storage, and maps natively to Power BI relationships.
24. **What is the grain of `fact_forecast` vs `fact_weather`?**
    `fact_weather` is `(city_id, observation_time_utc)`; `fact_forecast` is `(city_id, forecast_target_time_utc, forecast_generated_at_utc)` because multiple forecast horizons generated at different issue times target the same future hour.
25. **How did you prevent duplicate active alerts at the database level?**
    A PostgreSQL partial unique index: `CREATE UNIQUE INDEX idx_pg_alerts_active_unique ON analytics.fact_environmental_alerts(city_id, metric) WHERE status IN ('OPEN', 'ACKNOWLEDGED', 'ESCALATED')`. This allows many historical `RESOLVED` rows for `(city_id, metric)` while guaranteeing at most one active alert per city and metric.
26. **When would you apply Slowly Changing Dimensions (SCD Type 1 vs. Type 2)?**
    `dim_city` uses SCD Type 1 upsert on `(city, country)` because coordinates/country codes are corrected in place, whereas tracking historical city boundary changes, station relocations, or changing population tiers would warrant SCD Type 2 (`effective_from`, `effective_to`, `is_current`).
27. **How does `WarehouseManager` avoid surrogate key collisions when reloading Parquet facts into `BIGSERIAL` tables?**
    During `load_gold_to_warehouse()`, `_upsert_dataframe` excludes auto-generated PK columns (`weather_id`, `aq_id`, `forecast_id`), syncs Postgres `setval(pg_get_serial_sequence(...))`, and resolves conflicts strictly on the natural unique keys.
28. **Which window functions are most useful in environmental SQL analytics?**
    `AVG(pm2_5) OVER (PARTITION BY city_id ORDER BY observation_time_utc ROWS BETWEEN 23 PRECEDING AND CURRENT ROW)` for 24h rolling averages, `LAG()` for hour-over-hour spikes, and `DENSE_RANK() OVER (ORDER BY composite_risk_score DESC)` for city risk rankings.
29. **How do dbt staging, intermediate, and mart layers differ?**
    `staging` views standardize types/names directly over raw sources (`stg_weather`, `stg_air_quality`, `stg_forecast`), `intermediate` computes domain joins/aggregations (`int_hourly_environmental_joined`, `int_daily_city_summary`), and `marts` materialize clean analytical tables (`mart_city_latest_snapshot`, `mart_daily_city_metrics`, `mart_forecast_accuracy`, `mart_environmental_risk`).
30. **What kinds of dbt tests did you implement?**
    Built-in generic schema tests (`not_null`, `unique`, `relationships` FK integrity, `accepted_values`), `dbt source freshness` SLAs, and custom singular SQL tests (e.g., validating physical ranges and US AQI category consistency), totaling 27 passing tests.
31. **What indexes did you place on fact tables and why?**
    Composite `(city_id, observation_time_utc DESC)` indexes accelerate latest-reading and rolling-window lookups per city; `date_key` indexes accelerate date-filtered aggregations and Power BI slicer queries.
32. **Why keep SQLite as a fallback alongside PostgreSQL?**
    Using SQLAlchemy + dialect-adapted DDL (`_adapt_sql_for_sqlite`) lets CI runners, offline pytest suites, and lightweight local demos work seamlessly without requiring a running Postgres server while using PostgreSQL `16` as the primary warehouse.
33. **Explain the difference between `ON CONFLICT DO NOTHING` and `ON CONFLICT DO UPDATE`.**
    Immutable observed weather/air-quality facts use `DO NOTHING` when identical `(city_id, observation_time_utc)` arrives (fast no-op deduplication), whereas `dim_city` and `fact_forecast` use `DO UPDATE` so updated metadata or newly matched `actual_temperature_c` / `temperature_error_c` enrich existing forecast snapshots.
34. **How does dbt documentation (`dbt docs generate`) add engineering value?**
    It compiles `manifest.json` and `catalog.json` directly from live PostgreSQL column types and schema tests, rendering an interactive lineage DAG connecting raw sources through staging/intermediate layers to business marts.

### Section D: Power BI, DAX & Analytics (Q35–Q44)

35. **Import vs. DirectQuery — which mode is used here and why?**
    Import mode (from Gold/Power BI CSV datasets) compresses columnar data via VertiPaq for sub-second interactive slicing across all 6 report pages and supports full time-intelligence DAX functions without hammering the transactional API or PostgreSQL warehouse on every click.
36. **Explain Row Context vs. Filter Context in DAX.**
    Row context evaluates expressions row-by-row (inside iterators like `AVERAGEX` or calculated columns). Filter context is the set of active table/slicer filters applied before evaluating a measure. `CALCULATE()` performs context transition (converting row context into an equivalent filter context) and modifies active filters.
37. **Why use single-direction filtering by default in a Star Schema?**
    Single-direction (`1 -> *`) from `dim_city` and `dim_date` down to multiple fact tables avoids ambiguous filter paths and circular dependencies between `fact_weather`, `fact_air_quality`, and `fact_alerts`.
38. **How do you compute "Latest AQI by City" in DAX without relying on row order?**
    Capture `MAX(fact_air_quality[observation_time_utc])` in a `VAR _LatestTs`, then evaluate `CALCULATE(AVERAGE(fact_air_quality[us_aqi]), FILTER(ALL(fact_air_quality[observation_time_utc]), fact_air_quality[observation_time_utc] = _LatestTs))` so KPI cards show the latest actual observation rather than averaging across all history.
39. **How do Field Parameters improve executive UX?**
    Instead of building three duplicate charts for `PM2.5`, `PM10`, and `US AQI`, a Field Parameter slicer lets analysts toggle the active pollutant metric dynamically in a single visual.
40. **How did you design Row-Level Security (RLS) cleanly?**
    Define DAX role filters on `dim_city[region]` (e.g., `India_Analyst`: `[region] = "India"`, `Europe_Analyst`, `NorthAmerica_Analyst`). Because single-direction relationships propagate from `dim_city` to all fact tables, one filter secures every fact table consistently—noting that RLS must be validated in Power BI Desktop/Service on Windows before production sign-off.
41. **Why publish an explicit disclaimer alongside the Composite Environmental Risk Score?**
    Combining normalized US AQI (`0.30`), PM2.5 (`0.25`), PM10 (`0.15`), temperature extremes (`0.15`), and rainfall anomalies (`0.15`) produces a transparent internal prioritization score (`0–100`), which should never be confused with an official medical or government EPA/EEA index.
42. **How do MAE, RMSE, and Forecast Bias complement each other?**
    MAE measures average absolute error magnitude in `°C`, RMSE penalizes large rare misses quadratically, and Bias (`mean(forecast - actual)`) shows systematic warm (`>0`) or cold (`<0`) drift.
43. **Why did a live V1 Power BI Service visual audit catch real issues like `(Blank)` legends and Azure Maps failures?**
    Inspecting rendered reports catches tenant policy blocks (Azure Maps blocked across regions → switch to Filled Map/Bubble Map), unmapped missing `dim_date` keys causing `(Blank)` series, and poor button slicer contrast.
44. **What is the difference between `SUM` and `SUMX` in DAX?**
    `SUM` aggregates a single physical column; `SUMX(Table, Expression)` iterates row-by-row to compute a row expression (e.g., absolute forecast error `ABS(forecast - actual)`) before summing—keeping VertiPaq memory smaller than materializing extra calculated columns.

### Section E: DevOps, CI/CD, Security & AWS Cloud Readiness (Q45–Q55)

45. **How did you optimize your Docker setup for a 12 GiB developer laptop?**
    Used `python:3.12-slim` and `postgres:16-alpine` base images, added `.dockerignore` (excluding `.venv`, raw storage, cache), capped container RAM (`384m` Postgres, `512m` FastAPI), and placed heavy `api`/optional `prometheus`+`grafana` services behind Docker Compose profiles.
46. **Why run Docker containers as non-root `appuser`?**
    If an application dependency vulnerability yields code execution inside the container, running as non-root `appuser` prevents root-level modifications inside the container filesystem and reduces blast radius on host mounts.
47. **What does your 10-stage GitHub Actions pipeline validate on every push/PR?**
    Checkout → Python `3.12` + cached pip install → `ruff check` → `ruff format --check` → unit tests → integration tests → data quality tests (with JUnit XML outputs) → `docker build` → `bandit` SAST scan → test report artifact upload.
48. **Why place PostgreSQL on host port `5433` instead of default `5432`?**
    Port inspection during Milestone 1 revealed an existing `pgvector` container already bound to `127.0.0.1:5432`; mapping Compose Postgres to `5433:5432` avoids port collisions cleanly.
49. **Why keep AWS Terraform unapplied (`terraform apply` not run)?**
    Cloud resources like RDS and NAT gateways incur real hourly costs. Running `terraform fmt` and `terraform validate` statically verifies modular HCL correctness while keeping local Docker + PostgreSQL 100% functional at zero cloud cost.
50. **How does the Terraform module secure RDS and S3 by default?**
    S3 enables versioning, `AES256` encryption, and blocks all 4 public-access settings; RDS sets `publicly_accessible = false`, `storage_encrypted = true`, and delegates master password lifecycle to AWS Secrets Manager (`manage_master_user_password = true`).
51. **In AWS, why pair ECS Fargate + EventBridge instead of running an always-on EC2 instance for a 15-minute batch job?**
    Each pipeline cycle takes ~11 seconds every 15 minutes (~44s/hour). Serverless EventBridge + ECS Fargate billed per second of task execution avoids paying 24/7 for an idle VM.
52. **What IAM principle does the Terraform ECS task role follow?**
    Least privilege: the ECS task role scopes S3 read/write permissions strictly to the data lake bucket ARN and `secretsmanager:GetSecretValue` strictly to the database secret ARN rather than `AdministratorAccess` or `*`.
53. **How do you prevent secrets from leaking in Git or Docker images?**
    Keep `.env` out of Git via `.gitignore`, exclude `.env` in `.dockerignore`, commit only `.env.example` with placeholders, and rely on environment variables / AWS Secrets Manager at runtime.
54. **Why pin base image tags and dependency ranges in CI/Docker?**
    Pinning (`postgres:16-alpine`, `python:3.12-slim`, version-bounded `requirements.txt`) ensures deterministic builds and prevents upstream major releases from silently breaking compatibility.
55. **What is your biggest remaining gap between local dev and production readiness?**
    Adding API gateway TLS + authentication in front of FastAPI, executing the Windows Power BI Desktop build/RLS test on a `.pbix` artifact, and enabling Prometheus `/metrics` scraping from FastAPI if full observability is deployed.
