"""Open-Meteo Air Quality API client and response normalizer."""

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
    utc_now_iso,
    validate_series_payload,
)

AIR_QUALITY_VARIABLES: tuple[str, ...] = (
    "pm2_5",
    "pm10",
    "european_aqi",
    "us_aqi",
    "nitrogen_dioxide",
    "ozone",
    "carbon_monoxide",
)


def fetch_air_quality_data(
    latitude: float,
    longitude: float,
    *,
    config: AppConfig | None = None,
    session: requests.Session | None = None,
    logger: logging.Logger | None = None,
) -> dict[str, Any]:
    """Fetch raw current + hourly air quality data from Open-Meteo for coordinates."""
    cfg = config or load_config()
    log = logger or get_logger("air_quality_api", cfg.log_file_path)
    var_csv = ",".join(AIR_QUALITY_VARIABLES)
    params = {
        "latitude": latitude,
        "longitude": longitude,
        "current": var_csv,
        "hourly": var_csv,
        "domains": "auto",
        "timezone": "GMT",
        "past_days": cfg.past_days,
        "forecast_days": cfg.forecast_days,
    }
    payload = fetch_json_with_retries(
        cfg.air_quality_url,
        params,
        session=session,
        timeout=cfg.request_timeout,
        max_retries=cfg.max_retries,
        backoff_factor=cfg.backoff_factor,
        logger=log,
    )
    validate_series_payload(payload, AIR_QUALITY_VARIABLES, AIR_QUALITY_VARIABLES)
    return payload


def normalize_air_quality_payload(
    payload: dict[str, Any],
    city: str,
    country: str,
    *,
    ingested_at_utc: str | None = None,
) -> dict[str, Any]:
    """Normalize Open-Meteo air quality response into current and hourly observed readings."""
    ingest_ts = ingested_at_utc or utc_now_iso()
    current = payload["current"]
    current_ts = normalize_utc_timestamp(current["time"])

    current_record = {
        "city": city,
        "country": country,
        "observation_time_utc": current_ts,
        "pm2_5": safe_float(current.get("pm2_5")),
        "pm10": safe_float(current.get("pm10")),
        "european_aqi": safe_float(current.get("european_aqi")),
        "us_aqi": safe_float(current.get("us_aqi")),
        "nitrogen_dioxide": safe_float(current.get("nitrogen_dioxide")),
        "ozone": safe_float(current.get("ozone")),
        "carbon_monoxide": safe_float(current.get("carbon_monoxide")),
        "record_type": "current",
        "ingested_at_utc": ingest_ts,
    }

    hourly = payload["hourly"]
    times = hourly["time"]
    observed_records: list[dict[str, Any]] = []

    for idx, raw_ts in enumerate(times):
        obs_ts = normalize_utc_timestamp(raw_ts)
        if obs_ts > current_ts:
            continue
        observed_records.append(
            {
                "city": city,
                "country": country,
                "observation_time_utc": obs_ts,
                "pm2_5": safe_float(hourly["pm2_5"][idx]),
                "pm10": safe_float(hourly["pm10"][idx]),
                "european_aqi": safe_float(hourly["european_aqi"][idx]),
                "us_aqi": safe_float(hourly["us_aqi"][idx]),
                "nitrogen_dioxide": safe_float(hourly["nitrogen_dioxide"][idx]),
                "ozone": safe_float(hourly["ozone"][idx]),
                "carbon_monoxide": safe_float(hourly["carbon_monoxide"][idx]),
                "record_type": "hourly_observed",
                "ingested_at_utc": ingest_ts,
            }
        )

    return {
        "current": current_record,
        "observed_hourly": observed_records,
        "api_current_time_utc": current_ts,
    }


if __name__ == "__main__":
    cfg = load_config()
    log = get_logger("air_quality_api_smoke", cfg.log_file_path)
    sample = fetch_air_quality_data(11.0168, 76.9558, config=cfg, logger=log)
    normalized = normalize_air_quality_payload(sample, "Coimbatore", "India")
    print(
        json.dumps(
            {
                "city": "Coimbatore",
                "current": normalized["current"],
                "observed_hourly_count": len(normalized["observed_hourly"]),
            },
            indent=2,
        )
    )
