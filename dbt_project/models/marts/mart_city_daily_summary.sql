SELECT
    city_id,
    city,
    country,
    region,
    date_key,
    COUNT(CASE WHEN weather_record_type IN ('hourly_observed', 'historical_backfill') THEN 1 END) AS hourly_weather_count,
    ROUND(AVG(CASE WHEN weather_record_type IN ('hourly_observed', 'historical_backfill') THEN temperature_c END)::numeric, 2) AS avg_temperature_c,
    ROUND(MAX(temperature_c)::numeric, 2) AS max_temperature_c,
    ROUND(MIN(temperature_c)::numeric, 2) AS min_temperature_c,
    ROUND(SUM(CASE WHEN weather_record_type IN ('hourly_observed', 'historical_backfill') THEN COALESCE(rain_mm, 0) ELSE 0 END)::numeric, 2) AS daily_rainfall_mm,
    ROUND(AVG(relative_humidity_pct)::numeric, 2) AS avg_humidity_pct,
    ROUND(AVG(wind_speed_kmh)::numeric, 2) AS avg_wind_speed_kmh,
    ROUND(AVG(pm2_5)::numeric, 2) AS avg_pm2_5,
    ROUND(AVG(pm10)::numeric, 2) AS avg_pm10,
    ROUND(MAX(us_aqi)::numeric, 1) AS peak_us_aqi,
    ROUND(AVG(us_aqi)::numeric, 1) AS avg_us_aqi
FROM {{ ref('int_city_hourly_combined') }}
GROUP BY city_id, city, country, region, date_key
