SELECT
    COALESCE(w.city_id, a.city_id) AS city_id,
    c.city,
    c.country,
    c.region,
    COALESCE(w.date_key, a.date_key) AS date_key,
    COALESCE(w.observation_time_utc, a.observation_time_utc) AS observation_time_utc,
    w.temperature_c,
    w.apparent_temperature_c,
    w.relative_humidity_pct,
    w.rain_mm,
    w.wind_speed_kmh,
    w.weather_condition,
    w.record_type AS weather_record_type,
    a.pm2_5,
    a.pm10,
    a.us_aqi,
    a.european_aqi,
    a.us_aqi_category_calc AS us_aqi_category,
    a.european_aqi_category_calc AS european_aqi_category,
    a.nitrogen_dioxide,
    a.ozone,
    a.carbon_monoxide,
    a.sulphur_dioxide
FROM {{ ref('stg_weather_observations') }} w
FULL OUTER JOIN {{ ref('stg_air_quality_observations') }} a
    ON w.city_id = a.city_id
   AND w.observation_time_utc = a.observation_time_utc
INNER JOIN {{ ref('stg_cities') }} c
    ON COALESCE(w.city_id, a.city_id) = c.city_id
