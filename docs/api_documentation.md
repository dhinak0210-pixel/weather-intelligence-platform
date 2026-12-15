# FastAPI Service & Platform Health API Documentation

**Service Version:** `2.0.0`  
**Framework:** FastAPI + Pydantic v2 + SQLAlchemy  
**Source:** [`api/main.py`](../api/main.py), [`api/routes/environmental.py`](../api/routes/environmental.py), [`api/schemas/responses.py`](../api/schemas/responses.py)

---

## 1. Running the API Locally

```bash
# Against Docker PostgreSQL (port 5433)
DATABASE_URL="postgresql+psycopg2://weather_app:weather_dev_pass@localhost:5433/weather_intelligence" \
  .venv/bin/uvicorn api.main:app --host 0.0.0.0 --port 8000

# Interactive OpenAPI docs (once running)
# Swagger UI: http://localhost:8000/docs
# ReDoc:      http://localhost:8000/redoc
```

If PostgreSQL is unreachable, `api.routes.environmental.get_warehouse()` and `/health` automatically fall back to the local SQLite analytical mirror (`cfg.sqlite_fallback_path`). If neither backend is healthy, routes return `HTTP 503 Analytical warehouse unavailable`.

### Security & Perimeter Controls
- **Authentication:** Set `API_KEY` in `.env` to require `X-API-Key: <key>` on all `/api/v1/*` endpoints (returns `401 Unauthorized` when missing or mismatched). `GET /health` remains unauthenticated for container/load-balancer probes.
- **CORS:** Restricted via `CORSMiddleware` to configured origins in `CORS_ORIGINS` (default `http://localhost:8000,http://127.0.0.1:8000`, `GET` only).
- **Rate Limiting:** Sliding 60-second per-IP window (`API_RATE_LIMIT_PER_MINUTE`, default `120`) returning `429 Too Many Requests` (`Retry-After: 60`) when exceeded.

---

## 2. Endpoint Reference

| Method | Path | Description | Query Parameters |
|---|---|---|---|
| `GET` | `/health` | Platform & warehouse health summary, active alert count, latest pipeline run | None |
| `GET` | `/api/v1/cities` | Monitored city catalog from `dim_city` | None |
| `GET` | `/api/v1/weather` | Paginated observed hourly weather telemetry | `city` (`max 80`), `limit` (`1..500`, default `50`), `offset` (`>=0`) |
| `GET` | `/api/v1/air-quality` | Paginated hourly pollutant & AQI observations | `city` (`max 80`), `limit` (`1..500`, default `50`), `offset` (`>=0`) |
| `GET` | `/api/v1/alerts` | Paginated environmental alerts with lifecycle & root cause | `status` (`OPEN \| ACKNOWLEDGED \| ESCALATED \| RESOLVED`), `limit`, `offset` |
| `GET` | `/api/v1/environmental-risk` | Latest explainable 0–100 environmental risk ranking per city | None |
| `GET` | `/api/v1/pipeline-status` | Latest and 20 most recent `pipeline_runs` telemetry records | None |
| `GET` | `/api/v1/data-quality` | Latest and 20 most recent `data_quality_reports` scores | None |

---

## 3. Sample Requests & Response Shapes

### `GET /health`
Returns `HealthResponse`:
```json
{
  "status": "healthy",
  "checked_at_utc": "2026-12-15T13:33:44Z",
  "database_connected": true,
  "database_backend": "postgresql",
  "active_alerts": 17,
  "latest_pipeline_run": {
    "run_id": "b833c8a5-029",
    "status": "SUCCESS",
    "completed_at_utc": "2026-12-15T13:33:44+00:00",
    "duration_seconds": 11.2
  }
}
```

### `GET /api/v1/environmental-risk`
Includes explicit analytical disclaimer in `RiskResponse`:
```json
{
  "disclaimer": "Analytical composite environmental risk index (0-100); not an official medical or government index.",
  "count": 12,
  "items": [
    {
      "city_id": 8,
      "city": "Beijing",
      "country": "China",
      "region": "East Asia",
      "composite_risk_score": 70.17,
      "risk_band": "High",
      "explanation": "..."
    }
  ]
}
```

---

## 4. Verified Live PostgreSQL Benchmark

Measured on 2026-12-15 using `FastAPI TestClient` connected to live PostgreSQL 16 (`localhost:5433`):

| Endpoint | HTTP Status | Observed Latency | Returned Count |
|---|---|---|---|
| `/health` | `200` | `84.5 ms` | N/A |
| `/api/v1/cities` | `200` | `50.5 ms` | `12` |
| `/api/v1/weather?limit=50` | `200` | `58.7 ms` | `50` |
| `/api/v1/air-quality?limit=50` | `200` | `59.1 ms` | `50` |
| `/api/v1/alerts` | `200` | `65.9 ms` | `17` |
| `/api/v1/environmental-risk` | `200` | `54.3 ms` | `12` |
| `/api/v1/pipeline-status` | `200` | `49.1 ms` | Latest + recent |
| `/api/v1/data-quality` | `200` | `49.2 ms` | Latest + recent |
