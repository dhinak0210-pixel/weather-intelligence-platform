-- PostgreSQL Warehouse Schema (Medallion Gold & Operational Telemetry)
CREATE SCHEMA IF NOT EXISTS raw;
CREATE SCHEMA IF NOT EXISTS staging;
CREATE SCHEMA IF NOT EXISTS analytics;
CREATE SCHEMA IF NOT EXISTS ops;

CREATE TABLE IF NOT EXISTS analytics.dim_city (
    city_id INTEGER PRIMARY KEY,
    city VARCHAR(120) NOT NULL,
    country VARCHAR(120) NOT NULL,
    region VARCHAR(120),
    latitude DOUBLE PRECISION NOT NULL,
    longitude DOUBLE PRECISION NOT NULL,
    timezone VARCHAR(64) NOT NULL,
    population_tier VARCHAR(32) DEFAULT 'metro',
    updated_at_utc TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (city, country)
);

CREATE TABLE IF NOT EXISTS analytics.dim_date (
    date_key INTEGER PRIMARY KEY,
    date DATE NOT NULL UNIQUE,
    year SMALLINT NOT NULL,
    quarter VARCHAR(4) NOT NULL,
    month SMALLINT NOT NULL,
    month_name VARCHAR(20) NOT NULL,
    year_month VARCHAR(7) NOT NULL,
    day SMALLINT NOT NULL,
    day_of_week SMALLINT NOT NULL,
    day_name VARCHAR(16) NOT NULL,
    is_weekend BOOLEAN NOT NULL
);

CREATE TABLE IF NOT EXISTS analytics.dim_time (
    time_key INTEGER PRIMARY KEY,
    hour_utc SMALLINT NOT NULL UNIQUE,
    time_label VARCHAR(8) NOT NULL,
    day_part VARCHAR(16) NOT NULL
);

CREATE TABLE IF NOT EXISTS analytics.dim_pollutant (
    pollutant_code VARCHAR(16) PRIMARY KEY,
    pollutant_name VARCHAR(120) NOT NULL,
    unit VARCHAR(16) NOT NULL,
    who_24h_guideline DOUBLE PRECISION NOT NULL
);

CREATE TABLE IF NOT EXISTS analytics.fact_weather (
    weather_id BIGSERIAL PRIMARY KEY,
    city_id INTEGER NOT NULL REFERENCES analytics.dim_city(city_id),
    date_key INTEGER NOT NULL REFERENCES analytics.dim_date(date_key),
    time_key INTEGER NOT NULL REFERENCES analytics.dim_time(time_key),
    observation_time_utc TIMESTAMPTZ NOT NULL,
    temperature_c DOUBLE PRECISION,
    apparent_temperature_c DOUBLE PRECISION,
    relative_humidity_pct DOUBLE PRECISION,
    precipitation_mm DOUBLE PRECISION,
    rain_mm DOUBLE PRECISION,
    wind_speed_kmh DOUBLE PRECISION,
    wind_direction_deg DOUBLE PRECISION,
    weather_code INTEGER,
    weather_condition VARCHAR(64),
    record_type VARCHAR(32) NOT NULL,
    source_request_id VARCHAR(64),
    ingested_at_utc TIMESTAMPTZ NOT NULL,
    UNIQUE (city_id, observation_time_utc)
);

CREATE INDEX IF NOT EXISTS idx_pg_fact_weather_city_ts
    ON analytics.fact_weather(city_id, observation_time_utc DESC);
CREATE INDEX IF NOT EXISTS idx_pg_fact_weather_date
    ON analytics.fact_weather(date_key);

CREATE TABLE IF NOT EXISTS analytics.fact_air_quality (
    aq_id BIGSERIAL PRIMARY KEY,
    city_id INTEGER NOT NULL REFERENCES analytics.dim_city(city_id),
    date_key INTEGER NOT NULL REFERENCES analytics.dim_date(date_key),
    time_key INTEGER NOT NULL REFERENCES analytics.dim_time(time_key),
    observation_time_utc TIMESTAMPTZ NOT NULL,
    pm2_5 DOUBLE PRECISION,
    pm10 DOUBLE PRECISION,
    european_aqi DOUBLE PRECISION,
    us_aqi DOUBLE PRECISION,
    us_aqi_category VARCHAR(48),
    european_aqi_category VARCHAR(48),
    nitrogen_dioxide DOUBLE PRECISION,
    ozone DOUBLE PRECISION,
    carbon_monoxide DOUBLE PRECISION,
    sulphur_dioxide DOUBLE PRECISION,
    record_type VARCHAR(32) NOT NULL,
    source_request_id VARCHAR(64),
    ingested_at_utc TIMESTAMPTZ NOT NULL,
    UNIQUE (city_id, observation_time_utc)
);

CREATE INDEX IF NOT EXISTS idx_pg_fact_aq_city_ts
    ON analytics.fact_air_quality(city_id, observation_time_utc DESC);
CREATE INDEX IF NOT EXISTS idx_pg_fact_aq_date
    ON analytics.fact_air_quality(date_key);

CREATE TABLE IF NOT EXISTS analytics.fact_forecast (
    forecast_id BIGSERIAL PRIMARY KEY,
    city_id INTEGER NOT NULL REFERENCES analytics.dim_city(city_id),
    date_key INTEGER NOT NULL REFERENCES analytics.dim_date(date_key),
    time_key INTEGER NOT NULL REFERENCES analytics.dim_time(time_key),
    forecast_target_time_utc TIMESTAMPTZ NOT NULL,
    forecast_generated_at_utc TIMESTAMPTZ NOT NULL,
    forecast_lead_time_hours INTEGER NOT NULL,
    temperature_c DOUBLE PRECISION,
    apparent_temperature_c DOUBLE PRECISION,
    relative_humidity_pct DOUBLE PRECISION,
    precipitation_mm DOUBLE PRECISION,
    rain_mm DOUBLE PRECISION,
    wind_speed_kmh DOUBLE PRECISION,
    wind_direction_deg DOUBLE PRECISION,
    weather_code INTEGER,
    actual_temperature_c DOUBLE PRECISION,
    actual_rain_mm DOUBLE PRECISION,
    temperature_error_c DOUBLE PRECISION,
    abs_temperature_error_c DOUBLE PRECISION,
    ingested_at_utc TIMESTAMPTZ NOT NULL,
    UNIQUE (city_id, forecast_target_time_utc, forecast_generated_at_utc)
);

CREATE INDEX IF NOT EXISTS idx_pg_fact_forecast_city_target
    ON analytics.fact_forecast(city_id, forecast_target_time_utc);

CREATE TABLE IF NOT EXISTS analytics.fact_environmental_alerts (
    alert_id BIGSERIAL PRIMARY KEY,
    city_id INTEGER NOT NULL REFERENCES analytics.dim_city(city_id),
    date_key INTEGER NOT NULL REFERENCES analytics.dim_date(date_key),
    metric VARCHAR(64) NOT NULL,
    current_value DOUBLE PRECISION NOT NULL,
    threshold_value DOUBLE PRECISION NOT NULL,
    severity VARCHAR(24) NOT NULL,
    status VARCHAR(24) NOT NULL,
    acknowledged BOOLEAN NOT NULL DEFAULT FALSE,
    acknowledged_by VARCHAR(120),
    root_cause TEXT,
    triggered_at_utc TIMESTAMPTZ NOT NULL,
    last_seen_at_utc TIMESTAMPTZ NOT NULL,
    resolved_at_utc TIMESTAMPTZ
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_pg_alerts_active_unique
    ON analytics.fact_environmental_alerts(city_id, metric)
    WHERE status IN ('OPEN', 'ACKNOWLEDGED', 'ESCALATED');

CREATE TABLE IF NOT EXISTS analytics.fact_alert_history (
    history_id BIGSERIAL PRIMARY KEY,
    alert_id BIGINT NOT NULL REFERENCES analytics.fact_environmental_alerts(alert_id) ON DELETE CASCADE,
    city_id INTEGER NOT NULL,
    metric VARCHAR(64) NOT NULL,
    previous_status VARCHAR(24),
    new_status VARCHAR(24) NOT NULL,
    previous_severity VARCHAR(24),
    new_severity VARCHAR(24) NOT NULL,
    observed_value DOUBLE PRECISION NOT NULL,
    notes TEXT,
    changed_at_utc TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS analytics.fact_environmental_risk (
    risk_id BIGSERIAL PRIMARY KEY,
    city_id INTEGER NOT NULL REFERENCES analytics.dim_city(city_id),
    date_key INTEGER NOT NULL REFERENCES analytics.dim_date(date_key),
    computed_at_utc TIMESTAMPTZ NOT NULL,
    us_aqi_score DOUBLE PRECISION,
    pm25_score DOUBLE PRECISION,
    pm10_score DOUBLE PRECISION,
    temperature_extreme_score DOUBLE PRECISION,
    rainfall_anomaly_score DOUBLE PRECISION,
    composite_risk_score DOUBLE PRECISION NOT NULL,
    risk_band VARCHAR(24) NOT NULL,
    explanation TEXT,
    UNIQUE (city_id, date_key)
);

CREATE TABLE IF NOT EXISTS analytics.fact_anomalies (
    anomaly_id BIGSERIAL PRIMARY KEY,
    city_id INTEGER NOT NULL REFERENCES analytics.dim_city(city_id),
    observation_time_utc TIMESTAMPTZ NOT NULL,
    metric VARCHAR(64) NOT NULL,
    observed_value DOUBLE PRECISION NOT NULL,
    rolling_mean DOUBLE PRECISION,
    rolling_std DOUBLE PRECISION,
    z_score DOUBLE PRECISION,
    iqr_flag BOOLEAN NOT NULL DEFAULT FALSE,
    severity VARCHAR(24) NOT NULL,
    explanation TEXT NOT NULL,
    UNIQUE (city_id, observation_time_utc, metric)
);

CREATE TABLE IF NOT EXISTS ops.pipeline_runs (
    run_id VARCHAR(64) PRIMARY KEY,
    started_at_utc TIMESTAMPTZ NOT NULL,
    completed_at_utc TIMESTAMPTZ,
    duration_seconds DOUBLE PRECISION,
    status VARCHAR(24) NOT NULL,
    successful_cities INTEGER NOT NULL DEFAULT 0,
    failed_cities INTEGER NOT NULL DEFAULT 0,
    records_processed INTEGER NOT NULL DEFAULT 0,
    records_rejected INTEGER NOT NULL DEFAULT 0,
    avg_api_latency_ms DOUBLE PRECISION,
    notes TEXT
);

CREATE TABLE IF NOT EXISTS ops.data_quality_reports (
    dq_id BIGSERIAL PRIMARY KEY,
    run_id VARCHAR(64) NOT NULL,
    checked_at_utc TIMESTAMPTZ NOT NULL,
    completeness_score DOUBLE PRECISION NOT NULL,
    uniqueness_score DOUBLE PRECISION NOT NULL,
    validity_score DOUBLE PRECISION NOT NULL,
    freshness_score DOUBLE PRECISION NOT NULL,
    referential_integrity_score DOUBLE PRECISION NOT NULL,
    overall_dq_score DOUBLE PRECISION NOT NULL,
    expected_records INTEGER NOT NULL,
    received_records INTEGER NOT NULL,
    rejected_records INTEGER NOT NULL,
    duplicate_records INTEGER NOT NULL,
    missing_fields_count INTEGER NOT NULL,
    details_json TEXT
);
