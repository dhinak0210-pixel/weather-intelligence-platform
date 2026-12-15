SELECT
    f.forecast_id,
    f.city_id,
    c.city,
    c.country,
    f.date_key,
    f.forecast_target_time_utc,
    f.forecast_generated_at_utc,
    f.forecast_lead_time_hours,
    f.forecast_temperature_c,
    w.temperature_c AS actual_temperature_c,
    (w.temperature_c - f.forecast_temperature_c) AS temperature_error_c,
    ABS(w.temperature_c - f.forecast_temperature_c) AS abs_temperature_error_c,
    f.forecast_rain_mm,
    w.rain_mm AS actual_rain_mm,
    ABS(w.rain_mm - f.forecast_rain_mm) AS abs_rain_error_mm
FROM {{ ref('stg_weather_forecasts') }} f
INNER JOIN {{ ref('stg_cities') }} c
    ON f.city_id = c.city_id
LEFT JOIN {{ ref('stg_weather_observations') }} w
    ON f.city_id = w.city_id
   AND f.forecast_target_time_utc = w.observation_time_utc
