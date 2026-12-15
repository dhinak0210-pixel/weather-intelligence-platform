# Testing, QA & Performance Benchmark Report (V1 + V2)

## 1. Automated Test Execution Summary

- **Test Runner:** `pytest 8.4.2` (Python `3.14.4` on Ubuntu Linux `x86_64`)
- **Pytest Command:** `.venv/bin/pytest -v`
- **Pytest Result:** **30 / 30 tests PASSED (0 failed, 0 skipped)** (covering all 19 V1 tests + 11 V2 Unit, Integration, API Security, Data Quality, and End-to-End tests)
- **dbt Core Tests:** `dbt seed` (`PASS=1`), `dbt source freshness` (`PASS=3`), `dbt run` (`9/9 OK`), `dbt test` (`27/27 PASS`, `0 errors`) via `ghcr.io/dbt-labs/dbt-postgres:1.9.0` against live PostgreSQL 16
- **Linter & Formatter:** `.venv/bin/ruff check` & `ruff format --check` across `ingestion storage warehouse analytics orchestration monitoring api scripts tests` (`All checks passed!`)
- **Static Security Analysis:** `.venv/bin/bandit -r ingestion storage warehouse analytics orchestration monitoring api scripts -ll` → **0 issues identified** across `5,240` lines (`0` skipped `#nosec` lines)
- **Infrastructure Static Validation:** `terraform fmt -check -diff` & `terraform validate` in `infrastructure/terraform/modules` → **Success! The configuration is valid.** (Zero cloud resources applied)

---

## 2. V2 Enterprise Test Matrix

| Suite | File / Test | Scope & Verification | Result |
|---|---|---|---|
| **Unit** | `tests/unit/test_v2_analytics.py::test_aqi_and_wmo_standards` | Distinct US EPA AQI vs. EEA European AQI scales + WMO weather codes | PASSED |
| **Unit** | `tests/unit/test_v2_analytics.py::test_environmental_risk_scoring_explainability` | Composite 0–100 risk normalization, weights, risk bands & explanation string | PASSED |
| **Unit** | `tests/unit/test_v2_analytics.py::test_anomaly_detector_ignores_nulls_and_catches_spikes` | Rolling Z-score / IQR spike detection ignoring `NaN` gaps | PASSED |
| **Unit** | `tests/unit/test_v2_analytics.py::test_forecast_evaluator_matches_exact_timestamps` | Exact `(city_id, target_time_utc)` matching, MAE / RMSE / Bias | PASSED |
| **Unit** | `tests/unit/test_v2_analytics.py::test_pollution_trends_flags_incomplete_windows` | Validates 24h / 7d / 30d window sufficiency and incomplete labeling | PASSED |
| **Integration** | `tests/integration/test_v2_medallion_and_api.py::test_medallion_warehouse_alert_lifecycle_and_fastapi` | Bronze→Silver→Gold→Warehouse→Alert create/escalate/resolve→all 8 FastAPI endpoints (`HTTP 200`) | PASSED |
| **Data Quality** | `tests/data_quality/test_v2_data_quality.py::test_silver_rejects_impossible_physical_values_and_scores_dq` | Dead-letter capture into `rejected_records.parquet` + 5-dimension DQ scoring | PASSED |
| **End-to-End** | `tests/end_to_end/test_v2_e2e_pipeline.py::test_end_to_end_pipeline_and_bronze_recovery` | Full synthetic E2E pipeline execution, CSV exports, and idempotent Bronze replay recovery | PASSED |

---

## 3. V1 Legacy Regression Matrix (19 Tests Preserved)

| Test File | Tests | Scope | Result |
|---|---|---|---|
| `tests/test_weather_api.py` | 5 | Split observed/forecast, timeout retry, malformed rejection, UTC normalization, live GET | 5/5 PASSED |
| `tests/test_air_quality_api.py` | 4 | Future hour exclusion, API error JSON detection, HTTP 503 retry, live GET | 4/4 PASSED |
| `tests/test_database.py` | 4 | Schema/indexes, weather/AQ duplicate prevention, forecast upsert, FK & alert uniqueness | 4/4 PASSED |
| `tests/test_ingestion.py` | 3 | 3x idempotent ingestion runs, partial city failure resilience, non-overlapping scheduler | 3/3 PASSED |
| `tests/test_metrics.py` | 3 | US vs. EEA AQI categories, EPA sub-index, 18/24h completeness & rainfall non-double-counting | 3/3 PASSED |

---

## 4. Measured Local Benchmark (Live PostgreSQL 16 on Port 5433)

**Environment:** Ubuntu Linux `x86_64`, 12 cores, 12 GiB RAM, Python `3.14.4`, `postgres:16-alpine` (`mem_limit: 384m`).

| Stage / Operation | Measured Performance | Observed Output / Notes |
|---|---|---|
| Full End-to-End 12-City Pipeline (`orchestration.pipeline`) | **11.257s** | API extraction (`8.88s`, avg `285.3 ms`/request), DQ score `100.0%`, `17` active alerts updated (0 duplicates), `17` Power BI CSVs |
| Pure Gold → PostgreSQL Reload (`load_gold_to_warehouse`) | **1.614s** | Chunked (`500` rows/batch) `ON CONFLICT` upserts (`dim_city=12`, `fact_forecast=816` upserted, existing facts skipped idempotently) |
| FastAPI `/health` | **84.5 ms** (`HTTP 200`) | Verified live Postgres query + active alert count |
| FastAPI `/api/v1/cities` | **50.5 ms** (`HTTP 200`) | 12 cities |
| FastAPI `/api/v1/weather?limit=50` | **58.7 ms** (`HTTP 200`) | 50 paginated hourly rows |
| FastAPI `/api/v1/air-quality?limit=50` | **59.1 ms** (`HTTP 200`) | 50 paginated pollutant rows |
| FastAPI `/api/v1/alerts` | **65.9 ms** (`HTTP 200`) | 17 alerts with lifecycle & root cause |
| FastAPI `/api/v1/environmental-risk` | **54.3 ms** (`HTTP 200`) | 12 city composite risk rankings |
| FastAPI `/api/v1/pipeline-status` | **49.1 ms** (`HTTP 200`) | Recent `ops.pipeline_runs` |
| FastAPI `/api/v1/data-quality` | **49.2 ms** (`HTTP 200`) | Recent `ops.data_quality_reports` |

---

## 5. Critical Bugs Discovered & Fixed During V2 QA

1. **PostgreSQL Pooled Connection `search_path` Reset:**
   - *Symptom:* FastAPI queries referencing `pipeline_runs` raised `UndefinedTable` because a DBAPI `connect` listener ran uncommitted `SET search_path`, which SQLAlchemy connection pool resets (`ROLLBACK`) reverted.
   - *Fix:* Replaced listener with libpq startup option `connect_args={"options": "-csearch_path=analytics,ops,public"}` in [`warehouse/warehouse_manager.py`](../warehouse/warehouse_manager.py).
2. **`BIGSERIAL` Primary Key Collision on Warehouse Reload:**
   - *Symptom:* Second full pipeline run failed with `UniqueViolation` on `fact_weather_pkey (weather_id=64)` because Gold Parquet regenerated positional IDs while PostgreSQL `ON CONFLICT` targeted natural keys `(city_id, observation_time_utc)`.
   - *Fix:* Excluded auto-generated PK columns (`weather_id`, `aq_id`, `forecast_id`) during `_upsert_dataframe()` and synchronized PostgreSQL sequences cleanly.
3. **Docker Build Context Bloat:**
   - *Symptom:* Initial `docker build` streamed `453.7 MB` including `.venv/` into Docker daemon.
   - *Fix:* Added `.dockerignore` excluding `.venv/`, `.git/`, raw/local data caches, and build artifacts.
