# Operations Runbook

This runbook documents standard operating procedures for running, monitoring, and recovering the Weather Intelligence & Environmental Risk Analytics Platform.

---

## 1. Daily Operating Commands

### Start Local Analytical Warehouse (PostgreSQL)
```bash
docker compose up -d postgres
docker ps --filter "name=weather_platform_postgres"
```
PostgreSQL listens on host port `5433` (`DATABASE_URL="postgresql+psycopg2://weather_app:weather_dev_pass@localhost:5433/weather_intelligence"`).

### Run Single End-to-End Pipeline Execution
Executes Ingestion (Bronze) → Validation & Normalization (Silver) → Star Schema & Aggregates (Gold) → PostgreSQL Load → Analytics (Risk, Trends, Anomalies, Forecast Accuracy) → Alert Engine → DQ Reporting → Power BI CSV Export:
```bash
DATABASE_URL="postgresql+psycopg2://weather_app:weather_dev_pass@localhost:5433/weather_intelligence" \
  .venv/bin/python -m orchestration.pipeline
```

### Run Non-Overlapping 15-Minute Scheduler
Guarded by a process-wide `threading.Lock()` (`trigger_locked_cycle`) so slow network calls never spawn overlapping runs:
```bash
DATABASE_URL="postgresql+psycopg2://weather_app:weather_dev_pass@localhost:5433/weather_intelligence" \
  .venv/bin/python -m orchestration.scheduler --interval-minutes 15
```

### Check Platform Health & Logs
- API health endpoint: `GET http://localhost:8000/health`
- Latest cached pipeline health JSON: `storage/gold/latest_pipeline_health.json`
- Latest intelligence summary: `storage/gold/environmental_insights.json`
- Structured logs: `logs/platform.log` (JSON/structured pipe-delimited format with `run_id`)

---

## 2. Failure Scenarios & Recovery Procedures

### Scenario A: Partial City API Failure
- **Symptom:** One city times out or returns HTTP `5xx`; `ops.pipeline_runs.failed_cities > 0`, `status = PARTIAL_SUCCESS`.
- **Automatic Mitigation:** Remaining cities still complete and commit cleanly; failed request is logged.
- **Manual Retry for Failed Cities Only:**
  ```python
  from orchestration.recovery import retry_specific_cities

  retry_specific_cities(["Mumbai", "Lahore"])
  ```

### Scenario B: PostgreSQL Temporarily Unavailable
- **Symptom:** `WarehouseManager.health_check()` returns `False`.
- **Automatic Fallback:** `orchestration.pipeline` and `api.routes.environmental` fail over transparently to SQLite (`db/weather_v2_fallback.db`).
- **Restore Primary Sync After Postgres Recovery:**
  ```bash
  DATABASE_URL="postgresql+psycopg2://weather_app:weather_dev_pass@localhost:5433/weather_intelligence" \
    .venv/bin/python -c "from orchestration.recovery import replay_bronze_to_warehouse; print(replay_bronze_to_warehouse())"
  ```

### Scenario C: Corrupt Silver/Gold Layer or Backfill Needed
1. Because Bronze payloads (`storage/bronze/<YYYY-MM-DD>/<source>/*.json`) are immutable, replay them safely without hitting external APIs:
   ```python
   from orchestration.recovery import replay_bronze_to_warehouse

   replay_bronze_to_warehouse()
   ```
2. For historical multi-day archive backfills from Open-Meteo Archive / Air Quality APIs, use [`ingestion/backfill.py`](../ingestion/backfill.py).

### Scenario D: Alert Noise / Lifecycle Triage
- Alerts deduplicate automatically via `(city_id, metric)` active uniqueness (`OPEN`, `ACKNOWLEDGED`, `ESCALATED`).
- High persistent breaches escalate automatically; cleared breaches transition to `RESOLVED` and log a transition row in `analytics.fact_alert_history`.
