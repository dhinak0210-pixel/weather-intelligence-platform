SELECT *
FROM {{ ref('stg_cities') }}
WHERE latitude < -90 OR latitude > 90 OR longitude < -180 OR longitude > 180
