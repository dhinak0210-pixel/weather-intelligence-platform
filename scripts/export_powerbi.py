"""Export star-schema Power BI CSV datasets and validate SQL-to-DAX parity."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

import pandas as pd

from scripts.common import get_logger, load_config
from scripts.database import get_connection
from scripts.transform import (
    build_city_dimension,
    build_date_dimension,
    load_air_quality_dataframe,
    load_forecast_dataframe,
    load_weather_dataframe,
)


def export_all_powerbi_tables(
    *,
    db_path: Path | None = None,
    export_dir: Path | None = None,
    logger: logging.Logger | None = None,
) -> dict[str, Path]:
    """Export all star-schema dimension and fact CSVs into data/processed/powerbi/."""
    cfg = load_config()
    target_db = db_path or cfg.db_path
    out_dir = export_dir or cfg.powerbi_export_dir
    log = logger or get_logger("export_powerbi", cfg.log_file_path)

    out_dir.mkdir(parents=True, exist_ok=True)

    with get_connection(target_db) as conn:
        cities_df = build_city_dimension(conn)
        date_df = build_date_dimension(conn)
        weather_df = load_weather_dataframe(conn)
        aq_df = load_air_quality_dataframe(conn)
        forecast_df = load_forecast_dataframe(conn)

        alerts_df = pd.read_sql_query(
            """
            SELECT
                alert_id, city_id, city, country, metric,
                current_value, threshold, severity, timestamp_utc,
                status, resolved_at_utc
            FROM alerts
            ORDER BY timestamp_utc DESC, alert_id DESC
            """,
            conn,
        )
        if not alerts_df.empty:
            parsed_alert_ts = pd.to_datetime(alerts_df["timestamp_utc"], utc=True)
            alerts_df["date_key"] = parsed_alert_ts.dt.strftime("%Y%m%d").astype(int)
            alerts_df["date_utc"] = parsed_alert_ts.dt.strftime("%Y-%m-%d")
        else:
            alerts_df["date_key"] = pd.Series(dtype="int64")
            alerts_df["date_utc"] = pd.Series(dtype="object")

        runs_df = pd.read_sql_query(
            """
            SELECT
                run_id, start_time_utc, end_time_utc,
                successful_cities, failed_cities, rows_inserted,
                status, notes
            FROM ingestion_runs
            ORDER BY run_id DESC
            """,
            conn,
        )

    outputs: dict[str, tuple[pd.DataFrame, str]] = {
        "cities": (cities_df, "cities.csv"),
        "date_dimension": (date_df, "date_dimension.csv"),
        "weather_readings": (weather_df, "weather_readings.csv"),
        "air_quality_readings": (aq_df, "air_quality_readings.csv"),
        "forecast": (forecast_df, "forecast.csv"),
        "alerts": (alerts_df, "alerts.csv"),
        "ingestion_runs": (runs_df, "ingestion_runs.csv"),
    }

    written: dict[str, Path] = {}
    for key, (df, filename) in outputs.items():
        path = out_dir / filename
        df.to_csv(path, index=False)
        written[key] = path
        log.info("Exported %s (%d rows) -> %s", filename, len(df), path)

    return written


def validate_sql_baseline_metrics(db_path: Path | None = None) -> dict[str, Any]:
    """Compute SQL reference values corresponding to the 14 Power BI DAX measures."""
    cfg = load_config()
    with get_connection(db_path or cfg.db_path) as conn:
        total_cities = int(conn.execute("SELECT COUNT(*) FROM cities").fetchone()[0])
        active_alerts = int(conn.execute("SELECT COUNT(*) FROM alerts WHERE status = 'ACTIVE'").fetchone()[0])
        last_refresh = conn.execute(
            """
            SELECT MAX(end_time_utc)
            FROM ingestion_runs
            WHERE status IN ('SUCCESS', 'PARTIAL')
            """
        ).fetchone()[0]

        latest_aqi_rows = conn.execute(
            """
            SELECT a.city, a.country, a.us_aqi, a.pm2_5, a.observation_time_utc
            FROM air_quality_readings a
            INNER JOIN (
                SELECT city_id, MAX(observation_time_utc) AS max_ts
                FROM air_quality_readings
                GROUP BY city_id
            ) latest
                ON a.city_id = latest.city_id
               AND a.observation_time_utc = latest.max_ts
            ORDER BY a.us_aqi DESC, a.city ASC
            """
        ).fetchall()

        worst_aqi_city = latest_aqi_rows[0]["city"] if latest_aqi_rows else None
        highest_pm25_rows = sorted(
            latest_aqi_rows,
            key=lambda r: r["pm2_5"] if r["pm2_5"] is not None else -1.0,
            reverse=True,
        )
        highest_pm25_city = highest_pm25_rows[0]["city"] if highest_pm25_rows else None

        avg_temp = conn.execute(
            """
            SELECT ROUND(AVG(w.temperature_c), 2)
            FROM weather_readings w
            INNER JOIN (
                SELECT city_id, MAX(observation_time_utc) AS max_ts
                FROM weather_readings
                GROUP BY city_id
            ) latest
                ON w.city_id = latest.city_id
               AND w.observation_time_utc = latest.max_ts
            """
        ).fetchone()[0]

        avg_pm25_24h = conn.execute(
            """
            SELECT ROUND(AVG(a.pm2_5), 2)
            FROM air_quality_readings a
            INNER JOIN (
                SELECT city_id, MAX(observation_time_utc) AS max_ts
                FROM air_quality_readings
                GROUP BY city_id
            ) latest
                ON a.city_id = latest.city_id
            WHERE a.observation_time_utc >= datetime(latest.max_ts, '-23 hours')
              AND a.observation_time_utc <= latest.max_ts
            """
        ).fetchone()[0]

        avg_pm10_24h = conn.execute(
            """
            SELECT ROUND(AVG(a.pm10), 2)
            FROM air_quality_readings a
            INNER JOIN (
                SELECT city_id, MAX(observation_time_utc) AS max_ts
                FROM air_quality_readings
                GROUP BY city_id
            ) latest
                ON a.city_id = latest.city_id
            WHERE a.observation_time_utc >= datetime(latest.max_ts, '-23 hours')
              AND a.observation_time_utc <= latest.max_ts
            """
        ).fetchone()[0]

        total_rain_24h = conn.execute(
            """
            SELECT ROUND(SUM(w.rain_mm), 2)
            FROM weather_readings w
            INNER JOIN (
                SELECT city_id, MAX(observation_time_utc) AS max_ts
                FROM weather_readings
                WHERE record_type = 'hourly_observed'
                GROUP BY city_id
            ) latest
                ON w.city_id = latest.city_id
            WHERE w.record_type = 'hourly_observed'
              AND w.observation_time_utc >= datetime(latest.max_ts, '-23 hours')
              AND w.observation_time_utc <= latest.max_ts
            """
        ).fetchone()[0]

    return {
        "total_monitored_cities": total_cities,
        "active_alerts": active_alerts,
        "last_successful_refresh": last_refresh,
        "worst_aqi_city": worst_aqi_city,
        "highest_pm25_city": highest_pm25_city,
        "latest_avg_temperature_c": avg_temp,
        "avg_pm25_24h": avg_pm25_24h,
        "avg_pm10_24h": avg_pm10_24h,
        "total_rainfall_24h_mm": total_rain_24h,
    }


if __name__ == "__main__":
    exported = export_all_powerbi_tables()
    baseline = validate_sql_baseline_metrics()
    print("Exported Power BI CSVs:", {k: str(v) for k, v in exported.items()})
    print("SQL Validation Baseline:", baseline)
