# System Architecture, Data Flow & Interview Guide

## 1. High-Level Architecture Diagram

```mermaid
flowchart LR
    CSV["data/cities.csv\n(11 Verified Cities)"] --> INGEST["scripts/ingest.py\nOrchestrator"]
    OMW["Open-Meteo Weather API\n/v1/forecast"] --> WAPI["scripts/weather_api.py\nRetry + Validation"]
    OMA["Open-Meteo Air Quality API\n/v1/air-quality"] --> AAPI["scripts/air_quality_api.py\nRetry + Validation"]
    WAPI --> INGEST
    AAPI --> INGEST
    SCHED["scripts/scheduler.py\n15-min Schedule + Lock"] --> INGEST
    INGEST --> RAW["data/raw/*.json\nRaw Snapshots"]
    INGEST --> DB[("db/weather.db\nSQLite Warehouse")]
    DB --> ALERT["scripts/alert_engine.py\nThreshold + Dedup Engine"]
    ALERT --> DB
    DB --> TRANS["scripts/transform.py &\ncalculate_metrics.py"]
    TRANS --> PROC["data/processed/*.csv\nAnalytical Datasets"]
    DB --> EXP["scripts/export_powerbi.py\nStar Schema Exporter"]
    EXP --> PBI["data/processed/powerbi/*.csv\n7 Import-Ready Tables"]
    PBI --> POWERBI["Microsoft Power BI Desktop (Windows)\nPower Query (M) + DAX + 5 Pages"]
```

## 2. Data Flow Pipeline

```mermaid
flowchart TD
    A["1. Load City List (CSV)"] --> B["2. Fetch Current + 48h Past + 48h Forecast (GMT)"]
    B --> C["3. Validate JSON Schema & Normalize UTC Timestamps"]
    C --> D{"4. Split by Observation Time"}
    D -->|"time <= current.time"| E["weather_readings / air_quality_readings\n(INSERT OR IGNORE on city_id + timestamp)"]
    D -->|"time > current.time"| F["forecast\n(UPSERT if newer forecast_generated_at_utc)"]
    E --> G["5. Alert Engine\nEvaluate PM2.5, PM10, US AQI, Rain, Temp"]
    G --> H["Create / Update ACTIVE Alert or Mark RESOLVED"]
    E --> I["6. Transform & Calculate Metrics\n24h Windows (>=18/24h), US vs EU AQI, Forecast Error"]
    F --> I
    H --> J["7. Export Star Schema CSVs -> Power BI"]
    I --> J
```

## 3. SQLite Database ER Schema

```mermaid
erDiagram
    cities ||--o{ weather_readings : has
    cities ||--o{ air_quality_readings : has
    cities ||--o{ forecast : has
    cities ||--o{ alerts : triggers

    cities {
        INTEGER city_id PK
        TEXT city
        TEXT country
        TEXT region
        REAL latitude
        REAL longitude
        TEXT timezone
    }
    weather_readings {
        INTEGER reading_id PK
        INTEGER city_id FK
        TEXT observation_time_utc
        REAL temperature_c
        REAL relative_humidity_pct
        REAL precipitation_mm
        REAL rain_mm
        REAL wind_speed_kmh
        REAL wind_direction_deg
        INTEGER weather_code
        TEXT record_type
    }
    air_quality_readings {
        INTEGER reading_id PK
        INTEGER city_id FK
        TEXT observation_time_utc
        REAL pm2_5
        REAL pm10
        REAL european_aqi
        REAL us_aqi
        REAL nitrogen_dioxide
        REAL ozone
        REAL carbon_monoxide
        TEXT record_type
    }
    forecast {
        INTEGER forecast_id PK
        INTEGER city_id FK
        TEXT forecast_time_utc
        TEXT forecast_generated_at_utc
        REAL temperature_c
        REAL rain_mm
    }
    alerts {
        INTEGER alert_id PK
        INTEGER city_id FK
        TEXT metric
        REAL current_value
        REAL threshold
        TEXT severity
        TEXT timestamp_utc
        TEXT status
    }
```

## 4. Key Engineering Decisions (Explained Simply)

1. **Why SQLite instead of CSV-only storage?**
   CSVs cannot enforce primary keys, foreign keys, or unique constraints. SQLite guarantees at the database level (`UNIQUE(city_id, observation_time_utc)` and partial unique index `WHERE status = 'ACTIVE'`) that running ingestion or alerts repeatedly will never corrupt history with duplicates.
2. **Why normalize everything to UTC (`timezone=GMT`)?**
   Monitoring cities across India (`+05:30`), London (`+00:00`), New York (`-05:00`), and Tokyo (`+09:00`) in local time causes daylight-saving overlaps and broken 24-hour rolling joins. Storing UTC timestamps with `Z` suffix makes SQL joins, 24h windows, and Power BI relationships deterministic.
3. **Why separate `record_type` (`current` vs `hourly_observed`)?**
   Open-Meteo's Weather API emits `current` at 15-minute resolution while `hourly` is 1-hour resolution. Tracking `record_type` preserves real-time 15-minute temperatures for live KPIs while restricting 24h rainfall totals to `hourly_observed` rows so rainfall is never double-counted.
4. **Why separate US AQI from European AQI?**
   US AQI runs from `0–500` (`Good` <= 50, `Moderate` <= 100, `Unhealthy` > 150) whereas European AQI runs on a compressed `0–100+` scale (`Good` <= 20, `Fair` <= 40, `Moderate` <= 60). Applying US labels to European numbers would falsely label polluted European days as "Good".
5. **Why a non-blocking lock in the scheduler?**
   If a network slowdown causes one 15-minute ingestion cycle to take longer than expected, `threading.Lock(blocking=False)` skips the overlapping trigger cleanly instead of causing SQLite write contention or API rate-limit bursts.

---

## 5. MNC Internship Interview Preparation Questions

1. **How did you prevent duplicate records when running ingestion every 15 minutes?**
   - API calls return 48 hours of past hourly data on every request. I enforce `UNIQUE(city_id, observation_time_utc)` in SQLite and use parameterized `INSERT OR IGNORE` statements for observations, plus a conditional `ON CONFLICT DO UPDATE ... WHERE excluded.forecast_generated_at_utc > forecast.forecast_generated_at_utc` for forecasts. Re-running ingestion 3 times inserted 1,738 rows on Run 1 and 0 rows on Runs 2 and 3.
2. **How does your system handle a single city failing during an API call?**
   - Each city is wrapped in a `try/except` block inside `run_ingestion()`. Transient errors (timeouts, HTTP 429/5xx) trigger exponential backoff retries inside `fetch_json_with_retries()`. If a city still fails after retries, the error is logged to `docs/ingest_log.txt`, recorded in `ingestion_runs` with `PARTIAL` status, and the loop continues for the remaining cities.
3. **How do you measure Forecast vs. Actual accuracy if forecasts are for the future?**
   - Every ingestion saves future hours (`forecast_time_utc > current.time`) into the `forecast` table without overwriting past stored forecasts once that hour passes. As time advances and future hours become observed actuals in `weather_readings`, joining on `(city_id, forecast_time_utc = observation_time_utc)` yields true MAE and bias.
4. **How did you prevent duplicate pollution alerts for ongoing conditions?**
   - SQLite enforces a partial unique index `CREATE UNIQUE INDEX idx_alerts_active_unique ON alerts(city_id, metric) WHERE status = 'ACTIVE'`. When a threshold remains breached across runs, `alert_engine.py` updates `current_value`, `severity`, and `timestamp_utc` on the existing `ACTIVE` row; when conditions improve, it transitions the row to `RESOLVED` with `resolved_at_utc`.
5. **How does your Power BI model avoid showing stale snapshots?**
   - DAX measures like `Latest AQI by City` and `Average Temperature` compute `MAX(observation_time_utc)` per city dynamically using `CALCULATE(..., REMOVEFILTERS(date_dimension))`, and `Last Successful Refresh` reads directly from `ingestion_runs`.
6. **Why did you enforce an 18/24-hour completeness threshold for 24h rolling metrics?**
   - Averaging 2 or 3 hours of data and labeling it a "24-hour average" misleads decision-makers. Following a 75% completeness rule (`>= 18` valid hourly readings in 24h), incomplete windows are explicitly flagged (`INCOMPLETE (x/24h)`).
