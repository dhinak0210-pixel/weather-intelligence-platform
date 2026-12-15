"""SQLite schema management, connection helpers, and parameterized persistence."""

from __future__ import annotations

import csv
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from scripts.common import AppConfig, load_config, utc_now_iso

SCHEMA_SQL = """
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS cities (
    city_id INTEGER PRIMARY KEY AUTOINCREMENT,
    city TEXT NOT NULL,
    country TEXT NOT NULL,
    region TEXT,
    latitude REAL NOT NULL,
    longitude REAL NOT NULL,
    timezone TEXT,
    created_at_utc TEXT NOT NULL,
    UNIQUE(city, country)
);

CREATE TABLE IF NOT EXISTS weather_readings (
    reading_id INTEGER PRIMARY KEY AUTOINCREMENT,
    city_id INTEGER NOT NULL,
    city TEXT NOT NULL,
    country TEXT NOT NULL,
    observation_time_utc TEXT NOT NULL,
    temperature_c REAL,
    relative_humidity_pct REAL,
    precipitation_mm REAL,
    rain_mm REAL,
    wind_speed_kmh REAL,
    wind_direction_deg REAL,
    weather_code INTEGER,
    record_type TEXT NOT NULL CHECK(record_type IN ('current', 'hourly_observed')),
    ingested_at_utc TEXT NOT NULL,
    FOREIGN KEY (city_id) REFERENCES cities(city_id) ON DELETE CASCADE,
    UNIQUE(city_id, observation_time_utc)
);

CREATE INDEX IF NOT EXISTS idx_weather_city_time
    ON weather_readings(city_id, observation_time_utc DESC);
CREATE INDEX IF NOT EXISTS idx_weather_time
    ON weather_readings(observation_time_utc DESC);

CREATE TABLE IF NOT EXISTS air_quality_readings (
    reading_id INTEGER PRIMARY KEY AUTOINCREMENT,
    city_id INTEGER NOT NULL,
    city TEXT NOT NULL,
    country TEXT NOT NULL,
    observation_time_utc TEXT NOT NULL,
    pm2_5 REAL,
    pm10 REAL,
    european_aqi REAL,
    us_aqi REAL,
    nitrogen_dioxide REAL,
    ozone REAL,
    carbon_monoxide REAL,
    record_type TEXT NOT NULL CHECK(record_type IN ('current', 'hourly_observed')),
    ingested_at_utc TEXT NOT NULL,
    FOREIGN KEY (city_id) REFERENCES cities(city_id) ON DELETE CASCADE,
    UNIQUE(city_id, observation_time_utc)
);

CREATE INDEX IF NOT EXISTS idx_aq_city_time
    ON air_quality_readings(city_id, observation_time_utc DESC);
CREATE INDEX IF NOT EXISTS idx_aq_time
    ON air_quality_readings(observation_time_utc DESC);

CREATE TABLE IF NOT EXISTS forecast (
    forecast_id INTEGER PRIMARY KEY AUTOINCREMENT,
    city_id INTEGER NOT NULL,
    city TEXT NOT NULL,
    country TEXT NOT NULL,
    forecast_time_utc TEXT NOT NULL,
    forecast_generated_at_utc TEXT NOT NULL,
    temperature_c REAL,
    relative_humidity_pct REAL,
    precipitation_mm REAL,
    rain_mm REAL,
    wind_speed_kmh REAL,
    wind_direction_deg REAL,
    weather_code INTEGER,
    ingested_at_utc TEXT NOT NULL,
    FOREIGN KEY (city_id) REFERENCES cities(city_id) ON DELETE CASCADE,
    UNIQUE(city_id, forecast_time_utc)
);

CREATE INDEX IF NOT EXISTS idx_forecast_city_time
    ON forecast(city_id, forecast_time_utc);

CREATE TABLE IF NOT EXISTS alerts (
    alert_id INTEGER PRIMARY KEY AUTOINCREMENT,
    city_id INTEGER NOT NULL,
    city TEXT NOT NULL,
    country TEXT NOT NULL,
    metric TEXT NOT NULL,
    current_value REAL NOT NULL,
    threshold REAL NOT NULL,
    severity TEXT NOT NULL CHECK(severity IN ('Critical', 'High', 'Moderate', 'Low')),
    timestamp_utc TEXT NOT NULL,
    status TEXT NOT NULL CHECK(status IN ('ACTIVE', 'RESOLVED')),
    resolved_at_utc TEXT,
    FOREIGN KEY (city_id) REFERENCES cities(city_id) ON DELETE CASCADE
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_alerts_active_unique
    ON alerts(city_id, metric) WHERE status = 'ACTIVE';
CREATE INDEX IF NOT EXISTS idx_alerts_status_time
    ON alerts(status, timestamp_utc DESC);

CREATE TABLE IF NOT EXISTS ingestion_runs (
    run_id INTEGER PRIMARY KEY AUTOINCREMENT,
    start_time_utc TEXT NOT NULL,
    end_time_utc TEXT,
    successful_cities INTEGER NOT NULL DEFAULT 0,
    failed_cities INTEGER NOT NULL DEFAULT 0,
    rows_inserted INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL CHECK(status IN ('RUNNING', 'SUCCESS', 'PARTIAL', 'FAILED')),
    notes TEXT
);
"""


@contextmanager
def get_connection(db_path: Path | None = None) -> Iterator[sqlite3.Connection]:
    """Yield an initialized SQLite connection with foreign keys and Row factory."""
    target = Path(db_path) if db_path else load_config().db_path
    target.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(target), timeout=30.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db(db_path: Path | None = None) -> Path:
    """Create all tables, constraints, and indexes if they do not exist."""
    target = Path(db_path) if db_path else load_config().db_path
    with get_connection(target) as conn:
        conn.executescript(SCHEMA_SQL)
    return target


def load_cities_csv(csv_path: Path | None = None) -> list[dict[str, Any]]:
    """Read monitored city definitions from CSV."""
    target = Path(csv_path) if csv_path else load_config().cities_csv_path
    if not target.exists():
        raise FileNotFoundError(f"Cities configuration file not found: {target}")

    cities: list[dict[str, Any]] = []
    with target.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        for row in reader:
            city_name = (row.get("city") or "").strip()
            country_name = (row.get("country") or "").strip()
            if not city_name or not country_name:
                continue
            cities.append(
                {
                    "city": city_name,
                    "country": country_name,
                    "region": (row.get("region") or "").strip(),
                    "latitude": float(row["latitude"]),
                    "longitude": float(row["longitude"]),
                    "timezone": (row.get("timezone") or "GMT").strip(),
                }
            )
    return cities


def upsert_cities(conn: sqlite3.Connection, cities: list[dict[str, Any]]) -> dict[tuple[str, str], int]:
    """Insert or update cities and return mapping of (city, country) -> city_id."""
    now = utc_now_iso()
    sql = """
    INSERT INTO cities (city, country, region, latitude, longitude, timezone, created_at_utc)
    VALUES (?, ?, ?, ?, ?, ?, ?)
    ON CONFLICT(city, country) DO UPDATE SET
        region = excluded.region,
        latitude = excluded.latitude,
        longitude = excluded.longitude,
        timezone = excluded.timezone
    """
    for item in cities:
        conn.execute(
            sql,
            (
                item["city"],
                item["country"],
                item.get("region", ""),
                item["latitude"],
                item["longitude"],
                item.get("timezone", "GMT"),
                now,
            ),
        )

    rows = conn.execute("SELECT city_id, city, country FROM cities").fetchall()
    return {(r["city"], r["country"]): int(r["city_id"]) for r in rows}


def insert_weather_readings(
    conn: sqlite3.Connection,
    city_id: int,
    records: list[dict[str, Any]],
) -> int:
    """Insert weather readings while preventing duplicates on (city_id, observation_time_utc)."""
    sql = """
    INSERT OR IGNORE INTO weather_readings (
        city_id, city, country, observation_time_utc,
        temperature_c, relative_humidity_pct, precipitation_mm,
        rain_mm, wind_speed_kmh, wind_direction_deg,
        weather_code, record_type, ingested_at_utc
    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """
    before = conn.total_changes
    conn.executemany(
        sql,
        [
            (
                city_id,
                r["city"],
                r["country"],
                r["observation_time_utc"],
                r.get("temperature_c"),
                r.get("relative_humidity_pct"),
                r.get("precipitation_mm"),
                r.get("rain_mm"),
                r.get("wind_speed_kmh"),
                r.get("wind_direction_deg"),
                r.get("weather_code"),
                r["record_type"],
                r["ingested_at_utc"],
            )
            for r in records
        ],
    )
    return conn.total_changes - before


def insert_air_quality_readings(
    conn: sqlite3.Connection,
    city_id: int,
    records: list[dict[str, Any]],
) -> int:
    """Insert air quality readings while preventing duplicates on (city_id, observation_time_utc)."""
    sql = """
    INSERT OR IGNORE INTO air_quality_readings (
        city_id, city, country, observation_time_utc,
        pm2_5, pm10, european_aqi, us_aqi,
        nitrogen_dioxide, ozone, carbon_monoxide,
        record_type, ingested_at_utc
    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """
    before = conn.total_changes
    conn.executemany(
        sql,
        [
            (
                city_id,
                r["city"],
                r["country"],
                r["observation_time_utc"],
                r.get("pm2_5"),
                r.get("pm10"),
                r.get("european_aqi"),
                r.get("us_aqi"),
                r.get("nitrogen_dioxide"),
                r.get("ozone"),
                r.get("carbon_monoxide"),
                r["record_type"],
                r["ingested_at_utc"],
            )
            for r in records
        ],
    )
    return conn.total_changes - before


def upsert_forecast_records(
    conn: sqlite3.Connection,
    city_id: int,
    records: list[dict[str, Any]],
) -> int:
    """Insert new forecast horizons or refresh when a newer forecast generation arrives."""
    sql = """
    INSERT INTO forecast (
        city_id, city, country, forecast_time_utc, forecast_generated_at_utc,
        temperature_c, relative_humidity_pct, precipitation_mm,
        rain_mm, wind_speed_kmh, wind_direction_deg,
        weather_code, ingested_at_utc
    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    ON CONFLICT(city_id, forecast_time_utc) DO UPDATE SET
        forecast_generated_at_utc = excluded.forecast_generated_at_utc,
        temperature_c = excluded.temperature_c,
        relative_humidity_pct = excluded.relative_humidity_pct,
        precipitation_mm = excluded.precipitation_mm,
        rain_mm = excluded.rain_mm,
        wind_speed_kmh = excluded.wind_speed_kmh,
        wind_direction_deg = excluded.wind_direction_deg,
        weather_code = excluded.weather_code,
        ingested_at_utc = excluded.ingested_at_utc
    WHERE excluded.forecast_generated_at_utc > forecast.forecast_generated_at_utc
    """
    before = conn.total_changes
    conn.executemany(
        sql,
        [
            (
                city_id,
                r["city"],
                r["country"],
                r["forecast_time_utc"],
                r["forecast_generated_at_utc"],
                r.get("temperature_c"),
                r.get("relative_humidity_pct"),
                r.get("precipitation_mm"),
                r.get("rain_mm"),
                r.get("wind_speed_kmh"),
                r.get("wind_direction_deg"),
                r.get("weather_code"),
                r["ingested_at_utc"],
            )
            for r in records
        ],
    )
    return conn.total_changes - before


def record_ingestion_run(
    conn: sqlite3.Connection,
    start_time_utc: str,
    end_time_utc: str,
    successful_cities: int,
    failed_cities: int,
    rows_inserted: int,
    status: str,
    notes: str = "",
) -> int:
    """Persist an ingestion execution summary row."""
    cursor = conn.execute(
        """
        INSERT INTO ingestion_runs (
            start_time_utc, end_time_utc, successful_cities,
            failed_cities, rows_inserted, status, notes
        ) VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (
            start_time_utc,
            end_time_utc,
            successful_cities,
            failed_cities,
            rows_inserted,
            status,
            notes,
        ),
    )
    return int(cursor.lastrowid)


_TABLE_COUNT_QUERIES = {
    "cities": "SELECT COUNT(*) FROM cities",
    "weather_readings": "SELECT COUNT(*) FROM weather_readings",
    "air_quality_readings": "SELECT COUNT(*) FROM air_quality_readings",
    "forecast": "SELECT COUNT(*) FROM forecast",
    "alerts": "SELECT COUNT(*) FROM alerts",
    "ingestion_runs": "SELECT COUNT(*) FROM ingestion_runs",
}


def get_table_counts(db_path: Path | None = None) -> dict[str, int]:
    """Return row counts for core tables."""
    with get_connection(db_path) as conn:
        return {table: int(conn.execute(sql).fetchone()[0]) for table, sql in _TABLE_COUNT_QUERIES.items()}


if __name__ == "__main__":
    cfg: AppConfig = load_config()
    path = init_db(cfg.db_path)
    cities = load_cities_csv(cfg.cities_csv_path)
    with get_connection(path) as conn:
        upsert_cities(conn, cities)
    print(f"Initialized database at {path}: {get_table_counts(path)}")
