WITH ranked AS (
    SELECT
        a.city_id,
        c.city,
        c.country,
        c.region,
        a.observation_time_utc,
        a.us_aqi,
        a.us_aqi_category_calc AS us_aqi_category,
        a.european_aqi,
        a.european_aqi_category_calc AS european_aqi_category,
        a.pm2_5,
        a.pm10,
        ROW_NUMBER() OVER (PARTITION BY a.city_id ORDER BY a.observation_time_utc DESC) AS rn
    FROM {{ ref('stg_air_quality_observations') }} a
    INNER JOIN {{ ref('stg_cities') }} c
        ON a.city_id = c.city_id
)
SELECT
    city_id,
    city,
    country,
    region,
    observation_time_utc AS latest_observation_utc,
    us_aqi,
    us_aqi_category,
    european_aqi,
    european_aqi_category,
    pm2_5,
    pm10,
    RANK() OVER (ORDER BY us_aqi DESC NULLS LAST) AS us_aqi_rank,
    RANK() OVER (ORDER BY pm2_5 DESC NULLS LAST) AS pm25_rank
FROM ranked
WHERE rn = 1
ORDER BY us_aqi_rank
