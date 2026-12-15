{% macro classify_us_aqi_sql(column_name) -%}
CASE
    WHEN {{ column_name }} IS NULL OR {{ column_name }} < 0 THEN 'Unknown'
    WHEN {{ column_name }} <= 50 THEN 'Good'
    WHEN {{ column_name }} <= 100 THEN 'Moderate'
    WHEN {{ column_name }} <= 150 THEN 'Unhealthy for Sensitive Groups'
    WHEN {{ column_name }} <= 200 THEN 'Unhealthy'
    WHEN {{ column_name }} <= 300 THEN 'Very Unhealthy'
    ELSE 'Hazardous'
END
{%- endmacro %}

{% macro classify_european_aqi_sql(column_name) -%}
CASE
    WHEN {{ column_name }} IS NULL OR {{ column_name }} < 0 THEN 'Unknown'
    WHEN {{ column_name }} <= 20 THEN 'Good'
    WHEN {{ column_name }} <= 40 THEN 'Fair'
    WHEN {{ column_name }} <= 60 THEN 'Moderate'
    WHEN {{ column_name }} <= 80 THEN 'Poor'
    WHEN {{ column_name }} <= 100 THEN 'Very Poor'
    ELSE 'Extremely Poor'
END
{%- endmacro %}
