SELECT *
FROM {{ ref('stg_air_quality_observations') }}
WHERE pm2_5 < 0
