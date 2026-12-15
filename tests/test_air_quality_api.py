"""Unit and integration tests for Open-Meteo Air Quality API client."""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest
import requests

from scripts.air_quality_api import (
    AIR_QUALITY_VARIABLES,
    fetch_air_quality_data,
    normalize_air_quality_payload,
)
from scripts.common import APIError, AppConfig


def _sample_aq_payload() -> dict:
    return {
        "latitude": 28.6,
        "longitude": 77.2,
        "current": {
            "time": "2026-12-15T12:00",
            "pm2_5": 51.0,
            "pm10": 75.4,
            "european_aqi": 68,
            "us_aqi": 158,
            "nitrogen_dioxide": 32.5,
            "ozone": 44.0,
            "carbon_monoxide": 590.0,
        },
        "hourly": {
            "time": ["2026-12-15T11:00", "2026-12-15T12:00", "2026-12-15T13:00"],
            "pm2_5": [49.0, 51.0, 55.0],
            "pm10": [70.0, None, 80.0],
            "european_aqi": [64, 68, 70],
            "us_aqi": [152, 158, 160],
            "nitrogen_dioxide": [30.0, 32.5, 34.0],
            "ozone": [42.0, 44.0, 46.0],
            "carbon_monoxide": [560.0, 590.0, 610.0],
        },
    }


def _test_config(tmp_path) -> AppConfig:
    return AppConfig(
        weather_url="https://api.open-meteo.com/v1/forecast",
        air_quality_url="https://air-quality-api.open-meteo.com/v1/air-quality",
        db_path=tmp_path / "test.db",
        cities_csv_path=tmp_path / "cities.csv",
        powerbi_export_dir=tmp_path / "powerbi",
        raw_data_dir=tmp_path / "raw",
        log_file_path=tmp_path / "test.log",
        request_timeout=2.0,
        max_retries=2,
        backoff_factor=0.01,
        past_days=2,
        forecast_days=2,
        ingest_interval_minutes=15,
    )


def test_normalize_air_quality_excludes_future_hours_and_handles_nulls() -> None:
    payload = _sample_aq_payload()
    norm = normalize_air_quality_payload(payload, "Delhi", "India", ingested_at_utc="2026-12-15T12:05:00Z")

    assert norm["current"]["city"] == "Delhi"
    assert norm["current"]["us_aqi"] == 158.0
    assert len(norm["observed_hourly"]) == 2
    assert norm["observed_hourly"][1]["pm10"] is None
    assert len(AIR_QUALITY_VARIABLES) == 7


def test_fetch_air_quality_handles_api_error_json(tmp_path) -> None:
    err_resp = MagicMock()
    err_resp.status_code = 200
    err_resp.json.return_value = {"error": True, "reason": "Invalid coordinate"}
    err_resp.raise_for_status.return_value = None

    session = MagicMock(spec=requests.Session)
    session.get.return_value = err_resp

    with pytest.raises(APIError, match="Invalid coordinate"):
        fetch_air_quality_data(999.0, 999.0, config=_test_config(tmp_path), session=session)


def test_fetch_air_quality_retries_503_and_fails_cleanly(tmp_path) -> None:
    err_resp = MagicMock()
    err_resp.status_code = 503

    session = MagicMock(spec=requests.Session)
    session.get.return_value = err_resp

    with pytest.raises(APIError, match="Failed to fetch"):
        fetch_air_quality_data(28.6, 77.2, config=_test_config(tmp_path), session=session)
    assert session.get.call_count == 2


@pytest.mark.live_api
def test_live_air_quality_api_connectivity() -> None:
    payload = fetch_air_quality_data(28.6139, 77.2090)
    assert "current" in payload and "hourly" in payload
    assert payload["current"]["us_aqi"] is not None
