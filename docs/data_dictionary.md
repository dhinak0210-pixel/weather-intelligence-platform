# Enterprise Data Dictionary

This dictionary covers the PostgreSQL analytical warehouse (`analytics` and `ops` schemas) and corresponding Gold Parquet / Power BI CSV tables defined in [`warehouse/schemas/001_init_schemas.sql`](../warehouse/schemas/001_init_schemas.sql).

---

## 1. Dimension Tables (`analytics` schema)

### `analytics.dim_city`
| Column | Type | Constraints | Description |
|---|---|---|---|
| `city_id` | `INTEGER` | `PRIMARY KEY` | Surrogate city identifier |
| `city` | `VARCHAR(120)` | `NOT NULL`, `UNIQUE(city, country)` | Monitored city name |
| `country` | `VARCHAR(120)` | `NOT NULL`, `UNIQUE(city, country)` | Country name |
| `region` | `VARCHAR(120)` | Nullable | Geographic grouping (e.g., India, East Asia, Europe) |
| `latitude` | `DOUBLE PRECISION` | `NOT NULL` | WGS84 decimal latitude (`-90..90`) |
| `longitude` | `DOUBLE PRECISION` | `NOT NULL` | WGS84 decimal longitude (`-180..180`) |
| `timezone` | `VARCHAR(64)` | `NOT NULL` | IANA timezone identifier |
| `population_tier` | `VARCHAR(32)` | Default `'metro'` | Settlement tier (`megacity`, `metro`) |
| `updated_at_utc` | `TIMESTAMPTZ` | `NOT NULL` | Last metadata upsert timestamp (UTC) |

### `analytics.dim_date`
| Column | Type | Constraints | Description |
|---|---|---|---|
| `date_key` | `INTEGER` | `PRIMARY KEY` | Integer `YYYYMMDD` key |
| `date` | `DATE` | `NOT NULL UNIQUE` | Calendar date |
| `year` | `SMALLINT` | `NOT NULL` | 4-digit year |
| `quarter` | `VARCHAR(4)` | `NOT NULL` | Quarter label (`Q1`–`Q4`) |
| `month` | `SMALLINT` | `NOT NULL` | Month number (`1`–`12`) |
| `month_name` | `VARCHAR(20)` | `NOT NULL` | English month name |
| `year_month` | `VARCHAR(7)` | `NOT NULL` | `YYYY-MM` label |
| `day` | `SMALLINT` | `NOT NULL` | Day of month |
| `day_of_week` | `SMALLINT` | `NOT NULL` | ISO weekday index |
| `day_name` | `VARCHAR(16)` | `NOT NULL` | Weekday name |
| `is_weekend` | `BOOLEAN` | `NOT NULL` | Weekend indicator |

### `analytics.dim_time`
| Column | Type | Constraints | Description |
|---|---|---|---|
| `time_key` | `INTEGER` | `PRIMARY KEY` | Integer `HHMM` key (`0..2300`) |
| `hour_utc` | `SMALLINT` | `NOT NULL UNIQUE` | UTC hour (`0..23`) |
| `time_label` | `VARCHAR(8)` | `NOT NULL` | Formatted `HH:00` label |
| `day_part` | `VARCHAR(16)` | `NOT NULL` | UTC day-part bucket |

### `analytics.dim_pollutant`
| Column | Type | Constraints | Description |
|---|---|---|---|
| `pollutant_code` | `VARCHAR(16)` | `PRIMARY KEY` | Code (`PM2_5`, `PM10`, `NO2`, `O3`, `CO`, `SO2`) |
| `pollutant_name` | `VARCHAR(120)` | `NOT NULL` | Full pollutant name |
| `unit` | `VARCHAR(16)` | `NOT NULL` | Measurement unit (`ug/m3`) |
| `who_24h_guideline` | `DOUBLE PRECISION` | `NOT NULL` | Reference WHO guideline threshold |

---

## 2. Fact Tables (`analytics` schema)

### `analytics.fact_weather`
- **Grain:** One observed hourly weather measurement per `(city_id, observation_time_utc)`.
- **Key Metrics:** `temperature_c`, `apparent_temperature_c`, `relative_humidity_pct`, `precipitation_mm`, `rain_mm`, `wind_speed_kmh`, `wind_direction_deg`, `weather_code`, `weather_condition`, `record_type`, `source_request_id`, `ingested_at_utc`.

### `analytics.fact_air_quality`
- **Grain:** One observed hourly air quality measurement per `(city_id, observation_time_utc)`.
- **Key Metrics:** `pm2_5`, `pm10`, `european_aqi`, `us_aqi`, `us_aqi_category`, `european_aqi_category`, `nitrogen_dioxide`, `ozone`, `carbon_monoxide`, `sulphur_dioxide`, `record_type`, `source_request_id`, `ingested_at_utc`.
- **Standard Separation:** US EPA AQI breakpoints (`0–500+`) and European AQI bands (`0–100+`) are computed and stored in distinct columns so standards are never conflated.

### `analytics.fact_forecast`
- **Grain:** One forecast snapshot per `(city_id, forecast_target_time_utc, forecast_generated_at_utc)`.
- **Key Metrics:** `forecast_lead_time_hours`, `temperature_c`, `apparent_temperature_c`, `relative_humidity_pct`, `precipitation_mm`, `rain_mm`, `wind_speed_kmh`, `wind_direction_deg`, `weather_code`, plus matched verification columns (`actual_temperature_c`, `actual_rain_mm`, `temperature_error_c`, `abs_temperature_error_c`).

### `analytics.fact_environmental_alerts` & `analytics.fact_alert_history`
- **Unique Active Constraint:** Partial unique index `idx_pg_alerts_active_unique` on `(city_id, metric) WHERE status IN ('OPEN', 'ACKNOWLEDGED', 'ESCALATED')` prevents alert flapping.
- **Columns:** `severity` (`Critical`, `High`, `Moderate`, `Low`), `status` (`OPEN`, `ACKNOWLEDGED`, `ESCALATED`, `RESOLVED`), `acknowledged`, `acknowledged_by`, `root_cause`, `triggered_at_utc`, `last_seen_at_utc`, `resolved_at_utc`.
- **`fact_alert_history`:** Records every state/severity transition (`previous_status -> new_status`).

### `analytics.fact_environmental_risk`
- **Grain:** One analytical composite risk evaluation per `(city_id, date_key)`.
- **Sub-Scores (`0..100`):** `us_aqi_score`, `pm25_score`, `pm10_score`, `temperature_extreme_score`, `rainfall_anomaly_score`, weighted into `composite_risk_score` and classified into `risk_band` with `explanation`.
- **Disclaimer:** Composite index is an internal analytical metric, not an official government or medical health index.

### `analytics.fact_anomalies`
- **Grain:** One statistical anomaly event per `(city_id, observation_time_utc, metric)`.
- **Columns:** `observed_value`, `rolling_mean`, `rolling_std`, `z_score`, `iqr_flag`, `severity`, `explanation`.

---

## 3. Operational Tables (`ops` schema)

- `ops.pipeline_runs`: Run telemetry (`run_id`, `started_at_utc`, `completed_at_utc`, `duration_seconds`, `status`, `successful_cities`, `failed_cities`, `records_processed`, `records_rejected`, `avg_api_latency_ms`, `notes`).
- `ops.data_quality_reports`: 5-dimension DQ report per run (`completeness_score`, `uniqueness_score`, `validity_score`, `freshness_score`, `referential_integrity_score`, `overall_dq_score`, `expected_records`, `received_records`, `rejected_records`, `duplicate_records`, `missing_fields_count`, `details_json`).
