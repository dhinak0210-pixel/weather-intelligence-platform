"""End-to-end synthetic pipeline execution, recovery replay, and Power BI export validation."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from ingestion.config import load_platform_config
from ingestion.connectors.open_meteo_connector import APIResponseEnvelope
from orchestration.pipeline import run_full_platform_pipeline
from orchestration.recovery import replay_bronze_to_warehouse


def test_end_to_end_pipeline_and_bronze_recovery(tmp_path: Path) -> None:
    base = load_platform_config()
    cities_csv = tmp_path / "cities.csv"
    cities_csv.write_text(
        "city,country,region,latitude,longitude,timezone,population_tier\n"
        "E2ECity,India,South Asia,12.9716,77.5946,Asia/Kolkata,megacity\n",
        encoding="utf-8",
    )
    cfg = replace(
        base,
        bronze_dir=tmp_path / "bronze",
        silver_dir=tmp_path / "silver",
        gold_dir=tmp_path / "gold",
        archive_dir=tmp_path / "archive",
        powerbi_dir=tmp_path / "powerbi",
        cities_csv_path=cities_csv,
        sqlite_fallback_path=tmp_path / "e2e.db",
        database_url=f"sqlite:///{tmp_path / 'e2e.db'}",
        log_file_path=tmp_path / "e2e.log",
        rate_limit_sleep_seconds=0.0,
    )

    def _mock_w(_conn, _city, _cfg, **_kw):
        return APIResponseEnvelope(
            request_id="e2e-w",
            source_name="open_meteo_weather",
            endpoint_url=cfg.weather_url,
            params={},
            http_status=200,
            latency_ms=15.0,
            ingested_at_utc="2026-12-15T12:00:00Z",
            payload={
                "current": {
                    "time": "2026-12-15T12:00",
                    "temperature_2m": 28.0,
                    "apparent_temperature": 30.0,
                    "relative_humidity_2m": 60.0,
                    "precipitation": 0.0,
                    "rain": 0.0,
                    "wind_speed_10m": 12.0,
                    "wind_direction_10m": 90.0,
                    "weather_code": 1,
                },
                "hourly": {
                    "time": ["2026-12-15T11:00", "2026-12-15T12:00", "2026-12-15T13:00"],
                    "temperature_2m": [27.0, 28.0, 29.0],
                    "apparent_temperature": [29.0, 30.0, 31.0],
                    "relative_humidity_2m": [62.0, 60.0, 58.0],
                    "precipitation": [0.0, 0.0, 0.0],
                    "rain": [0.0, 0.0, 0.0],
                    "wind_speed_10m": [10.0, 12.0, 14.0],
                    "wind_direction_10m": [85.0, 90.0, 95.0],
                    "weather_code": [1, 1, 2],
                },
            },
        )

    def _mock_a(_conn, _city, _cfg, **_kw):
        return APIResponseEnvelope(
            request_id="e2e-a",
            source_name="open_meteo_air_quality",
            endpoint_url=cfg.air_quality_url,
            params={},
            http_status=200,
            latency_ms=15.0,
            ingested_at_utc="2026-12-15T12:00:00Z",
            payload={
                "current": {
                    "time": "2026-12-15T12:00",
                    "pm2_5": 15.0,
                    "pm10": 25.0,
                    "european_aqi": 35.0,
                    "us_aqi": 55.0,
                    "nitrogen_dioxide": 14.0,
                    "ozone": 50.0,
                    "carbon_monoxide": 300.0,
                    "sulphur_dioxide": 5.0,
                },
                "hourly": {
                    "time": ["2026-12-15T11:00", "2026-12-15T12:00"],
                    "pm2_5": [14.0, 15.0],
                    "pm10": [22.0, 25.0],
                    "european_aqi": [32.0, 35.0],
                    "us_aqi": [52.0, 55.0],
                    "nitrogen_dioxide": [12.0, 14.0],
                    "ozone": [48.0, 50.0],
                    "carbon_monoxide": [290.0, 300.0],
                    "sulphur_dioxide": [4.0, 5.0],
                },
            },
        )

    with (
        patch("ingestion.ingestion_manager.extract_weather", side_effect=_mock_w),
        patch("ingestion.ingestion_manager.extract_air_quality", side_effect=_mock_a),
    ):
        summary = run_full_platform_pipeline(cfg=cfg, database_url=cfg.database_url, export_powerbi=True)

    assert summary["status"] == "SUCCESS"
    assert summary["powerbi_exports"] >= 10
    assert (cfg.powerbi_dir / "dim_city.csv").exists()
    assert (cfg.powerbi_dir / "fact_weather.csv").exists()

    # Recovery replay from Bronze should succeed idempotently
    replay = replay_bronze_to_warehouse(cfg=cfg, database_url=cfg.database_url)
    assert replay["bronze_files"] == 2
