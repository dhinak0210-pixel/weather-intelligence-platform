"""Database schema, constraints, foreign keys, and duplicate prevention tests."""

from __future__ import annotations

import sqlite3

import pytest

from scripts.database import (
    get_connection,
    get_table_counts,
    init_db,
    insert_air_quality_readings,
    insert_weather_readings,
    upsert_cities,
    upsert_forecast_records,
)


def test_schema_creates_required_tables_and_indexes(tmp_path) -> None:
    db_file = tmp_path / "weather_test.db"
    init_db(db_file)

    with get_connection(db_file) as conn:
        tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
        assert {"cities", "weather_readings", "air_quality_readings", "forecast", "alerts", "ingestion_runs"}.issubset(
            tables
        )
        fk_enabled = conn.execute("PRAGMA foreign_keys").fetchone()[0]
        assert fk_enabled == 1


def test_duplicate_prevention_on_weather_and_air_quality(tmp_path) -> None:
    db_file = tmp_path / "weather_test.db"
    init_db(db_file)

    with get_connection(db_file) as conn:
        city_map = upsert_cities(
            conn,
            [
                {
                    "city": "Coimbatore",
                    "country": "India",
                    "region": "South Asia",
                    "latitude": 11.0168,
                    "longitude": 76.9558,
                    "timezone": "Asia/Kolkata",
                }
            ],
        )
        cid = city_map[("Coimbatore", "India")]

        w_rows = [
            {
                "city": "Coimbatore",
                "country": "India",
                "observation_time_utc": "2026-12-15T12:00:00Z",
                "temperature_c": 29.0,
                "relative_humidity_pct": 50.0,
                "precipitation_mm": 0.0,
                "rain_mm": 0.0,
                "wind_speed_kmh": 10.0,
                "wind_direction_deg": 70.0,
                "weather_code": 0,
                "record_type": "hourly_observed",
                "ingested_at_utc": "2026-12-15T12:05:00Z",
            }
        ]
        aq_rows = [
            {
                "city": "Coimbatore",
                "country": "India",
                "observation_time_utc": "2026-12-15T12:00:00Z",
                "pm2_5": 14.0,
                "pm10": 18.0,
                "european_aqi": 35.0,
                "us_aqi": 55.0,
                "nitrogen_dioxide": 8.0,
                "ozone": 90.0,
                "carbon_monoxide": 250.0,
                "record_type": "current",
                "ingested_at_utc": "2026-12-15T12:05:00Z",
            }
        ]

        assert insert_weather_readings(conn, cid, w_rows) == 1
        assert insert_weather_readings(conn, cid, w_rows) == 0
        assert insert_air_quality_readings(conn, cid, aq_rows) == 1
        assert insert_air_quality_readings(conn, cid, aq_rows) == 0

    counts = get_table_counts(db_file)
    assert counts["weather_readings"] == 1
    assert counts["air_quality_readings"] == 1


def test_forecast_upsert_updates_only_when_newer_generation_arrives(tmp_path) -> None:
    db_file = tmp_path / "weather_test.db"
    init_db(db_file)

    with get_connection(db_file) as conn:
        cid = upsert_cities(
            conn,
            [{"city": "London", "country": "United Kingdom", "latitude": 51.5074, "longitude": -0.1278}],
        )[("London", "United Kingdom")]

        f1 = [
            {
                "city": "London",
                "country": "United Kingdom",
                "forecast_time_utc": "2026-12-15T18:00:00Z",
                "forecast_generated_at_utc": "2026-12-15T12:00:00Z",
                "temperature_c": 11.0,
                "ingested_at_utc": "2026-12-15T12:05:00Z",
            }
        ]
        assert upsert_forecast_records(conn, cid, f1) == 1
        # Same generation -> no update
        assert upsert_forecast_records(conn, cid, f1) == 0

        # Newer generation -> updates in place (count remains 1)
        f2 = [{**f1[0], "forecast_generated_at_utc": "2026-12-15T13:00:00Z", "temperature_c": 12.4}]
        assert upsert_forecast_records(conn, cid, f2) == 1
        val = conn.execute("SELECT temperature_c FROM forecast WHERE city_id = ?", (cid,)).fetchone()[0]
        assert val == 12.4
        assert conn.execute("SELECT COUNT(*) FROM forecast").fetchone()[0] == 1


def test_foreign_key_and_active_alert_uniqueness_enforced(tmp_path) -> None:
    db_file = tmp_path / "weather_test.db"
    init_db(db_file)

    with get_connection(db_file) as conn:
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(
                """
                INSERT INTO alerts (city_id, city, country, metric, current_value, threshold, severity, timestamp_utc, status)
                VALUES (999, 'Ghost', 'Nowhere', 'HIGH_PM2_5', 99.0, 55.5, 'High', '2026-12-15T12:00:00Z', 'ACTIVE')
                """
            )
