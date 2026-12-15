"""Data transformation and dimensional modeling utilities for analytics & Power BI."""

from __future__ import annotations

import sqlite3
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pandas as pd

from scripts.common import load_config
from scripts.database import get_connection

WMO_WEATHER_LABELS: dict[int, str] = {
    0: "Clear sky",
    1: "Mainly clear",
    2: "Partly cloudy",
    3: "Overcast",
    45: "Fog",
    48: "Depositing rime fog",
    51: "Light drizzle",
    53: "Moderate drizzle",
    55: "Dense drizzle",
    56: "Light freezing drizzle",
    57: "Dense freezing drizzle",
    61: "Slight rain",
    63: "Moderate rain",
    65: "Heavy rain",
    66: "Light freezing rain",
    67: "Heavy freezing rain",
    71: "Slight snow fall",
    73: "Moderate snow fall",
    75: "Heavy snow fall",
    77: "Snow grains",
    80: "Slight rain showers",
    81: "Moderate rain showers",
    82: "Violent rain showers",
    85: "Slight snow showers",
    86: "Heavy snow showers",
    95: "Thunderstorm",
    96: "Thunderstorm with slight hail",
    99: "Thunderstorm with heavy hail",
}


def weather_code_to_label(code: int | None) -> str:
    """Translate WMO weather code into a human-readable weather description."""
    if code is None or pd.isna(code):
        return "Unknown"
    return WMO_WEATHER_LABELS.get(int(code), f"Code {int(code)}")


def build_city_dimension(conn: sqlite3.Connection) -> pd.DataFrame:
    """Extract clean city dimension table from SQLite."""
    df = pd.read_sql_query(
        """
        SELECT city_id, city, country, region, latitude, longitude, timezone, created_at_utc
        FROM cities
        ORDER BY country, city
        """,
        conn,
    )
    return df


def build_date_dimension(conn: sqlite3.Connection) -> pd.DataFrame:
    """Generate a continuous UTC date dimension covering all observed, forecast, and alert dates."""
    bounds = conn.execute(
        """
        SELECT MIN(d) AS min_date, MAX(d) AS max_date
        FROM (
            SELECT substr(observation_time_utc, 1, 10) AS d FROM weather_readings
            UNION ALL
            SELECT substr(observation_time_utc, 1, 10) AS d FROM air_quality_readings
            UNION ALL
            SELECT substr(forecast_time_utc, 1, 10) AS d FROM forecast
            UNION ALL
            SELECT substr(timestamp_utc, 1, 10) AS d FROM alerts
        )
        """
    ).fetchone()

    today = datetime.now(UTC).date()
    if bounds and bounds["min_date"] and bounds["max_date"]:
        start_date = datetime.strptime(bounds["min_date"], "%Y-%m-%d").date()
        end_date = datetime.strptime(bounds["max_date"], "%Y-%m-%d").date()
    else:
        start_date = today - timedelta(days=7)
        end_date = today + timedelta(days=7)

    rows = []
    current = start_date
    while current <= end_date:
        rows.append(
            {
                "date_key": int(current.strftime("%Y%m%d")),
                "date": current.isoformat(),
                "year": current.year,
                "quarter": f"Q{(current.month - 1) // 3 + 1}",
                "quarter_num": (current.month - 1) // 3 + 1,
                "month": current.month,
                "month_name": current.strftime("%B"),
                "month_short": current.strftime("%b"),
                "year_month": current.strftime("%Y-%m"),
                "day": current.day,
                "day_of_week": current.isoweekday(),
                "day_name": current.strftime("%A"),
                "is_weekend": 1 if current.isoweekday() >= 6 else 0,
                "week_of_year": int(current.strftime("%V")),
            }
        )
        current += timedelta(days=1)

    return pd.DataFrame(rows)


def _add_time_columns(df: pd.DataFrame, ts_col: str) -> pd.DataFrame:
    """Add date_key, date_utc, and hour_utc columns derived from a UTC ISO timestamp."""
    if df.empty:
        df["date_key"] = pd.Series(dtype="int64")
        df["date_utc"] = pd.Series(dtype="object")
        df["hour_utc"] = pd.Series(dtype="int64")
        return df

    parsed = pd.to_datetime(df[ts_col], utc=True)
    df["date_utc"] = parsed.dt.strftime("%Y-%m-%d")
    df["date_key"] = parsed.dt.strftime("%Y%m%d").astype(int)
    df["hour_utc"] = parsed.dt.hour
    return df


def load_weather_dataframe(conn: sqlite3.Connection) -> pd.DataFrame:
    """Load weather_readings joined with time dimensions and WMO descriptions."""
    df = pd.read_sql_query(
        """
        SELECT
            reading_id, city_id, city, country, observation_time_utc,
            temperature_c, relative_humidity_pct, precipitation_mm,
            rain_mm, wind_speed_kmh, wind_direction_deg,
            weather_code, record_type, ingested_at_utc
        FROM weather_readings
        ORDER BY city_id, observation_time_utc
        """,
        conn,
    )
    df = _add_time_columns(df, "observation_time_utc")
    df["weather_description"] = df["weather_code"].apply(weather_code_to_label)
    return df


def load_air_quality_dataframe(conn: sqlite3.Connection) -> pd.DataFrame:
    """Load air_quality_readings enriched with US and European AQI categories."""
    from scripts.calculate_metrics import classify_european_aqi, classify_us_aqi

    df = pd.read_sql_query(
        """
        SELECT
            reading_id, city_id, city, country, observation_time_utc,
            pm2_5, pm10, european_aqi, us_aqi,
            nitrogen_dioxide, ozone, carbon_monoxide,
            record_type, ingested_at_utc
        FROM air_quality_readings
        ORDER BY city_id, observation_time_utc
        """,
        conn,
    )
    df = _add_time_columns(df, "observation_time_utc")
    df["us_aqi_category"] = df["us_aqi"].apply(classify_us_aqi)
    df["european_aqi_category"] = df["european_aqi"].apply(classify_european_aqi)
    return df


def load_forecast_dataframe(conn: sqlite3.Connection) -> pd.DataFrame:
    """Load forecast rows enriched with date keys and actual temperature when available."""
    df = pd.read_sql_query(
        """
        SELECT
            f.forecast_id, f.city_id, f.city, f.country,
            f.forecast_time_utc, f.forecast_generated_at_utc,
            f.temperature_c AS forecast_temperature_c,
            f.relative_humidity_pct AS forecast_humidity_pct,
            f.precipitation_mm AS forecast_precipitation_mm,
            f.rain_mm AS forecast_rain_mm,
            f.wind_speed_kmh AS forecast_wind_speed_kmh,
            f.wind_direction_deg AS forecast_wind_direction_deg,
            f.weather_code AS forecast_weather_code,
            w.temperature_c AS actual_temperature_c,
            (w.temperature_c - f.temperature_c) AS temperature_error_c,
            ABS(w.temperature_c - f.temperature_c) AS abs_temperature_error_c,
            f.ingested_at_utc
        FROM forecast f
        LEFT JOIN weather_readings w
            ON f.city_id = w.city_id
           AND f.forecast_time_utc = w.observation_time_utc
        ORDER BY f.city_id, f.forecast_time_utc
        """,
        conn,
    )
    df = _add_time_columns(df, "forecast_time_utc")
    return df


def save_processed_dimensions(db_path: Path | None = None) -> dict[str, Path]:
    """Generate and save city_dimension and date_dimension CSVs in data/processed/."""
    cfg = load_config()
    out_dir = cfg.powerbi_export_dir.parent
    out_dir.mkdir(parents=True, exist_ok=True)
    with get_connection(db_path or cfg.db_path) as conn:
        city_dim = build_city_dimension(conn)
        date_dim = build_date_dimension(conn)
        city_path = out_dir / "city_dimension.csv"
        date_path = out_dir / "date_dimension.csv"
        city_dim.to_csv(city_path, index=False)
        date_dim.to_csv(date_path, index=False)
    return {"city_dimension": city_path, "date_dimension": date_path}


if __name__ == "__main__":
    paths = save_processed_dimensions()
    print({k: str(v) for k, v in paths.items()})
