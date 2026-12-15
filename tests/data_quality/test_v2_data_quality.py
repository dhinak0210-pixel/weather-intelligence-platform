"""Data quality framework and invalid-record rejection tests."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pandas as pd

from ingestion.config import CityConfig, load_platform_config
from ingestion.connectors.open_meteo_connector import APIResponseEnvelope
from ingestion.ingestion_manager import PipelineRunResult
from monitoring.data_quality import evaluate_data_quality
from storage.bronze.bronze_store import persist_bronze_envelope
from storage.silver.silver_processor import process_bronze_files_to_silver


def test_silver_rejects_impossible_physical_values_and_scores_dq(tmp_path: Path) -> None:
    base = load_platform_config()
    cities_csv = tmp_path / "cities.csv"
    cities_csv.write_text(
        "city,country,region,latitude,longitude,timezone,population_tier\n"
        "DQCity,India,South Asia,11.0,77.0,Asia/Kolkata,metro\n",
        encoding="utf-8",
    )
    cfg = replace(
        base,
        bronze_dir=tmp_path / "bronze",
        silver_dir=tmp_path / "silver",
        gold_dir=tmp_path / "gold",
        cities_csv_path=cities_csv,
    )
    city = CityConfig("DQCity", "India", "South Asia", 11.0, 77.0, "Asia/Kolkata")
    bad_w = APIResponseEnvelope(
        request_id="req-bad",
        source_name="open_meteo_weather",
        endpoint_url=cfg.weather_url,
        params={},
        http_status=200,
        latency_ms=10.0,
        ingested_at_utc="2026-12-15T12:00:00Z",
        payload={
            "current": {
                "time": "2026-12-15T12:00",
                "temperature_2m": 999.0,  # Physically impossible -> rejected
                "apparent_temperature": 25.0,
                "relative_humidity_2m": 50.0,
                "precipitation": 0.0,
                "rain": 0.0,
                "wind_speed_10m": 10.0,
                "wind_direction_10m": 90.0,
                "weather_code": 0,
            },
            "hourly": {
                "time": ["2026-12-15T11:00"],
                "temperature_2m": [25.0],
                "apparent_temperature": [26.0],
                "relative_humidity_2m": [50.0],
                "precipitation": [0.0],
                "rain": [0.0],
                "wind_speed_10m": [10.0],
                "wind_direction_10m": [90.0],
                "weather_code": [0],
            },
        },
    )
    bpath = persist_bronze_envelope(cfg.bronze_dir, "dqrun", city, bad_w)
    stats = process_bronze_files_to_silver([bpath], cfg)
    assert stats.rejected_rows_added == 1
    assert (cfg.silver_dir / "rejected_records.parquet").exists()
    rej = pd.read_parquet(cfg.silver_dir / "rejected_records.parquet")
    assert "temperature_c=999.0" in rej.iloc[0]["reason"]

    run_res = PipelineRunResult(
        run_id="dqrun",
        started_at_utc="2026-12-15T12:00:00Z",
        completed_at_utc="2026-12-15T12:00:05Z",
        successful_cities=["DQCity"],
        bronze_files=[bpath],
        silver_stats=stats,
    )
    dq = evaluate_data_quality(run_res, cfg)
    assert dq.rejected_records == 1
    assert dq.uniqueness_score == 100.0
    assert dq.referential_integrity_score == 100.0
