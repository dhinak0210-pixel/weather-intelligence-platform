"""Open-Meteo Weather Forecast API client and response normalizer."""

from __future__ import annotations

import json
import logging
from typing import Any

import requests

from scripts.common import (
    AppConfig,
    fetch_json_with_retries,
    get_logger,
    load_config,
    normalize_utc_timestamp,
    safe_float,
    safe_int,
    utc_now_iso,
    validate_series_payload,
)

WEATHER_VARIABLES: tuple[str, ...] = (
    "temperature_2m",
    "relative_humidity_2m",
    "precipitation",
    "rain",
    "wind_speed_10m",
    "wind_direction_10m",
    "weather_code",
)


def fetch_weather_data(
    latitude: float,
    longitude: float,
    *,
    config: AppConfig | None = None,
    session: requests.Session | None = None,
    logger: logging.Logger | None = None,
) -> dict[str, Any]:
    """Fetch raw current + hourly weather data from Open-Meteo for coordinates."""
    cfg = config or load_config()
    log = logger or get_logger("weather_api", cfg.log_file_path)
    var_csv = ",".join(WEATHER_VARIABLES)
    params = {
        "latitude": latitude,
        "longitude": longitude,
        "current": var_csv,
        "hourly": var_csv,
        "timezone": "GMT",
        "past_days": cfg.past_days,
        "forecast_days": cfg.forecast_days,
    }
    payload = fetch_json_with_retries(
        cfg.weather_url,
        params,
        session=session,
        timeout=cfg.request_timeout,
        max_retries=cfg.max_retries,
        backoff_factor=cfg.backoff_factor,
        logger=log,
    )
    validate_series_payload(payload, WEATHER_VARIABLES, WEATHER_VARIABLES)
    return payload


def normalize_weather_payload(
    payload: dict[str, Any],
    city: str,
    country: str,
    *,
    ingested_at_utc: str | None = None,
) -> dict[str, Any]:
    """Split Open-Meteo weather payload into observed readings and future forecasts.

    Observations are rows with hourly timestamp <= current.time plus the current
    instantaneous reading (marked with source_type='current' or 'hourly_observed').
    Future rows (hourly timestamp > current.time) are routed to forecast records.
    """
    ingest_ts = ingested_at_utc or utc_now_iso()
    current = payload["current"]
    current_ts = normalize_utc_timestamp(current["time"])

    current_record = {
        "city": city,
        "country": country,
        "observation_time_utc": current_ts,
        "temperature_c": safe_float(current.get("temperature_2m")),
        "relative_humidity_pct": safe_float(current.get("relative_humidity_2m")),
        "precipitation_mm": safe_float(current.get("precipitation")),
        "rain_mm": safe_float(current.get("rain")),
        "wind_speed_kmh": safe_float(current.get("wind_speed_10m")),
        "wind_direction_deg": safe_float(current.get("wind_direction_10m")),
        "weather_code": safe_int(current.get("weather_code")),
        "record_type": "current",
        "ingested_at_utc": ingest_ts,
    }

    hourly = payload["hourly"]
    times = hourly["time"]
    observed_records: list[dict[str, Any]] = []
    forecast_records: list[dict[str, Any]] = []

    for idx, raw_ts in enumerate(times):
        obs_ts = normalize_utc_timestamp(raw_ts)
        row = {
            "city": city,
            "country": country,
            "temperature_c": safe_float(hourly["temperature_2m"][idx]),
            "relative_humidity_pct": safe_float(hourly["relative_humidity_2m"][idx]),
            "precipitation_mm": safe_float(hourly["precipitation"][idx]),
            "rain_mm": safe_float(hourly["rain"][idx]),
            "wind_speed_kmh": safe_float(hourly["wind_speed_10m"][idx]),
            "wind_direction_deg": safe_float(hourly["wind_direction_10m"][idx]),
            "weather_code": safe_int(hourly["weather_code"][idx]),
            "ingested_at_utc": ingest_ts,
        }
        if obs_ts <= current_ts:
            observed_records.append(
                {
                    **row,
                    "observation_time_utc": obs_ts,
                    "record_type": "hourly_observed",
                }
            )
        else:
            forecast_records.append(
                {
                    "city": city,
                    "country": country,
                    "forecast_time_utc": obs_ts,
                    "forecast_generated_at_utc": current_ts,
                    "temperature_c": row["temperature_c"],
                    "relative_humidity_pct": row["relative_humidity_pct"],
                    "precipitation_mm": row["precipitation_mm"],
                    "rain_mm": row["rain_mm"],
                    "wind_speed_kmh": row["wind_speed_kmh"],
                    "wind_direction_deg": row["wind_direction_deg"],
                    "weather_code": row["weather_code"],
                    "ingested_at_utc": ingest_ts,
                }
            )

    return {
        "current": current_record,
        "observed_hourly": observed_records,
        "forecast_hourly": forecast_records,
        "api_current_time_utc": current_ts,
    }


if __name__ == "__main__":
    cfg = load_config()
    log = get_logger("weather_api_smoke", cfg.log_file_path)
    sample = fetch_weather_data(11.0168, 76.9558, config=cfg, logger=log)
    normalized = normalize_weather_payload(sample, "Coimbatore", "India")
    print(
        json.dumps(
            {
                "city": "Coimbatore",
                "current": normalized["current"],
                "observed_hourly_count": len(normalized["observed_hourly"]),
                "forecast_hourly_count": len(normalized["forecast_hourly"]),
            },
            indent=2,
        )
    )
