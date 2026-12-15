SELECT
    city_id,
    city,
    country,
    region,
    latitude,
    longitude,
    timezone,
    population_tier
FROM {{ source('warehouse_analytics', 'dim_city') }}
