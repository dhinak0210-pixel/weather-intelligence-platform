"""Pipeline execution metrics and operational reporting."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pandas as pd
from sqlalchemy import text

from ingestion.config import PlatformConfig
from ingestion.ingestion_manager import PipelineRunResult
from monitoring.data_quality import DataQualityReport
from warehouse.warehouse_manager import WarehouseManager


def record_pipeline_metrics(
    run_result: PipelineRunResult,
    dq_report: DataQualityReport,
    cfg: PlatformConfig,
    warehouse: WarehouseManager,
) -> Path:
    """Persist run telemetry into ops.pipeline_runs and export JSON/Parquet execution summary."""
    records_processed = 0
    if run_result.silver_stats:
        records_processed = (
            run_result.silver_stats.weather_rows_total
            + run_result.silver_stats.aq_rows_total
            + run_result.silver_stats.forecast_rows_total
        )
    records_rejected = run_result.silver_stats.rejected_rows_added if run_result.silver_stats else 0

    payload: dict[str, Any] = {
        "run_id": run_result.run_id,
        "started_at_utc": run_result.started_at_utc,
        "completed_at_utc": run_result.completed_at_utc,
        "duration_seconds": run_result.duration_seconds,
        "status": run_result.status,
        "successful_cities": len(run_result.successful_cities),
        "failed_cities": len(run_result.failed_cities),
        "records_processed": records_processed,
        "records_rejected": records_rejected,
        "avg_api_latency_ms": run_result.avg_api_latency_ms,
        "overall_dq_score": dq_report.overall_dq_score,
        "notes": json.dumps(run_result.failed_cities) if run_result.failed_cities else "",
    }

    if warehouse.health_check():
        with warehouse.engine.begin() as conn:
            conn.execute(
                text(
                    "INSERT INTO pipeline_runs ("
                    "run_id, started_at_utc, completed_at_utc, duration_seconds, "
                    "status, successful_cities, failed_cities, records_processed, "
                    "records_rejected, avg_api_latency_ms, notes"
                    ") VALUES ("
                    ":run_id, :started_at_utc, :completed_at_utc, :duration_seconds, "
                    ":status, :successful_cities, :failed_cities, :records_processed, "
                    ":records_rejected, :avg_api_latency_ms, :notes"
                    ") ON CONFLICT (run_id) DO NOTHING"
                ),
                {k: v for k, v in payload.items() if k != "overall_dq_score"},
            )

    summary_path = cfg.gold_dir / "pipeline_execution_history.parquet"
    df_new = pd.DataFrame([payload])
    if summary_path.exists():
        df_new = pd.concat([pd.read_parquet(summary_path), df_new], ignore_index=True).drop_duplicates(
            subset=["run_id"]
        )
    df_new.to_parquet(summary_path, index=False)

    latest_json = cfg.gold_dir / "latest_pipeline_health.json"
    latest_json.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return latest_json
