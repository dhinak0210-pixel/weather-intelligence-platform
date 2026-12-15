"""Historical backfill utility supporting date-bounded Open-Meteo recovery."""

from __future__ import annotations

import argparse
import uuid

from ingestion.config import CityConfig, PlatformConfig, load_cities, load_platform_config
from ingestion.connectors.open_meteo_connector import ConnectorError, OpenMeteoConnector, utc_now_iso
from ingestion.extractors.air_quality_extractor import extract_air_quality
from ingestion.extractors.weather_extractor import extract_weather
from ingestion.ingestion_manager import PipelineRunResult
from monitoring.logging_config import get_platform_logger
from storage.bronze.bronze_store import append_bronze_manifest, persist_bronze_envelope
from storage.gold.gold_builder import build_gold_layer
from storage.silver.silver_processor import process_bronze_files_to_silver


def run_backfill(
    start_date: str,
    end_date: str,
    *,
    city_filter: str | None = None,
    cfg: PlatformConfig | None = None,
) -> PipelineRunResult:
    """Backfill historical weather and air quality observations for [start_date, end_date]."""
    config = cfg or load_platform_config()
    log = get_platform_logger("ingestion.backfill", log_file=config.log_file_path)
    cities: list[CityConfig] = load_cities(config.cities_csv_path)
    if city_filter:
        cities = [c for c in cities if c.city.lower() == city_filter.lower()]
        if not cities:
            raise ValueError(f"City '{city_filter}' not found in {config.cities_csv_path}")

    run_id = f"backfill-{str(uuid.uuid4())[:8]}"
    result = PipelineRunResult(run_id=run_id, started_at_utc=utc_now_iso())
    connector = OpenMeteoConnector(
        timeout_seconds=config.timeout_seconds,
        max_retries=config.max_retries,
        backoff_factor=config.backoff_factor,
        logger=log,
    )
    manifest_rows = []
    try:
        for city in cities:
            try:
                w_env = extract_weather(connector, city, config, start_date=start_date, end_date=end_date)
                a_env = extract_air_quality(connector, city, config, start_date=start_date, end_date=end_date)
                w_path = persist_bronze_envelope(config.bronze_dir, run_id, city, w_env)
                a_path = persist_bronze_envelope(config.bronze_dir, run_id, city, a_env)
                result.bronze_files.extend([w_path, a_path])
                for env, rpath in ((w_env, w_path), (a_env, a_path)):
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
            except (ConnectorError, OSError, ValueError) as exc:
                log.error("Backfill failed for %s: %s", city.city, exc)
                result.failed_cities.append({"city": city.city, "country": city.country, "error": str(exc)})
    finally:
        connector.close()

    if manifest_rows:
        append_bronze_manifest(config.bronze_dir, manifest_rows)
    if result.bronze_files:
        result.silver_stats = process_bronze_files_to_silver(result.bronze_files, config)
        result.gold_tables = build_gold_layer(config)

    result.completed_at_utc = utc_now_iso()
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Historical Weather & Air Quality Backfill")
    parser.add_argument("--start-date", required=True, help="YYYY-MM-DD")
    parser.add_argument("--end-date", required=True, help="YYYY-MM-DD")
    parser.add_argument("--city", default=None, help="Optional single city name")
    args = parser.parse_args()
    res = run_backfill(args.start_date, args.end_date, city_filter=args.city)
    print(f"Backfill {res.status}: ok={len(res.successful_cities)}, silver={res.silver_stats}")
