# Power BI Data Dictionary & Star Schema Specification

## 1. Star Schema Overview

The Power BI semantic model follows a **constellation / multi-fact star schema** with two shared conformed dimensions (`cities` and `date_dimension`) and four fact tables (`weather_readings`, `air_quality_readings`, `forecast`, `alerts`), plus an operational metadata table (`ingestion_runs`).

### Relationships

| From Table (1-Side) | From Column | To Table (Many-Side) | To Column | Cardinality | Cross-Filter | Active |
|---|---|---|---|---|---|---|
| `cities` | `city_id` | `weather_readings` | `city_id` | 1 : * | Single | Yes |
| `cities` | `city_id` | `air_quality_readings` | `city_id` | 1 : * | Single | Yes |
| `cities` | `city_id` | `forecast` | `city_id` | 1 : * | Single | Yes |
| `cities` | `city_id` | `alerts` | `city_id` | 1 : * | Single | Yes |
| `date_dimension` | `date_key` | `weather_readings` | `date_key` | 1 : * | Single | Yes |
| `date_dimension` | `date_key` | `air_quality_readings` | `date_key` | 1 : * | Single | Yes |
| `date_dimension` | `date_key` | `forecast` | `date_key` | 1 : * | Single | Yes |
| `date_dimension` | `date_key` | `alerts` | `date_key` | 1 : * | Single | Yes |

> Mark `date_dimension` as a **Date Table** in Power BI using column `date_dimension[date]`.

---

## 2. Dimension Tables

### `cities` (`data/processed/powerbi/cities.csv`)
| Column | Data Type | Description |
|---|---|---|
| `city_id` | Integer (PK) | Surrogate city identifier |
| `city` | Text | City name (e.g., Coimbatore, London) |
| `country` | Text | Sovereign country name |
| `region` | Text | Geographic region (e.g., South Asia, Europe) |
| `latitude` | Decimal | WGS84 latitude (Data Category: Latitude) |
| `longitude` | Decimal | WGS84 longitude (Data Category: Longitude) |
| `timezone` | Text | Local IANA timezone label |
| `created_at_utc` | DateTimeZone | UTC timestamp when city was registered |

### `date_dimension` (`data/processed/powerbi/date_dimension.csv`)
| Column | Data Type | Description |
|---|---|---|
| `date_key` | Integer (PK) | Integer surrogate key (`YYYYMMDD`) |
| `date` | Date | Calendar date (UTC) |
| `year` | Integer | Four-digit calendar year |
| `quarter` | Text | Quarter label (`Q1`–`Q4`) |
| `quarter_num` | Integer | Quarter number (`1`–`4`) |
| `month` | Integer | Month number (`1`–`12`) |
| `month_name` | Text | Full month name |
| `month_short` | Text | Abbreviated 3-letter month |
| `year_month` | Text | `YYYY-MM` label for trend axes |
| `day` | Integer | Day of month (`1`–`31`) |
| `day_of_week` | Integer | ISO day of week (`1`=Mon .. `7`=Sun) |
| `day_name` | Text | Weekday name |
| `is_weekend` | Integer | `1` for Saturday/Sunday, `0` otherwise |
| `week_of_year` | Integer | ISO week number |

---

## 3. Fact Tables

### `weather_readings` (`data/processed/powerbi/weather_readings.csv`)
| Column | Data Type | Unit / Domain | Description |
|---|---|---|---|
| `reading_id` | Integer (PK) | — | Surrogate observation ID |
| `city_id` | Integer (FK) | — | Links to `cities[city_id]` |
| `observation_time_utc` | DateTimeZone | UTC | Exact API observation timestamp |
| `temperature_c` | Decimal | °C | Air temperature at 2 m |
| `relative_humidity_pct` | Decimal | % | Relative humidity at 2 m |
| `precipitation_mm` | Decimal | mm | Total precipitation |
| `rain_mm` | Decimal | mm | Liquid rainfall |
| `wind_speed_kmh` | Decimal | km/h | Wind speed at 10 m |
| `wind_direction_deg` | Decimal | ° (0–360) | Wind bearing at 10 m |
| `weather_code` | Integer | WMO | WMO weather code |
| `weather_description` | Text | — | Decoded WMO condition label |
| `record_type` | Text | `current` / `hourly_observed` | Distinguishes 15-min live snapshots from hourly totals |
| `date_key` | Integer (FK) | `YYYYMMDD` | Links to `date_dimension[date_key]` |
| `date_utc` | Date | UTC | Date part of `observation_time_utc` |
| `hour_utc` | Integer | 0–23 | Hour of day (UTC) |
| `ingested_at_utc` | DateTimeZone | UTC | Pipeline insertion timestamp |

### `air_quality_readings` (`data/processed/powerbi/air_quality_readings.csv`)
| Column | Data Type | Unit / Domain | Description |
|---|---|---|---|
| `reading_id` | Integer (PK) | — | Surrogate observation ID |
| `city_id` | Integer (FK) | — | Links to `cities[city_id]` |
| `observation_time_utc` | DateTimeZone | UTC | Exact API observation timestamp |
| `pm2_5` | Decimal | µg/m³ | Fine particulate matter (< 2.5 µm) |
| `pm10` | Decimal | µg/m³ | Coarse particulate matter (< 10 µm) |
| `european_aqi` | Decimal | EAQI (0–100+) | European Air Quality Index |
| `us_aqi` | Decimal | US AQI (0–500) | US EPA Air Quality Index |
| `us_aqi_category` | Text | Good..Hazardous | US EPA AQI classification |
| `european_aqi_category` | Text | Good..Extremely Poor | EEA EAQI classification |
| `nitrogen_dioxide` | Decimal | µg/m³ | $\text{NO}_2$ concentration |
| `ozone` | Decimal | µg/m³ | $\text{O}_3$ concentration |
| `carbon_monoxide` | Decimal | µg/m³ | CO concentration |
| `record_type` | Text | `current` / `hourly_observed` | Reading resolution type |
| `date_key` | Integer (FK) | `YYYYMMDD` | Links to `date_dimension[date_key]` |

### `forecast` (`data/processed/powerbi/forecast.csv`)
| Column | Data Type | Unit | Description |
|---|---|---|---|
| `forecast_id` | Integer (PK) | — | Surrogate forecast row ID |
| `city_id` | Integer (FK) | — | Links to `cities[city_id]` |
| `forecast_time_utc` | DateTimeZone | UTC | Target forecast timestamp |
| `forecast_generated_at_utc` | DateTimeZone | UTC | API `current.time` when forecast was captured |
| `forecast_temperature_c` | Decimal | °C | Forecasted 2 m temperature |
| `actual_temperature_c` | Decimal | °C | Matched observed temperature (nullable until time elapses) |
| `temperature_error_c` | Decimal | °C | Signed error (`actual - forecast`) |
| `abs_temperature_error_c` | Decimal | °C | Absolute error (`|actual - forecast|`) |
| `date_key` | Integer (FK) | `YYYYMMDD` | Links to `date_dimension[date_key]` |

### `alerts` (`data/processed/powerbi/alerts.csv`)
| Column | Data Type | Values | Description |
|---|---|---|---|
| `alert_id` | Integer (PK) | — | Unique alert ID |
| `city_id` | Integer (FK) | — | Links to `cities[city_id]` |
| `metric` | Text | `HIGH_PM2_5`, `HIGH_PM10`, `UNHEALTHY_US_AQI`, `HEAVY_RAINFALL`, `EXTREME_HEAT`, `EXTREME_COLD` | Alert rule identifier |
| `current_value` | Decimal | — | Latest observed value triggering the alert |
| `threshold` | Decimal | — | Threshold breached |
| `severity` | Text | `Critical`, `High`, `Moderate`, `Low` | Severity tier |
| `timestamp_utc` | DateTimeZone | UTC | Observation timestamp of latest breach |
| `status` | Text | `ACTIVE` / `RESOLVED` | Alert lifecycle state |
| `resolved_at_utc` | DateTimeZone | UTC | Timestamp when metric returned to normal |
| `date_key` | Integer (FK) | `YYYYMMDD` | Links to `date_dimension[date_key]` |

### `ingestion_runs` (`data/processed/powerbi/ingestion_runs.csv`)
| Column | Data Type | Description |
|---|---|---|
| `run_id` | Integer (PK) | Sequential ingestion run ID |
| `start_time_utc` | DateTimeZone | Job start timestamp |
| `end_time_utc` | DateTimeZone | Job completion timestamp |
| `successful_cities` | Integer | Count of cities ingested cleanly |
| `failed_cities` | Integer | Count of cities with errors |
| `rows_inserted` | Integer | New rows persisted in run |
| `status` | Text | `SUCCESS`, `PARTIAL`, `FAILED` |
