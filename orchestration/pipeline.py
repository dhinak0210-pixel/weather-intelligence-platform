"""Unified end-to-end Medallion + Warehouse + Analytics + Alerting + Power BI pipeline."""

from __future__ import annotations

import argparse
from datetime import UTC, datetime
from typing import Any

import pandas as pd

from analytics.anomaly_detection.detector import detect_environmental_anomalies
from analytics.evaluation.intelligence_engine import generate_environmental_insights
from analytics.forecasting.forecast_evaluator import evaluate_forecast_accuracy
from analytics.metrics.pollution_trends import compute_pollution_trends
from analytics.risk_scoring.risk_scorer import compute_environmental_risk_scores
from ingestion.config import PlatformConfig, load_platform_config
from ingestion.ingestion_manager import run_incremental_ingestion
from monitoring.alerts import evaluate_enterprise_alerts
from monitoring.data_quality import evaluate_data_quality
from monitoring.logging_config import get_platform_logger
from monitoring.pipeline_metrics import record_pipeline_metrics
from warehouse.warehouse_manager import WarehouseManager


def run_full_platform_pipeline(
    *,
    cfg: PlatformConfig | None = None,
    database_url: str | None = None,
    export_powerbi: bool = True,
) -> dict[str, Any]:
    """Execute one complete enterprise pipeline cycle end-to-end."""
    config = cfg or load_platform_config()
    log = get_platform_logger("orchestration.pipeline", log_file=config.log_file_path)

    # 1. Ingestion -> Bronze -> Silver -> Gold
    run_res = run_incremental_ingestion(cfg=config, logger=log)

    # 2. Warehouse load (PostgreSQL primary or SQLite fallback)
    wh = WarehouseManager(database_url=database_url, cfg=config, logger=log)
    if not wh.health_check():
        log.warning("Primary database unreachable; falling back to SQLite at %s", config.sqlite_fallback_path)
        wh = WarehouseManager(database_url=f"sqlite:///{config.sqlite_fallback_path}", cfg=config, logger=log)
    wh_counts = wh.load_gold_to_warehouse()

    # 3. Advanced Analytics (Risk, Trends, Anomalies, Forecast Accuracy, Intelligence)
    w_df = pd.read_parquet(config.silver_dir / "weather_observations.parquet")
    a_df = pd.read_parquet(config.silver_dir / "air_quality_observations.parquet")
    f_df = pd.read_parquet(config.silver_dir / "weather_forecasts.parquet")

    risk_df = compute_environmental_risk_scores(w_df, a_df, config)
    trends_df = compute_pollution_trends(a_df)
    anomalies_df = detect_environmental_anomalies(w_df, a_df, config)
    forecast_eval = evaluate_forecast_accuracy(f_df, w_df)

    # Persist Gold Risk & Anomaly Parquet tables + Warehouse tables
    risk_df.to_parquet(config.gold_dir / "environmental_risk_metrics.parquet", index=False)
    anomalies_df.to_parquet(config.gold_dir / "anomalies.parquet", index=False)
    trends_df.to_parquet(config.gold_dir / "pollution_trends.parquet", index=False)

    # Load Risk & Anomalies into warehouse
    dim_city = pd.read_parquet(config.gold_dir / "dim_city.parquet")[["city_id", "city", "country"]]
    date_key = int(datetime.now(UTC).strftime("%Y%m%d"))
    if not risk_df.empty:
        r_load = risk_df.merge(dim_city, on=["city", "country"], how="inner")
        r_load["date_key"] = date_key
        wh._upsert_dataframe(
            "fact_environmental_risk",
            r_load,
            ["city_id", "date_key"],
            update_cols=[
                "computed_at_utc",
                "us_aqi_score",
                "pm25_score",
                "pm10_score",
                "temperature_extreme_score",
                "rainfall_anomaly_score",
                "composite_risk_score",
                "risk_band",
                "explanation",
            ],
        )
    if not anomalies_df.empty:
        an_load = anomalies_df.merge(dim_city, on=["city", "country"], how="inner")
        wh._upsert_dataframe("fact_anomalies", an_load, ["city_id", "observation_time_utc", "metric"])

    # 4. Data Quality & Enterprise Alerts & Pipeline Telemetry
    dq_report = evaluate_data_quality(run_res, config, warehouse=wh)
    alert_stats = evaluate_enterprise_alerts(
        config,
        wh,
        run_result=run_res,
        dq_report=dq_report,
        anomalies_df=anomalies_df,
    )
    record_pipeline_metrics(run_res, dq_report, config, wh)

    # Export Gold alerts & insights
    alerts_df = wh.query_dataframe(
        "SELECT a.*, c.city, c.country, c.region "
        "FROM fact_environmental_alerts a "
        "INNER JOIN dim_city c ON a.city_id = c.city_id "
        "ORDER BY a.triggered_at_utc DESC"
    )
    alerts_df.to_parquet(config.gold_dir / "fact_environmental_alerts.parquet", index=False)

    insights = generate_environmental_insights(
        trends_df=trends_df,
        risk_df=risk_df,
        anomalies_df=anomalies_df,
        forecast_eval=forecast_eval,
        alerts_df=alerts_df,
    )

    # 5. Export Power BI CSV datasets
    exported_pbi: dict[str, str] = {}
    if export_powerbi:
        config.powerbi_dir.mkdir(parents=True, exist_ok=True)
        for parquet_file in config.gold_dir.glob("*.parquet"):
            csv_out = config.powerbi_dir / f"{parquet_file.stem}.csv"
            pd.read_parquet(parquet_file).to_csv(csv_out, index=False)
            exported_pbi[parquet_file.stem] = str(csv_out)

    log.info(
        "Enterprise pipeline finished | run_id=%s | dq=%.1f%% | alerts_active=%d | pbi_exports=%d",
        run_res.run_id,
        dq_report.overall_dq_score,
        alert_stats["active_total"],
        len(exported_pbi),
    )
    return {
        "run_id": run_res.run_id,
        "status": run_res.status,
        "warehouse_backend": "postgresql" if wh.is_postgres else "sqlite",
        "warehouse_counts": wh_counts,
        "dq_score": dq_report.overall_dq_score,
        "alerts": alert_stats,
        "insights": insights,
        "powerbi_exports": len(exported_pbi),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Run Enterprise Weather Intelligence Pipeline")
    parser.add_argument("--no-powerbi", action="store_true", help="Skip Power BI CSV export")
    args = parser.parse_args()
    summary = run_full_platform_pipeline(export_powerbi=not args.no_powerbi)
    print(summary)
