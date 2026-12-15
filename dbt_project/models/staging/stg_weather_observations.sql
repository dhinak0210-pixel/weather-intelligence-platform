SELECT
    weather_id,
    city_id,
    date_key,
    time_key,
    observation_time_utc,
    temperature_c,
    apparent_temperature_c,
    relative_humidity_pct,
    precipitation_mm,
    rain_mm,
    wind_speed_kmh,
    wind_direction_deg,
    weather_code,
    weather_condition,
    record_type,
    ingested_at_utc
FROM {{ source('warehouse_analytics', 'fact_weather') }}
WHERE observation_time_utc IS NOT NULL
