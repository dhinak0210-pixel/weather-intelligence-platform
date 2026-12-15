"""Bronze Layer: immutable raw API JSON storage partitioned by source and UTC date."""

from __future__ import annotations

import json
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pandas as pd

from ingestion.config import CityConfig
from ingestion.connectors.open_meteo_connector import APIResponseEnvelope


def persist_bronze_envelope(
    bronze_dir: Path,
    run_id: str,
    city: CityConfig,
    envelope: APIResponseEnvelope,
) -> Path:
    """Write an immutable Bronze JSON payload partitioned by source and ingestion date."""
    ingest_dt = datetime.fromisoformat(envelope.ingested_at_utc.replace("Z", "+00:00"))
    date_part = ingest_dt.astimezone(UTC).strftime("%Y-%m-%d")
    city_slug = city.city.lower().replace(" ", "_")

    target_dir = bronze_dir / f"source={envelope.source_name}" / f"date={date_part}"
    target_dir.mkdir(parents=True, exist_ok=True)
    target_path = target_dir / f"{city_slug}_{run_id}_{envelope.request_id[:8]}.json"

    record: dict[str, Any] = {
        "run_id": run_id,
        "city": city.city,
        "country": city.country,
        "region": city.region,
        "latitude": city.latitude,
        "longitude": city.longitude,
        **asdict(envelope),
    }

    # Bronze records are immutable; refuse accidental overwrite of an identical path
    with target_path.open("x", encoding="utf-8") as fh:
        json.dump(record, fh, indent=2)

    return target_path


def append_bronze_manifest(
    bronze_dir: Path,
    manifest_rows: list[dict[str, Any]],
) -> Path:
    """Append provenance records to Bronze manifest Parquet table."""
    parquet_dir = bronze_dir / "parquet"
    parquet_dir.mkdir(parents=True, exist_ok=True)
    manifest_path = parquet_dir / "bronze_manifest.parquet"

    new_df = pd.DataFrame(manifest_rows)
    if manifest_path.exists() and not new_df.empty:
        existing = pd.read_parquet(manifest_path)
        combined = pd.concat([existing, new_df], ignore_index=True).drop_duplicates(subset=["request_id"])
    else:
        combined = new_df

    if not combined.empty:
        combined.to_parquet(manifest_path, index=False)
    return manifest_path
