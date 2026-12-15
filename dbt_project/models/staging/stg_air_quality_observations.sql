SELECT
    aq_id,
    city_id,
    date_key,
    time_key,
    observation_time_utc,
    pm2_5,
    pm10,
    european_aqi,
    us_aqi,
    {{ classify_us_aqi_sql('us_aqi') }} AS us_aqi_category_calc,
    {{ classify_european_aqi_sql('european_aqi') }} AS european_aqi_category_calc,
    nitrogen_dioxide,
    ozone,
    carbon_monoxide,
    sulphur_dioxide,
    record_type,
    ingested_at_utc
FROM {{ source('warehouse_analytics', 'fact_air_quality') }}
WHERE observation_time_utc IS NOT NULL
