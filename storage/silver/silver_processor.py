"""Silver Layer: normalized, coordinate-validated, deduplicated Parquet datasets."""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

import pandas as pd

from ingestion.config import PlatformConfig
from ingestion.connectors.open_meteo_connector import normalize_utc_timestamp, utc_now_iso
from ingestion.extractors.air_quality_extractor import AIR_QUALITY_VARIABLES
from ingestion.extractors.weather_extractor import WEATHER_VARIABLES
from ingestion.validators.schema_validator import (
    SchemaValidationError,
    check_value_ranges,
    safe_float,
    safe_int,
    validate_open_meteo_envelope,
)


@dataclass(frozen=True)
class SilverBatchStats:
    """Summary of Silver layer transformation and deduplication."""

    weather_rows_total: int
    aq_rows_total: int
    forecast_rows_total: int
    rejected_rows_added: int
    duplicates_removed: int


def _merge_incremental_parquet(
    path: Path,
    new_df: pd.DataFrame,
    dedup_keys: list[str],
    sort_cols: list[str],
    *,
    prefer_last: bool = False,
) -> tuple[int, int]:
    """Merge new Silver records idempotently with existing Parquet dataset."""
    path.parent.mkdir(parents=True, exist_ok=True)
    if new_df.empty and path.exists():
        existing = pd.read_parquet(path)
        return len(existing), 0
    if new_df.empty:
        return 0, 0

    if path.exists():
        existing = pd.read_parquet(path)
        combined = pd.concat([existing, new_df], ignore_index=True)
    else:
        combined = new_df.copy()

    before = len(combined)
    keep_mode = "last" if prefer_last else "first"
    # Sort so deterministic deduplication keeps preferred record (e.g. 'current' over 'hourly' or latest ingest)
    combined = combined.sort_values(sort_cols, kind="mergesort")
    combined = combined.drop_duplicates(subset=dedup_keys, keep=keep_mode).reset_index(drop=True)
    dups_removed = before - len(combined)
    combined.to_parquet(path, index=False)
    return len(combined), dups_removed


def _load_weather_from_envelope(
    envelope_doc: dict[str, Any],
    valid_ranges: dict[str, list[float]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    payload = envelope_doc["payload"]
    has_current = "current" in payload
    validate_open_meteo_envelope(
        payload,
        WEATHER_VARIABLES,
        require_current=has_current,
    )

    city = envelope_doc["city"]
    country = envelope_doc["country"]
    region = envelope_doc.get("region", "")
    request_id = envelope_doc["request_id"]
    run_id = envelope_doc["run_id"]
    ingested_at = envelope_doc["ingested_at_utc"]

    observed: list[dict[str, Any]] = []
    forecasts: list[dict[str, Any]] = []
    rejected: list[dict[str, Any]] = []

    current_ts: str | None = None
    if has_current:
        cur = payload["current"]
        current_ts = normalize_utc_timestamp(cur["time"])
        cur_row = {
            "city": city,
            "country": country,
            "region": region,
            "observation_time_utc": current_ts,
            "temperature_c": safe_float(cur.get("temperature_2m")),
            "apparent_temperature_c": safe_float(cur.get("apparent_temperature")),
            "relative_humidity_pct": safe_float(cur.get("relative_humidity_2m")),
            "precipitation_mm": safe_float(cur.get("precipitation")),
            "rain_mm": safe_float(cur.get("rain")),
            "wind_speed_kmh": safe_float(cur.get("wind_speed_10m")),
            "wind_direction_deg": safe_float(cur.get("wind_direction_10m")),
            "weather_code": safe_int(cur.get("weather_code")),
            "record_type": "current",
            "source_request_id": request_id,
            "run_id": run_id,
            "ingested_at_utc": ingested_at,
            "transformed_at_utc": utc_now_iso(),
        }
        ok, violations = check_value_ranges(cur_row, valid_ranges)
        if ok:
            observed.append(cur_row)
        else:
            rejected.append(
                {
                    "source": "weather",
                    "city": city,
                    "timestamp_utc": current_ts,
                    "reason": "; ".join(violations),
                    "run_id": run_id,
                }
            )

    hourly = payload["hourly"]
    times = hourly["time"]
    gen_ts = current_ts or ingested_at
    gen_dt = datetime.fromisoformat(gen_ts.replace("Z", "+00:00"))

    for idx, raw_ts in enumerate(times):
        obs_ts = normalize_utc_timestamp(raw_ts)
        base = {
            "city": city,
            "country": country,
            "region": region,
            "temperature_c": safe_float(hourly["temperature_2m"][idx]),
            "apparent_temperature_c": safe_float(hourly["apparent_temperature"][idx]),
            "relative_humidity_pct": safe_float(hourly["relative_humidity_2m"][idx]),
            "precipitation_mm": safe_float(hourly["precipitation"][idx]),
            "rain_mm": safe_float(hourly["rain"][idx]),
            "wind_speed_kmh": safe_float(hourly["wind_speed_10m"][idx]),
            "wind_direction_deg": safe_float(hourly["wind_direction_10m"][idx]),
            "weather_code": safe_int(hourly["weather_code"][idx]),
            "source_request_id": request_id,
            "run_id": run_id,
            "ingested_at_utc": ingested_at,
            "transformed_at_utc": utc_now_iso(),
        }
        ok, violations = check_value_ranges(base, valid_ranges)
        if not ok:
            rejected.append(
                {
                    "source": "weather_hourly",
                    "city": city,
                    "timestamp_utc": obs_ts,
                    "reason": "; ".join(violations),
                    "run_id": run_id,
                }
            )
            continue

        if current_ts is None or obs_ts <= current_ts:
            rec_type = "hourly_observed" if current_ts is not None else "historical_backfill"
            observed.append({**base, "observation_time_utc": obs_ts, "record_type": rec_type})
        else:
            target_dt = datetime.fromisoformat(obs_ts.replace("Z", "+00:00"))
            lead_hours = int(round((target_dt - gen_dt).total_seconds() / 3600.0))
            forecasts.append(
                {
                    "city": city,
                    "country": country,
                    "region": region,
                    "forecast_target_time_utc": obs_ts,
                    "forecast_generated_at_utc": gen_ts,
                    "forecast_lead_time_hours": lead_hours,
                    "temperature_c": base["temperature_c"],
                    "apparent_temperature_c": base["apparent_temperature_c"],
                    "relative_humidity_pct": base["relative_humidity_pct"],
                    "precipitation_mm": base["precipitation_mm"],
                    "rain_mm": base["rain_mm"],
                    "wind_speed_kmh": base["wind_speed_kmh"],
                    "wind_direction_deg": base["wind_direction_deg"],
                    "weather_code": base["weather_code"],
                    "source_request_id": request_id,
                    "run_id": run_id,
                    "ingested_at_utc": ingested_at,
                }
            )

    return observed, forecasts, rejected


def _load_aq_from_envelope(
    envelope_doc: dict[str, Any],
    valid_ranges: dict[str, list[float]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    payload = envelope_doc["payload"]
    has_current = "current" in payload
    validate_open_meteo_envelope(
        payload,
        AIR_QUALITY_VARIABLES,
        require_current=has_current,
        optional_vars=("sulphur_dioxide",),
    )

    city = envelope_doc["city"]
    country = envelope_doc["country"]
    region = envelope_doc.get("region", "")
    request_id = envelope_doc["request_id"]
    run_id = envelope_doc["run_id"]
    ingested_at = envelope_doc["ingested_at_utc"]

    observed: list[dict[str, Any]] = []
    rejected: list[dict[str, Any]] = []
    current_ts: str | None = None

    if has_current:
        cur = payload["current"]
        current_ts = normalize_utc_timestamp(cur["time"])
        cur_row = {
            "city": city,
            "country": country,
            "region": region,
            "observation_time_utc": current_ts,
            "pm2_5": safe_float(cur.get("pm2_5")),
            "pm10": safe_float(cur.get("pm10")),
            "european_aqi": safe_float(cur.get("european_aqi")),
            "us_aqi": safe_float(cur.get("us_aqi")),
            "nitrogen_dioxide": safe_float(cur.get("nitrogen_dioxide")),
            "ozone": safe_float(cur.get("ozone")),
            "carbon_monoxide": safe_float(cur.get("carbon_monoxide")),
            "sulphur_dioxide": safe_float(cur.get("sulphur_dioxide")),
            "record_type": "current",
            "source_request_id": request_id,
            "run_id": run_id,
            "ingested_at_utc": ingested_at,
            "transformed_at_utc": utc_now_iso(),
        }
        ok, violations = check_value_ranges(cur_row, valid_ranges)
        if ok:
            observed.append(cur_row)
        else:
            rejected.append(
                {
                    "source": "air_quality",
                    "city": city,
                    "timestamp_utc": current_ts,
                    "reason": "; ".join(violations),
                    "run_id": run_id,
                }
            )

    hourly = payload["hourly"]
    times = hourly["time"]
    so2_series = hourly.get("sulphur_dioxide")

    for idx, raw_ts in enumerate(times):
        obs_ts = normalize_utc_timestamp(raw_ts)
        if current_ts is not None and obs_ts > current_ts:
            continue
        row = {
            "city": city,
            "country": country,
            "region": region,
            "observation_time_utc": obs_ts,
            "pm2_5": safe_float(hourly["pm2_5"][idx]),
            "pm10": safe_float(hourly["pm10"][idx]),
            "european_aqi": safe_float(hourly["european_aqi"][idx]),
            "us_aqi": safe_float(hourly["us_aqi"][idx]),
            "nitrogen_dioxide": safe_float(hourly["nitrogen_dioxide"][idx]),
            "ozone": safe_float(hourly["ozone"][idx]),
            "carbon_monoxide": safe_float(hourly["carbon_monoxide"][idx]),
            "sulphur_dioxide": safe_float(so2_series[idx]) if isinstance(so2_series, list) else None,
            "record_type": "hourly_observed" if current_ts is not None else "historical_backfill",
            "source_request_id": request_id,
            "run_id": run_id,
            "ingested_at_utc": ingested_at,
            "transformed_at_utc": utc_now_iso(),
        }
        ok, violations = check_value_ranges(row, valid_ranges)
        if ok:
            observed.append(row)
        else:
            rejected.append(
                {
                    "source": "air_quality_hourly",
                    "city": city,
                    "timestamp_utc": obs_ts,
                    "reason": "; ".join(violations),
                    "run_id": run_id,
                }
            )

    return observed, rejected


def process_bronze_files_to_silver(
    bronze_paths: list[Path],
    cfg: PlatformConfig,
) -> SilverBatchStats:
    """Transform a batch of Bronze JSON envelopes into Silver Parquet datasets."""
    valid_ranges = cfg.thresholds.get("data_quality", {}).get("valid_ranges", {})

    weather_rows: list[dict[str, Any]] = []
    aq_rows: list[dict[str, Any]] = []
    forecast_rows: list[dict[str, Any]] = []
    rejected_rows: list[dict[str, Any]] = []

    for bpath in bronze_paths:
        doc = json.loads(bpath.read_text(encoding="utf-8"))
        src = doc.get("source_name", "")
        try:
            if src == "open_meteo_weather":
                obs, fcast, rej = _load_weather_from_envelope(doc, valid_ranges)
                weather_rows.extend(obs)
                forecast_rows.extend(fcast)
                rejected_rows.extend(rej)
            elif src == "open_meteo_air_quality":
                obs, rej = _load_aq_from_envelope(doc, valid_ranges)
                aq_rows.extend(obs)
                rejected_rows.extend(rej)
        except (SchemaValidationError, KeyError, ValueError) as exc:
            rejected_rows.append(
                {
                    "source": src,
                    "city": doc.get("city", "unknown"),
                    "timestamp_utc": doc.get("ingested_at_utc", utc_now_iso()),
                    "reason": str(exc),
                    "run_id": doc.get("run_id", ""),
                }
            )

    w_total, w_dups = _merge_incremental_parquet(
        cfg.silver_dir / "weather_observations.parquet",
        pd.DataFrame(weather_rows),
        dedup_keys=["city", "country", "observation_time_utc"],
        sort_cols=["city", "country", "observation_time_utc", "record_type"],
        prefer_last=False,
    )
    a_total, a_dups = _merge_incremental_parquet(
        cfg.silver_dir / "air_quality_observations.parquet",
        pd.DataFrame(aq_rows),
        dedup_keys=["city", "country", "observation_time_utc"],
        sort_cols=["city", "country", "observation_time_utc", "record_type"],
        prefer_last=False,
    )
    f_total, f_dups = _merge_incremental_parquet(
        cfg.silver_dir / "weather_forecasts.parquet",
        pd.DataFrame(forecast_rows),
        dedup_keys=["city", "country", "forecast_target_time_utc", "forecast_generated_at_utc"],
        sort_cols=["city", "country", "forecast_target_time_utc", "forecast_generated_at_utc"],
        prefer_last=True,
    )

    if rejected_rows:
        rej_path = cfg.silver_dir / "rejected_records.parquet"
        rej_df = pd.DataFrame(rejected_rows)
        if rej_path.exists():
            rej_df = pd.concat([pd.read_parquet(rej_path), rej_df], ignore_index=True)
        rej_df.to_parquet(rej_path, index=False)

    return SilverBatchStats(
        weather_rows_total=w_total,
        aq_rows_total=a_total,
        forecast_rows_total=f_total,
        rejected_rows_added=len(rejected_rows),
        duplicates_removed=w_dups + a_dups + f_dups,
    )
