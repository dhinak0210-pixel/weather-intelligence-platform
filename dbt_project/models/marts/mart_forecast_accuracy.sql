SELECT
    city_id,
    city,
    country,
    COUNT(*) AS total_forecast_rows,
    COUNT(actual_temperature_c) AS matched_actual_hours,
    ROUND(AVG(abs_temperature_error_c)::numeric, 3) AS temp_mae_c,
    ROUND(SQRT(AVG(POWER(temperature_error_c, 2)))::numeric, 3) AS temp_rmse_c,
    ROUND(AVG(temperature_error_c)::numeric, 3) AS temp_bias_c,
    ROUND(AVG(abs_rain_error_mm)::numeric, 3) AS rain_mae_mm
FROM {{ ref('int_forecast_matched_actuals') }}
GROUP BY city_id, city, country
ORDER BY temp_mae_c DESC NULLS LAST
