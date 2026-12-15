"""End-to-end ingestion, fault isolation, logging, and scheduler tests."""

from __future__ import annotations

import csv
import threading
import time
from pathlib import Path
from unittest.mock import patch

from scripts.common import AppConfig
from scripts.database import get_table_counts
from scripts.ingest import run_ingestion
from scripts.scheduler import execute_scheduled_job, run_scheduler


def _write_test_cities(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["city", "country", "region", "latitude", "longitude", "timezone"])
        writer.writerow(["Coimbatore", "India", "South Asia", "11.0168", "76.9558", "Asia/Kolkata"])
        writer.writerow(["London", "United Kingdom", "Europe", "51.5074", "-0.1278", "Europe/London"])


def _mock_weather_payload(temp: float = 28.0) -> dict:
    return {
        "current": {
            "time": "2026-12-15T12:15",
            "temperature_2m": temp,
            "relative_humidity_2m": 55.0,
            "precipitation": 0.0,
            "rain": 0.0,
            "wind_speed_10m": 10.0,
            "wind_direction_10m": 90.0,
            "weather_code": 1,
        },
        "hourly": {
            "time": ["2026-12-15T11:00", "2026-12-15T12:00", "2026-12-15T13:00"],
            "temperature_2m": [27.0, temp, temp + 1.0],
            "relative_humidity_2m": [58.0, 55.0, 52.0],
            "precipitation": [0.0, 0.0, 0.0],
            "rain": [0.0, 0.0, 0.0],
            "wind_speed_10m": [9.0, 10.0, 11.0],
            "wind_direction_10m": [85.0, 90.0, 95.0],
            "weather_code": [1, 1, 2],
        },
    }


def _mock_aq_payload(us_aqi: float = 65.0) -> dict:
    return {
        "current": {
            "time": "2026-12-15T12:00",
            "pm2_5": 18.0,
            "pm10": 24.0,
            "european_aqi": 36.0,
            "us_aqi": us_aqi,
            "nitrogen_dioxide": 12.0,
            "ozone": 60.0,
            "carbon_monoxide": 300.0,
        },
        "hourly": {
            "time": ["2026-12-15T11:00", "2026-12-15T12:00", "2026-12-15T13:00"],
            "pm2_5": [17.0, 18.0, 19.0],
            "pm10": [22.0, 24.0, 25.0],
            "european_aqi": [34.0, 36.0, 38.0],
            "us_aqi": [60.0, us_aqi, 68.0],
            "nitrogen_dioxide": [11.0, 12.0, 13.0],
            "ozone": [58.0, 60.0, 62.0],
            "carbon_monoxide": [290.0, 300.0, 310.0],
        },
    }


def _cfg(tmp_path: Path) -> AppConfig:
    cities_csv = tmp_path / "cities.csv"
    _write_test_cities(cities_csv)
    return AppConfig(
        weather_url="https://api.open-meteo.com/v1/forecast",
        air_quality_url="https://air-quality-api.open-meteo.com/v1/air-quality",
        db_path=tmp_path / "weather.db",
        cities_csv_path=cities_csv,
        powerbi_export_dir=tmp_path / "powerbi",
        raw_data_dir=tmp_path / "raw",
        log_file_path=tmp_path / "ingest.log",
        request_timeout=2.0,
        max_retries=2,
        backoff_factor=0.01,
        past_days=2,
        forecast_days=2,
        ingest_interval_minutes=15,
    )


def test_ingestion_three_runs_prevents_duplicates(tmp_path) -> None:
    cfg = _cfg(tmp_path)
    with (
        patch("scripts.ingest.fetch_weather_data", return_value=_mock_weather_payload()),
        patch("scripts.ingest.fetch_air_quality_data", return_value=_mock_aq_payload()),
    ):
        r1 = run_ingestion(config=cfg)
        r2 = run_ingestion(config=cfg)
        r3 = run_ingestion(config=cfg)

    assert r1.status == "SUCCESS"
    assert r1.total_rows_inserted == 12  # per city: 3 weather + 2 aq + 1 forecast = 6 * 2 = 12
    assert r2.total_rows_inserted == 0
    assert r3.total_rows_inserted == 0

    counts = get_table_counts(cfg.db_path)
    assert counts["cities"] == 2
    assert counts["weather_readings"] == 6
    assert counts["air_quality_readings"] == 4
    assert counts["forecast"] == 2
    assert counts["ingestion_runs"] == 3


def test_ingestion_continues_when_one_city_fails_and_logs_error(tmp_path) -> None:
    cfg = _cfg(tmp_path)

    from scripts.common import APIError

    def _weather_api_error(lat: float, lon: float, **_kwargs):
        if lat > 50:
            raise APIError("Simulated London API failure")
        return _mock_weather_payload()

    with (
        patch("scripts.ingest.fetch_weather_data", side_effect=_weather_api_error),
        patch("scripts.ingest.fetch_air_quality_data", return_value=_mock_aq_payload()),
    ):
        res = run_ingestion(config=cfg)

    assert res.status == "PARTIAL"
    assert res.successful_cities == ["Coimbatore"]
    assert len(res.failed_cities) == 1
    assert res.failed_cities[0]["city"] == "London"
    log_text = cfg.log_file_path.read_text(encoding="utf-8")
    assert "Simulated London API failure" in log_text


def test_scheduler_runs_multiple_cycles_and_prevents_overlap(tmp_path) -> None:
    cfg = _cfg(tmp_path)
    with (
        patch("scripts.ingest.fetch_weather_data", return_value=_mock_weather_payload()),
        patch("scripts.ingest.fetch_air_quality_data", return_value=_mock_aq_payload()),
    ):
        runs = run_scheduler(interval_seconds=1, max_runs=2, run_immediately=True, config=cfg)
        assert len(runs) == 2
        assert all(r.status == "SUCCESS" for r in runs)

    # Verify non-overlapping job lock skips concurrent trigger
    started = threading.Event()
    release = threading.Event()

    def _slow_ingest(**_kwargs):
        started.set()
        release.wait(timeout=2.0)
        from scripts.ingest import IngestionSummary

        return IngestionSummary(start_time_utc="2026-12-15T12:00:00Z", end_time_utc="2026-12-15T12:00:01Z")

    with patch("scripts.scheduler.run_ingestion", side_effect=_slow_ingest):
        t = threading.Thread(target=execute_scheduled_job, kwargs={"config": cfg})
        t.start()
        assert started.wait(timeout=1.0)
        skipped = execute_scheduled_job(config=cfg)
        assert skipped is None
        release.set()
        t.join(timeout=2.0)
        time.sleep(0.05)
