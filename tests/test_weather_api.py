"""Unit and integration tests for Open-Meteo Weather API client."""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest
import requests

from scripts.common import APIError, AppConfig, normalize_utc_timestamp
from scripts.weather_api import WEATHER_VARIABLES, fetch_weather_data, normalize_weather_payload


def _sample_weather_payload() -> dict:
    return {
        "latitude": 11.0,
        "longitude": 77.0,
        "current": {
            "time": "2026-12-15T12:15",
            "temperature_2m": 29.7,
            "relative_humidity_2m": 49,
            "precipitation": 0.0,
            "rain": 0.0,
            "wind_speed_10m": 12.2,
            "wind_direction_10m": 71,
            "weather_code": 0,
        },
        "hourly": {
            "time": ["2026-12-15T11:00", "2026-12-15T12:00", "2026-12-15T13:00"],
            "temperature_2m": [28.5, 29.4, 30.1],
            "relative_humidity_2m": [52, 50, None],
            "precipitation": [0.0, 0.2, 0.0],
            "rain": [0.0, 0.2, 0.0],
            "wind_speed_10m": [10.0, 11.5, 13.0],
            "wind_direction_10m": [70, 72, 75],
            "weather_code": [0, 1, 2],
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


def test_normalize_weather_splits_observed_and_forecast() -> None:
    payload = _sample_weather_payload()
    norm = normalize_weather_payload(payload, "Coimbatore", "India", ingested_at_utc="2026-12-15T12:16:00Z")

    assert norm["current"]["observation_time_utc"] == "2026-12-15T12:15:00Z"
    assert norm["current"]["record_type"] == "current"
    assert len(norm["observed_hourly"]) == 2
    assert len(norm["forecast_hourly"]) == 1
    assert norm["forecast_hourly"][0]["forecast_time_utc"] == "2026-12-15T13:00:00Z"
    assert norm["forecast_hourly"][0]["relative_humidity_pct"] is None


def test_fetch_weather_retries_on_timeout_then_succeeds(tmp_path) -> None:
    ok_response = MagicMock()
    ok_response.status_code = 200
    ok_response.json.return_value = _sample_weather_payload()
    ok_response.raise_for_status.return_value = None

    session = MagicMock(spec=requests.Session)
    session.get.side_effect = [requests.Timeout("timed out"), ok_response]

    result = fetch_weather_data(11.0168, 76.9558, config=_test_config(tmp_path), session=session)
    assert result["current"]["temperature_2m"] == 29.7
    assert session.get.call_count == 2


def test_fetch_weather_rejects_malformed_payload(tmp_path) -> None:
    bad_payload = _sample_weather_payload()
    del bad_payload["hourly"]["temperature_2m"]

    bad_resp = MagicMock()
    bad_resp.status_code = 200
    bad_resp.json.return_value = bad_payload
    bad_resp.raise_for_status.return_value = None

    session = MagicMock(spec=requests.Session)
    session.get.return_value = bad_resp

    with pytest.raises(APIError, match="temperature_2m"):
        fetch_weather_data(11.0, 77.0, config=_test_config(tmp_path), session=session)


def test_timestamp_normalization_to_utc() -> None:
    assert normalize_utc_timestamp("2026-12-15T12:00") == "2026-12-15T12:00:00Z"
    assert normalize_utc_timestamp("2026-12-15T17:30:00+05:30") == "2026-12-15T12:00:00Z"
    assert len(WEATHER_VARIABLES) == 7


@pytest.mark.live_api
def test_live_weather_api_connectivity() -> None:
    payload = fetch_weather_data(11.0168, 76.9558)
    assert "current" in payload and "hourly" in payload
    assert payload["current"]["temperature_2m"] is not None
