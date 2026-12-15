"""End-to-end ingestion pipeline for weather and air quality observations."""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from pathlib import Path

import requests

from scripts.air_quality_api import fetch_air_quality_data, normalize_air_quality_payload
from scripts.common import APIError, AppConfig, get_logger, load_config, utc_now_iso
from scripts.database import (
    get_connection,
    init_db,
    insert_air_quality_readings,
    insert_weather_readings,
    load_cities_csv,
    record_ingestion_run,
    upsert_cities,
    upsert_forecast_records,
)
from scripts.weather_api import fetch_weather_data, normalize_weather_payload


@dataclass
class IngestionSummary:
    """Structured execution report for one ingestion run."""

    start_time_utc: str
    end_time_utc: str = ""
    successful_cities: list[str] = field(default_factory=list)
    failed_cities: list[dict[str, str]] = field(default_factory=list)
    weather_rows_inserted: int = 0
    air_quality_rows_inserted: int = 0
    forecast_rows_upserted: int = 0

    @property
    def total_rows_inserted(self) -> int:
        return self.weather_rows_inserted + self.air_quality_rows_inserted + self.forecast_rows_upserted

    @property
    def status(self) -> str:
        if not self.failed_cities and self.successful_cities:
            return "SUCCESS"
        if self.successful_cities and self.failed_cities:
            return "PARTIAL"
        return "FAILED"


def save_raw_snapshot(
    raw_dir: Path,
    city: str,
    weather_payload: dict,
    aq_payload: dict,
) -> None:
    """Persist latest raw JSON API snapshot per city for debugging and lineage."""
    raw_dir.mkdir(parents=True, exist_ok=True)
    slug = city.lower().replace(" ", "_")
    (raw_dir / f"{slug}_weather.json").write_text(json.dumps(weather_payload, indent=2), encoding="utf-8")
    (raw_dir / f"{slug}_air_quality.json").write_text(json.dumps(aq_payload, indent=2), encoding="utf-8")


def run_ingestion(
    *,
    config: AppConfig | None = None,
    session: requests.Session | None = None,
    save_raw: bool = True,
    logger: logging.Logger | None = None,
) -> IngestionSummary:
    """Ingest weather and air quality data for all configured cities into SQLite."""
    cfg = config or load_config()
    log = logger or get_logger("ingest", cfg.log_file_path)
    summary = IngestionSummary(start_time_utc=utc_now_iso())

    init_db(cfg.db_path)
    cities = load_cities_csv(cfg.cities_csv_path)
    if not cities:
        raise ValueError(f"No cities configured in {cfg.cities_csv_path}")

    with get_connection(cfg.db_path) as conn:
        city_id_map = upsert_cities(conn, cities)

    http_session = session or requests.Session()
    owns_session = session is None

    try:
        for city_cfg in cities:
            city_name = city_cfg["city"]
            country = city_cfg["country"]
            lat = city_cfg["latitude"]
            lon = city_cfg["longitude"]
            city_id = city_id_map[(city_name, country)]

            try:
                weather_raw = fetch_weather_data(lat, lon, config=cfg, session=http_session, logger=log)
                aq_raw = fetch_air_quality_data(lat, lon, config=cfg, session=http_session, logger=log)

                if save_raw:
                    save_raw_snapshot(cfg.raw_data_dir, city_name, weather_raw, aq_raw)

                weather_norm = normalize_weather_payload(weather_raw, city_name, country)
                aq_norm = normalize_air_quality_payload(aq_raw, city_name, country)

                weather_batch = [weather_norm["current"], *weather_norm["observed_hourly"]]
                aq_batch = [aq_norm["current"], *aq_norm["observed_hourly"]]
                forecast_batch = weather_norm["forecast_hourly"]

                with get_connection(cfg.db_path) as conn:
                    w_ins = insert_weather_readings(conn, city_id, weather_batch)
                    a_ins = insert_air_quality_readings(conn, city_id, aq_batch)
                    f_ins = upsert_forecast_records(conn, city_id, forecast_batch)

                summary.weather_rows_inserted += w_ins
                summary.air_quality_rows_inserted += a_ins
                summary.forecast_rows_upserted += f_ins
                summary.successful_cities.append(city_name)
                log.info(
                    "Ingested %s (%s): weather=+%d, air_quality=+%d, forecast=+%d",
                    city_name,
                    country,
                    w_ins,
                    a_ins,
                    f_ins,
                )
            except (APIError, KeyError, ValueError, requests.RequestException) as exc:
                log.error("City ingestion failed for %s (%s): %s", city_name, country, exc)
                summary.failed_cities.append({"city": city_name, "error": str(exc)})
    finally:
        if owns_session:
            http_session.close()

    summary.end_time_utc = utc_now_iso()
    notes = "" if not summary.failed_cities else "; ".join(f"{f['city']}: {f['error']}" for f in summary.failed_cities)
    with get_connection(cfg.db_path) as conn:
        record_ingestion_run(
            conn,
            start_time_utc=summary.start_time_utc,
            end_time_utc=summary.end_time_utc,
            successful_cities=len(summary.successful_cities),
            failed_cities=len(summary.failed_cities),
            rows_inserted=summary.total_rows_inserted,
            status=summary.status,
            notes=notes,
        )

    log.info(
        "Ingestion run finished (%s): %d/%d cities succeeded, %d total rows inserted.",
        summary.status,
        len(summary.successful_cities),
        len(cities),
        summary.total_rows_inserted,
    )
    return summary


if __name__ == "__main__":
    result = run_ingestion()
    print(
        f"Run status={result.status}, cities_ok={len(result.successful_cities)}, "
        f"cities_failed={len(result.failed_cities)}, rows_inserted={result.total_rows_inserted}"
    )
