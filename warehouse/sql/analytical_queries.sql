-- Reusable PostgreSQL Analytical Queries (Validated against Gold & dbt Marts)

-- 1. Latest City Environmental Snapshot
WITH latest_w AS (
    SELECT DISTINCT ON (city_id)
        city_id, observation_time_utc AS weather_ts, temperature_c, apparent_temperature_c,
        relative_humidity_pct, rain_mm, wind_speed_kmh, weather_condition
    FROM analytics.fact_weather
    ORDER BY city_id, observation_time_utc DESC
),
latest_aq AS (
    SELECT DISTINCT ON (city_id)
        city_id, observation_time_utc AS aq_ts, pm2_5, pm10, us_aqi, european_aqi,
        us_aqi_category, european_aqi_category
    FROM analytics.fact_air_quality
    ORDER BY city_id, observation_time_utc DESC
)
SELECT
    c.city, c.country, c.region,
    lw.weather_ts, lw.temperature_c, lw.apparent_temperature_c, lw.relative_humidity_pct,
    lw.wind_speed_kmh, lw.weather_condition,
    la.aq_ts, la.us_aqi, la.us_aqi_category, la.european_aqi, la.european_aqi_category,
    la.pm2_5, la.pm10
FROM analytics.dim_city c
LEFT JOIN latest_w lw ON c.city_id = lw.city_id
LEFT JOIN latest_aq la ON c.city_id = la.city_id
ORDER BY la.us_aqi DESC NULLS LAST, c.city;

-- 2. Rolling 24-Hour PM2.5 & Rainfall Summary (hourly observations only for rainfall)
SELECT
    c.city,
    COUNT(CASE WHEN fw.record_type IN ('hourly_observed', 'historical_backfill') THEN 1 END) AS hourly_weather_count,
    ROUND(SUM(CASE WHEN fw.record_type IN ('hourly_observed', 'historical_backfill') THEN fw.rain_mm ELSE 0 END)::numeric, 2) AS total_rain_mm,
    ROUND(AVG(fa.pm2_5)::numeric, 2) AS avg_pm25,
    ROUND(AVG(fa.pm10)::numeric, 2) AS avg_pm10
FROM analytics.dim_city c
LEFT JOIN analytics.fact_weather fw
    ON c.city_id = fw.city_id
   AND fw.observation_time_utc >= NOW() - INTERVAL '24 hours'
LEFT JOIN analytics.fact_air_quality fa
    ON c.city_id = fa.city_id
   AND fa.observation_time_utc >= NOW() - INTERVAL '24 hours'
GROUP BY c.city
ORDER BY avg_pm25 DESC NULLS LAST;
