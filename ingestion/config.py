"""Central configuration loader for settings.yaml, thresholds.yaml, cities.csv, and env vars."""

from __future__ import annotations

import csv
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml
from dotenv import load_dotenv

ROOT_DIR = Path(__file__).resolve().parent.parent
load_dotenv(ROOT_DIR / ".env")


@dataclass(frozen=True)
class CityConfig:
    """Verified geographical definition of a monitored city."""

    city: str
    country: str
    region: str
    latitude: float
    longitude: float
    timezone: str
    population_tier: str = "metro"


@dataclass(frozen=True)
class PlatformConfig:
    """Resolved runtime configuration combining YAML configs and environment variables."""

    root_dir: Path
    weather_url: str
    air_quality_url: str
    timeout_seconds: float
    max_retries: int
    backoff_factor: float
    past_days: int
    forecast_days: int
    rate_limit_sleep_seconds: float
    bronze_dir: Path
    silver_dir: Path
    gold_dir: Path
    archive_dir: Path
    powerbi_dir: Path
    cities_csv_path: Path
    thresholds: dict[str, Any]
    database_url: str
    sqlite_fallback_path: Path
    schedule_interval_minutes: int
    log_file_path: Path
    api_key: str = ""
    cors_origins: tuple[str, ...] = ("http://localhost:8000", "http://127.0.0.1:8000")
    rate_limit_per_minute: int = 120


def _resolve_path(raw: str) -> Path:
    p = Path(raw)
    return p if p.is_absolute() else (ROOT_DIR / p)


def load_platform_config() -> PlatformConfig:
    """Load settings.yaml, thresholds.yaml, and environment overrides."""
    settings_path = _resolve_path(os.getenv("SETTINGS_YAML_PATH", "config/settings.yaml"))
    thresholds_path = _resolve_path(os.getenv("THRESHOLDS_YAML_PATH", "config/thresholds.yaml"))

    with settings_path.open("r", encoding="utf-8") as fh:
        settings = yaml.safe_load(fh) or {}
    with thresholds_path.open("r", encoding="utf-8") as fh:
        thresholds = yaml.safe_load(fh) or {}

    apis = settings.get("apis", {})
    storage = settings.get("storage", {})
    wh = settings.get("warehouse", {})
    orch = settings.get("orchestration", {})

    pg_host = os.getenv("POSTGRES_HOST", wh.get("postgres_host", "localhost"))
    pg_port = os.getenv("POSTGRES_PORT", str(wh.get("postgres_port", 5433)))
    pg_db = os.getenv("POSTGRES_DB", wh.get("postgres_db", "weather_intelligence"))
    pg_user = os.getenv("POSTGRES_USER", wh.get("postgres_user", "weather_app"))
    pg_pass = os.getenv("POSTGRES_PASSWORD", "change_me_local_dev_only")
    default_db_url = f"postgresql+psycopg2://{pg_user}:{pg_pass}@{pg_host}:{pg_port}/{pg_db}"

    return PlatformConfig(
        root_dir=ROOT_DIR,
        weather_url=os.getenv(
            "OPEN_METEO_WEATHER_URL", apis.get("weather_url", "https://api.open-meteo.com/v1/forecast")
        ),
        air_quality_url=os.getenv(
            "OPEN_METEO_AIR_QUALITY_URL",
            apis.get("air_quality_url", "https://air-quality-api.open-meteo.com/v1/air-quality"),
        ),
        timeout_seconds=float(os.getenv("REQUEST_TIMEOUT_SECONDS", apis.get("timeout_seconds", 15))),
        max_retries=int(os.getenv("MAX_RETRIES", apis.get("max_retries", 3))),
        backoff_factor=float(os.getenv("BACKOFF_FACTOR", apis.get("backoff_factor", 1.5))),
        past_days=int(os.getenv("PAST_DAYS", apis.get("past_days", 2))),
        forecast_days=int(os.getenv("FORECAST_DAYS", apis.get("forecast_days", 2))),
        rate_limit_sleep_seconds=float(apis.get("rate_limit_sleep_seconds", 0.15)),
        bronze_dir=_resolve_path(storage.get("bronze_dir", "storage/bronze")),
        silver_dir=_resolve_path(storage.get("silver_dir", "storage/silver")),
        gold_dir=_resolve_path(storage.get("gold_dir", "storage/gold")),
        archive_dir=_resolve_path(storage.get("archive_dir", "storage/archive")),
        powerbi_dir=_resolve_path(storage.get("powerbi_dir", "powerbi/datasets")),
        cities_csv_path=_resolve_path(os.getenv("CITIES_CSV_PATH", "config/cities.csv")),
        thresholds=thresholds,
        database_url=os.getenv("DATABASE_URL", default_db_url),
        sqlite_fallback_path=_resolve_path(
            os.getenv("SQLITE_DB_PATH", wh.get("sqlite_fallback_path", "db/weather_v2.db"))
        ),
        schedule_interval_minutes=int(os.getenv("INGEST_INTERVAL_MINUTES", orch.get("schedule_interval_minutes", 15))),
        log_file_path=_resolve_path(os.getenv("V2_LOG_FILE_PATH", "docs/platform_pipeline.log")),
        api_key=os.getenv("API_KEY", "").strip(),
        cors_origins=tuple(
            origin.strip()
            for origin in os.getenv("CORS_ORIGINS", "http://localhost:8000,http://127.0.0.1:8000").split(",")
            if origin.strip()
        ),
        rate_limit_per_minute=int(os.getenv("API_RATE_LIMIT_PER_MINUTE", "120")),
    )


def load_cities(csv_path: Path | None = None) -> list[CityConfig]:
    """Load and validate configured cities from CSV."""
    target = csv_path or load_platform_config().cities_csv_path
    if not target.exists():
        raise FileNotFoundError(f"Cities CSV not found: {target}")

    cities: list[CityConfig] = []
    with target.open("r", encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            city = (row.get("city") or "").strip()
            country = (row.get("country") or "").strip()
            if not city or not country:
                continue
            lat = float(row["latitude"])
            lon = float(row["longitude"])
            if not (-90.0 <= lat <= 90.0 and -180.0 <= lon <= 180.0):
                raise ValueError(f"Invalid coordinates for {city}: ({lat}, {lon})")
            cities.append(
                CityConfig(
                    city=city,
                    country=country,
                    region=(row.get("region") or "").strip(),
                    latitude=lat,
                    longitude=lon,
                    timezone=(row.get("timezone") or "GMT").strip(),
                    population_tier=(row.get("population_tier") or "metro").strip(),
                )
            )
    return cities
