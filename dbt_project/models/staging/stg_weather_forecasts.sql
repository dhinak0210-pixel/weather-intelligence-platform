SELECT
    forecast_id,
    city_id,
    date_key,
    time_key,
    forecast_target_time_utc,
    forecast_generated_at_utc,
    forecast_lead_time_hours,
    temperature_c AS forecast_temperature_c,
    apparent_temperature_c AS forecast_apparent_temperature_c,
    precipitation_mm AS forecast_precipitation_mm,
    rain_mm AS forecast_rain_mm,
    wind_speed_kmh AS forecast_wind_speed_kmh,
    ingested_at_utc
FROM {{ source('warehouse_analytics', 'fact_forecast') }}
WHERE forecast_target_time_utc IS NOT NULL
