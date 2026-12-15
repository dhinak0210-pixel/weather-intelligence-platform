"""Comprehensive Data Quality (DQ) validation and scoring framework."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from typing import Any

import pandas as pd
from sqlalchemy import text

from ingestion.config import PlatformConfig, load_cities
from ingestion.connectors.open_meteo_connector import utc_now_iso
from ingestion.ingestion_manager import PipelineRunResult
from ingestion.validators.schema_validator import check_value_ranges
from warehouse.warehouse_manager import WarehouseManager


@dataclass(frozen=True)
class DataQualityReport:
    """Structured DQ assessment across 5 core dimensions."""

    run_id: str
    checked_at_utc: str
    completeness_score: float
    uniqueness_score: float
    validity_score: float
    freshness_score: float
    referential_integrity_score: float
    overall_dq_score: float
    expected_records: int
    received_records: int
    rejected_records: int
    duplicate_records: int
    missing_fields_count: int
    details: dict[str, Any]


def evaluate_data_quality(
    run_result: PipelineRunResult,
    cfg: PlatformConfig,
    *,
    warehouse: WarehouseManager | None = None,
) -> DataQualityReport:
    """Evaluate Completeness, Uniqueness, Validity, Freshness, and Referential Integrity."""
    cities = load_cities(cfg.cities_csv_path)
    expected_cities = len(cities)
    city_set = {(c.city, c.country) for c in cities}

    w_path = cfg.silver_dir / "weather_observations.parquet"
    a_path = cfg.silver_dir / "air_quality_observations.parquet"
    rej_path = cfg.silver_dir / "rejected_records.parquet"

    w_df = pd.read_parquet(w_path) if w_path.exists() else pd.DataFrame()
    a_df = pd.read_parquet(a_path) if a_path.exists() else pd.DataFrame()
    rej_df = pd.read_parquet(rej_path) if rej_path.exists() else pd.DataFrame()

    # 1. Completeness (cities covered + non-null core fields)
    covered_cities = len(run_result.successful_cities)
    city_cov = (covered_cities / expected_cities) * 100.0 if expected_cities else 100.0
    missing_fields = 0
    total_core_cells = 0
    for df, cols in (
        (w_df, ["temperature_c", "relative_humidity_pct", "wind_speed_kmh"]),
        (a_df, ["pm2_5", "pm10", "us_aqi", "european_aqi"]),
    ):
        if not df.empty:
            for c in cols:
                if c in df.columns:
                    total_core_cells += len(df)
                    missing_fields += int(df[c].isna().sum())
    cell_comp = ((total_core_cells - missing_fields) / total_core_cells * 100.0) if total_core_cells else 0.0
    completeness_score = round((0.6 * city_cov) + (0.4 * cell_comp), 2)

    # 2. Uniqueness (no duplicate keys in Silver)
    dup_w = int(w_df.duplicated(subset=["city", "country", "observation_time_utc"]).sum()) if not w_df.empty else 0
    dup_a = int(a_df.duplicated(subset=["city", "country", "observation_time_utc"]).sum()) if not a_df.empty else 0
    total_rows = len(w_df) + len(a_df)
    total_dups = dup_w + dup_a
    uniqueness_score = round(((total_rows - total_dups) / total_rows * 100.0), 2) if total_rows else 0.0

    # 3. Validity (physical range checks on latest observations + rejected ratio)
    valid_ranges = cfg.thresholds.get("data_quality", {}).get("valid_ranges", {})
    invalid_count = 0
    for df in (w_df, a_df):
        if not df.empty:
            for rec in df.tail(50).to_dict(orient="records"):
                ok, _ = check_value_ranges(rec, valid_ranges)
                if not ok:
                    invalid_count += 1
    rej_run_count = int((rej_df["run_id"] == run_result.run_id).sum()) if not rej_df.empty and "run_id" in rej_df else 0
    validity_denom = max(total_rows + rej_run_count, 1)
    validity_score = round(max(0.0, 100.0 - ((invalid_count + rej_run_count) / validity_denom) * 100.0), 2)

    # 4. Freshness (latest observation age vs SLA)
    sla_min = float(cfg.thresholds.get("data_quality", {}).get("freshness_sla_minutes", 60))
    now_dt = datetime.now(UTC)
    max_obs_age_min = 9999.0
    if not w_df.empty:
        latest_obs = pd.to_datetime(w_df["observation_time_utc"], utc=True).max()
        max_obs_age_min = round((now_dt - latest_obs.to_pydatetime()).total_seconds() / 60.0, 2)
    freshness_score = 100.0 if max_obs_age_min <= sla_min else round(max(0.0, 100.0 - (max_obs_age_min - sla_min)), 2)

    # 5. Referential integrity (every Silver city exists in config/cities.csv)
    orphan_rows = 0
    for df in (w_df, a_df):
        if not df.empty:
            pairs = set(zip(df["city"], df["country"], strict=True))
            orphan_rows += len(pairs - city_set)
    referential_score = 100.0 if orphan_rows == 0 else round(max(0.0, 100.0 - orphan_rows * 10.0), 2)

    overall = round(
        (completeness_score + uniqueness_score + validity_score + freshness_score + referential_score) / 5.0,
        2,
    )

    report = DataQualityReport(
        run_id=run_result.run_id,
        checked_at_utc=utc_now_iso(),
        completeness_score=completeness_score,
        uniqueness_score=uniqueness_score,
        validity_score=validity_score,
        freshness_score=freshness_score,
        referential_integrity_score=referential_score,
        overall_dq_score=overall,
        expected_records=expected_cities * 2,
        received_records=len(run_result.bronze_files),
        rejected_records=rej_run_count,
        duplicate_records=run_result.silver_stats.duplicates_removed if run_result.silver_stats else 0,
        missing_fields_count=missing_fields,
        details={
            "covered_cities": covered_cities,
            "expected_cities": expected_cities,
            "failed_cities": run_result.failed_cities,
            "max_observation_age_minutes": max_obs_age_min,
            "silver_weather_rows": len(w_df),
            "silver_aq_rows": len(a_df),
        },
    )

    # Export Gold DQ dashboard dataset
    cfg.gold_dir.mkdir(parents=True, exist_ok=True)
    dq_parquet = cfg.gold_dir / "data_quality_metrics.parquet"
    dq_row = {k: v for k, v in asdict(report).items() if k != "details"}
    dq_row["details_json"] = json.dumps(report.details)
    new_dq_df = pd.DataFrame([dq_row])
    if dq_parquet.exists():
        new_dq_df = pd.concat([pd.read_parquet(dq_parquet), new_dq_df], ignore_index=True).drop_duplicates(
            subset=["run_id"]
        )
    new_dq_df.to_parquet(dq_parquet, index=False)

    if warehouse is not None and warehouse.health_check():
        with warehouse.engine.begin() as conn:
            conn.execute(
                text(
                    "INSERT INTO data_quality_reports ("
                    "run_id, checked_at_utc, completeness_score, uniqueness_score, "
                    "validity_score, freshness_score, referential_integrity_score, "
                    "overall_dq_score, expected_records, received_records, "
                    "rejected_records, duplicate_records, missing_fields_count, details_json"
                    ") VALUES ("
                    ":run_id, :checked_at_utc, :completeness_score, :uniqueness_score, "
                    ":validity_score, :freshness_score, :referential_integrity_score, "
                    ":overall_dq_score, :expected_records, :received_records, "
                    ":rejected_records, :duplicate_records, :missing_fields_count, :details_json"
                    ")"
                ),
                dq_row,
            )

    return report
