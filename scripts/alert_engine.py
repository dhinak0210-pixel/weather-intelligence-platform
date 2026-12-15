"""Configurable environmental alert detection, deduplication, and resolution engine."""

from __future__ import annotations

import logging
import os
import sqlite3
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from scripts.common import get_logger, load_config, utc_now_iso
from scripts.database import get_connection


@dataclass(frozen=True)
class AlertThresholds:
    """Configurable threshold tiers for environmental hazard alerts."""

    # PM2.5 (µg/m³)
    pm25_low: float = 25.0
    pm25_moderate: float = 35.5
    pm25_high: float = 55.5
    pm25_critical: float = 150.5

    # PM10 (µg/m³)
    pm10_low: float = 100.0
    pm10_moderate: float = 155.0
    pm10_high: float = 255.0
    pm10_critical: float = 355.0

    # US AQI (0-500)
    us_aqi_moderate: float = 101.0
    us_aqi_high: float = 151.0
    us_aqi_critical: float = 201.0

    # Heavy Rainfall (mm/hour)
    rain_low: float = 2.5
    rain_moderate: float = 7.5
    rain_high: float = 15.0
    rain_critical: float = 35.0

    # Extreme Heat (°C)
    temp_heat_low: float = 35.0
    temp_heat_moderate: float = 38.0
    temp_heat_high: float = 40.0
    temp_heat_critical: float = 45.0

    # Extreme Cold (°C)
    temp_cold_low: float = 5.0
    temp_cold_moderate: float = 2.0
    temp_cold_high: float = 0.0
    temp_cold_critical: float = -10.0

    @classmethod
    def from_env(cls) -> AlertThresholds:
        """Load threshold overrides from environment variables."""
        return cls(
            pm25_low=float(os.getenv("ALERT_PM25_LOW", "25.0")),
            pm25_moderate=float(os.getenv("ALERT_PM25_MODERATE", "35.5")),
            pm25_high=float(os.getenv("ALERT_PM25_HIGH", "55.5")),
            pm25_critical=float(os.getenv("ALERT_PM25_CRITICAL", "150.5")),
            pm10_low=float(os.getenv("ALERT_PM10_LOW", "100.0")),
            pm10_moderate=float(os.getenv("ALERT_PM10_MODERATE", "155.0")),
            pm10_high=float(os.getenv("ALERT_PM10_HIGH", "255.0")),
            pm10_critical=float(os.getenv("ALERT_PM10_CRITICAL", "355.0")),
            us_aqi_moderate=float(os.getenv("ALERT_US_AQI_MODERATE", "101.0")),
            us_aqi_high=float(os.getenv("ALERT_US_AQI_HIGH", "151.0")),
            us_aqi_critical=float(os.getenv("ALERT_US_AQI_CRITICAL", "201.0")),
            rain_low=float(os.getenv("ALERT_RAINFALL_LOW", "2.5")),
            rain_moderate=float(os.getenv("ALERT_RAINFALL_MODERATE", "7.5")),
            rain_high=float(os.getenv("ALERT_RAINFALL_HIGH", "15.0")),
            rain_critical=float(os.getenv("ALERT_RAINFALL_CRITICAL", "35.0")),
            temp_heat_high=float(os.getenv("ALERT_TEMP_HIGH_EXTREME", "40.0")),
            temp_cold_moderate=float(os.getenv("ALERT_TEMP_LOW_EXTREME", "2.0")),
        )


def _evaluate_upper_tiers(
    value: float | None,
    tiers: list[tuple[str, float]],
) -> tuple[str, float] | None:
    """Return highest breached (severity, threshold) for ascending thresholds."""
    if value is None:
        return None
    for severity, threshold in tiers:
        if value >= threshold:
            return severity, threshold
    return None


def _evaluate_lower_tiers(
    value: float | None,
    tiers: list[tuple[str, float]],
) -> tuple[str, float] | None:
    """Return highest breached (severity, threshold) for descending cold thresholds."""
    if value is None:
        return None
    for severity, threshold in tiers:
        if value <= threshold:
            return severity, threshold
    return None


def evaluate_city_conditions(
    latest_weather: dict[str, Any] | None,
    latest_aq: dict[str, Any] | None,
    thresholds: AlertThresholds,
) -> dict[str, tuple[float, float, str, str] | None]:
    """Evaluate all monitored alert metrics for one city.

    Returns mapping: metric -> (current_value, threshold, severity, timestamp_utc) or None if normal.
    """
    evaluations: dict[str, tuple[float, float, str, str] | None] = {
        "HIGH_PM2_5": None,
        "HIGH_PM10": None,
        "UNHEALTHY_US_AQI": None,
        "HEAVY_RAINFALL": None,
        "EXTREME_HEAT": None,
        "EXTREME_COLD": None,
    }

    if latest_aq:
        aq_ts = str(latest_aq["observation_time_utc"])
        pm25 = latest_aq.get("pm2_5")
        breach = _evaluate_upper_tiers(
            pm25,
            [
                ("Critical", thresholds.pm25_critical),
                ("High", thresholds.pm25_high),
                ("Moderate", thresholds.pm25_moderate),
                ("Low", thresholds.pm25_low),
            ],
        )
        if breach:
            evaluations["HIGH_PM2_5"] = (float(pm25), breach[1], breach[0], aq_ts)

        pm10 = latest_aq.get("pm10")
        breach = _evaluate_upper_tiers(
            pm10,
            [
                ("Critical", thresholds.pm10_critical),
                ("High", thresholds.pm10_high),
                ("Moderate", thresholds.pm10_moderate),
                ("Low", thresholds.pm10_low),
            ],
        )
        if breach:
            evaluations["HIGH_PM10"] = (float(pm10), breach[1], breach[0], aq_ts)

        us_aqi = latest_aq.get("us_aqi")
        breach = _evaluate_upper_tiers(
            us_aqi,
            [
                ("Critical", thresholds.us_aqi_critical),
                ("High", thresholds.us_aqi_high),
                ("Moderate", thresholds.us_aqi_moderate),
            ],
        )
        if breach:
            evaluations["UNHEALTHY_US_AQI"] = (float(us_aqi), breach[1], breach[0], aq_ts)

    if latest_weather:
        w_ts = str(latest_weather["observation_time_utc"])
        rain = latest_weather.get("rain_mm")
        breach = _evaluate_upper_tiers(
            rain,
            [
                ("Critical", thresholds.rain_critical),
                ("High", thresholds.rain_high),
                ("Moderate", thresholds.rain_moderate),
                ("Low", thresholds.rain_low),
            ],
        )
        if breach:
            evaluations["HEAVY_RAINFALL"] = (float(rain), breach[1], breach[0], w_ts)

        temp = latest_weather.get("temperature_c")
        heat_breach = _evaluate_upper_tiers(
            temp,
            [
                ("Critical", thresholds.temp_heat_critical),
                ("High", thresholds.temp_heat_high),
                ("Moderate", thresholds.temp_heat_moderate),
                ("Low", thresholds.temp_heat_low),
            ],
        )
        if heat_breach:
            evaluations["EXTREME_HEAT"] = (float(temp), heat_breach[1], heat_breach[0], w_ts)

        cold_breach = _evaluate_lower_tiers(
            temp,
            [
                ("Critical", thresholds.temp_cold_critical),
                ("High", thresholds.temp_cold_high),
                ("Moderate", thresholds.temp_cold_moderate),
                ("Low", thresholds.temp_cold_low),
            ],
        )
        if cold_breach:
            evaluations["EXTREME_COLD"] = (float(temp), cold_breach[1], cold_breach[0], w_ts)

    return evaluations


_LATEST_ROW_QUERIES = {
    "weather_readings": ("SELECT * FROM weather_readings WHERE city_id = ? ORDER BY observation_time_utc DESC LIMIT 1"),
    "air_quality_readings": (
        "SELECT * FROM air_quality_readings WHERE city_id = ? ORDER BY observation_time_utc DESC LIMIT 1"
    ),
}


def _fetch_latest_row(conn: sqlite3.Connection, table: str, city_id: int) -> dict[str, Any] | None:
    """Fetch most recent observation row for a city from weather or air quality table."""
    sql = _LATEST_ROW_QUERIES.get(table)
    if sql is None:
        raise ValueError(f"Unsupported observation table: {table}")
    row = conn.execute(sql, (city_id,)).fetchone()
    return dict(row) if row else None


def evaluate_alerts(
    *,
    db_path: Path | None = None,
    thresholds: AlertThresholds | None = None,
    logger: logging.Logger | None = None,
) -> dict[str, int]:
    """Evaluate latest conditions for all cities and persist deduplicated alerts."""
    cfg = load_config()
    log = logger or get_logger("alert_engine", cfg.log_file_path)
    rules = thresholds or AlertThresholds.from_env()
    stats = {"created": 0, "updated": 0, "resolved": 0, "active_total": 0}

    with get_connection(db_path or cfg.db_path) as conn:
        cities = conn.execute("SELECT city_id, city, country FROM cities ORDER BY city_id").fetchall()

        for city_row in cities:
            cid = int(city_row["city_id"])
            city_name = str(city_row["city"])
            country = str(city_row["country"])

            latest_w = _fetch_latest_row(conn, "weather_readings", cid)
            latest_aq = _fetch_latest_row(conn, "air_quality_readings", cid)
            conditions = evaluate_city_conditions(latest_w, latest_aq, rules)

            existing_active = {
                row["metric"]: dict(row)
                for row in conn.execute(
                    "SELECT * FROM alerts WHERE city_id = ? AND status = 'ACTIVE'",
                    (cid,),
                ).fetchall()
            }

            for metric, breach in conditions.items():
                active = existing_active.get(metric)
                if breach is not None:
                    val, threshold, severity, obs_ts = breach
                    if active is None:
                        conn.execute(
                            """
                            INSERT INTO alerts (
                                city_id, city, country, metric, current_value,
                                threshold, severity, timestamp_utc, status
                            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'ACTIVE')
                            """,
                            (cid, city_name, country, metric, val, threshold, severity, obs_ts),
                        )
                        stats["created"] += 1
                        log.warning(
                            "NEW %s ALERT | %s (%s) | %s=%.2f (threshold=%.2f) at %s",
                            severity.upper(),
                            city_name,
                            country,
                            metric,
                            val,
                            threshold,
                            obs_ts,
                        )
                    else:
                        # Update current reading & severity in place to prevent duplicate ongoing alerts
                        conn.execute(
                            """
                            UPDATE alerts
                            SET current_value = ?, threshold = ?, severity = ?, timestamp_utc = ?
                            WHERE alert_id = ?
                            """,
                            (val, threshold, severity, obs_ts, active["alert_id"]),
                        )
                        stats["updated"] += 1
                elif active is not None:
                    conn.execute(
                        """
                        UPDATE alerts
                        SET status = 'RESOLVED', resolved_at_utc = ?
                        WHERE alert_id = ?
                        """,
                        (utc_now_iso(), active["alert_id"]),
                    )
                    stats["resolved"] += 1
                    log.info("RESOLVED ALERT | %s (%s) | %s", city_name, country, metric)

        stats["active_total"] = int(conn.execute("SELECT COUNT(*) FROM alerts WHERE status = 'ACTIVE'").fetchone()[0])

    log.info(
        "Alert evaluation complete: created=%d, updated=%d, resolved=%d, active_total=%d",
        stats["created"],
        stats["updated"],
        stats["resolved"],
        stats["active_total"],
    )
    return stats


if __name__ == "__main__":
    summary = evaluate_alerts()
    print(f"Alert evaluation summary: {summary}")
