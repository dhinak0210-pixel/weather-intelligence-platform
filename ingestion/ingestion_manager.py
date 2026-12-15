"""Ingestion Manager: orchestrates incremental extraction, Bronze archival, Silver & Gold builds."""

from __future__ import annotations

import logging
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path

import requests

from ingestion.config import CityConfig, PlatformConfig, load_cities, load_platform_config
from ingestion.connectors.open_meteo_connector import ConnectorError, OpenMeteoConnector, utc_now_iso
from ingestion.extractors.air_quality_extractor import extract_air_quality
from ingestion.extractors.weather_extractor import extract_weather
from monitoring.logging_config import get_platform_logger
from storage.bronze.bronze_store import append_bronze_manifest, persist_bronze_envelope
from storage.gold.gold_builder import build_gold_layer
from storage.silver.silver_processor import SilverBatchStats, process_bronze_files_to_silver


@dataclass
class PipelineRunResult:
    """Full execution summary with provenance, latency, and Medallion counts."""

    run_id: str
    started_at_utc: str
    completed_at_utc: str = ""
    duration_seconds: float = 0.0
    successful_cities: list[str] = field(default_factory=list)
    failed_cities: list[dict[str, str]] = field(default_factory=list)
    bronze_files: list[Path] = field(default_factory=list)
    silver_stats: SilverBatchStats | None = None
    gold_tables: dict[str, Path] = field(default_factory=dict)
    avg_api_latency_ms: float = 0.0

    @property
    def status(self) -> str:
        if not self.failed_cities and self.successful_cities:
            return "SUCCESS"
        if self.successful_cities and self.failed_cities:
            return "PARTIAL"
        return "FAILED"


def run_incremental_ingestion(
    *,
    cfg: PlatformConfig | None = None,
    cities: list[CityConfig] | None = None,
    session: requests.Session | None = None,
    logger: logging.Logger | None = None,
) -> PipelineRunResult:
    """Execute one incremental Medallion ingestion cycle (API -> Bronze -> Silver -> Gold)."""
    config = cfg or load_platform_config()
    log = logger or get_platform_logger("ingestion.manager", log_file=config.log_file_path)
    city_list = cities or load_cities(config.cities_csv_path)

    run_id = str(uuid.uuid4())[:12]
    t_start = time.perf_counter()
    result = PipelineRunResult(run_id=run_id, started_at_utc=utc_now_iso())

    connector = OpenMeteoConnector(
        session=session,
        timeout_seconds=config.timeout_seconds,
        max_retries=config.max_retries,
        backoff_factor=config.backoff_factor,
        logger=log,
    )

    manifest_rows: list[dict[str, object]] = []
    latencies: list[float] = []

    try:
        for idx, city in enumerate(city_list):
            try:
                w_env = extract_weather(connector, city, config)
                a_env = extract_air_quality(connector, city, config)

                w_path = persist_bronze_envelope(config.bronze_dir, run_id, city, w_env)
                a_path = persist_bronze_envelope(config.bronze_dir, run_id, city, a_env)
                result.bronze_files.extend([w_path, a_path])

                for env, rpath in ((w_env, w_path), (a_env, a_path)):
                    latencies.append(env.latency_ms)
                    manifest_rows.append(
                        {
                            "request_id": env.request_id,
                            "run_id": run_id,
                            "city": city.city,
                            "country": city.country,
                            "source_name": env.source_name,
                            "endpoint_url": env.endpoint_url,
                            "http_status": env.http_status,
                            "latency_ms": env.latency_ms,
                            "ingested_at_utc": env.ingested_at_utc,
                            "raw_file_path": str(rpath),
                        }
                    )

                result.successful_cities.append(city.city)
                log.info(
                    "run_id=%s | Extracted %s (%s) | weather_ms=%.1f | aq_ms=%.1f",
                    run_id,
                    city.city,
                    city.country,
                    w_env.latency_ms,
                    a_env.latency_ms,
                )
            except (ConnectorError, OSError, ValueError) as exc:
                log.error("run_id=%s | City failed: %s (%s) -> %s", run_id, city.city, city.country, exc)
                result.failed_cities.append({"city": city.city, "country": city.country, "error": str(exc)})

            if idx < len(city_list) - 1 and config.rate_limit_sleep_seconds > 0:
                time.sleep(config.rate_limit_sleep_seconds)
    finally:
        connector.close()

    if manifest_rows:
        append_bronze_manifest(config.bronze_dir, manifest_rows)

    if result.bronze_files:
        result.silver_stats = process_bronze_files_to_silver(result.bronze_files, config)
        result.gold_tables = build_gold_layer(config)

    result.completed_at_utc = utc_now_iso()
    result.duration_seconds = round(time.perf_counter() - t_start, 2)
    result.avg_api_latency_ms = round(sum(latencies) / len(latencies), 2) if latencies else 0.0

    log.info(
        "run_id=%s | Finished (%s) in %.2fs | ok=%d | failed=%d | avg_latency_ms=%.1f",
        run_id,
        result.status,
        result.duration_seconds,
        len(result.successful_cities),
        len(result.failed_cities),
        result.avg_api_latency_ms,
    )
    return result
