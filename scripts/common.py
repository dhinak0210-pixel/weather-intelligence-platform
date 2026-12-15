"""Shared configuration, logging, timestamp normalization, and HTTP client helpers."""

from __future__ import annotations

import logging
import os
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import requests
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

DEFAULT_WEATHER_URL = "https://api.open-meteo.com/v1/forecast"
DEFAULT_AIR_QUALITY_URL = "https://air-quality-api.open-meteo.com/v1/air-quality"
DEFAULT_DB_PATH = BASE_DIR / "db" / "weather.db"
DEFAULT_CITIES_CSV = BASE_DIR / "data" / "cities.csv"
DEFAULT_POWERBI_DIR = BASE_DIR / "data" / "processed" / "powerbi"
DEFAULT_RAW_DIR = BASE_DIR / "data" / "raw"
DEFAULT_LOG_FILE = BASE_DIR / "docs" / "ingest_log.txt"


class APIError(RuntimeError):
    """Raised when an upstream API request fails validation or exhausts retries."""


@dataclass(frozen=True)
class AppConfig:
    """Central runtime configuration loaded from environment variables."""

    weather_url: str
    air_quality_url: str
    db_path: Path
    cities_csv_path: Path
    powerbi_export_dir: Path
    raw_data_dir: Path
    log_file_path: Path
    request_timeout: float
    max_retries: int
    backoff_factor: float
    past_days: int
    forecast_days: int
    ingest_interval_minutes: int


def load_config() -> AppConfig:
    """Load runtime configuration with safe defaults."""
    return AppConfig(
        weather_url=os.getenv("OPEN_METEO_WEATHER_URL", DEFAULT_WEATHER_URL),
        air_quality_url=os.getenv("OPEN_METEO_AIR_QUALITY_URL", DEFAULT_AIR_QUALITY_URL),
        db_path=Path(os.getenv("DB_PATH", str(DEFAULT_DB_PATH))),
        cities_csv_path=Path(os.getenv("CITIES_CSV_PATH", str(DEFAULT_CITIES_CSV))),
        powerbi_export_dir=Path(os.getenv("POWERBI_EXPORT_DIR", str(DEFAULT_POWERBI_DIR))),
        raw_data_dir=Path(os.getenv("RAW_DATA_DIR", str(DEFAULT_RAW_DIR))),
        log_file_path=Path(os.getenv("LOG_FILE_PATH", str(DEFAULT_LOG_FILE))),
        request_timeout=float(os.getenv("REQUEST_TIMEOUT_SECONDS", "15")),
        max_retries=int(os.getenv("MAX_RETRIES", "3")),
        backoff_factor=float(os.getenv("BACKOFF_FACTOR", "1.5")),
        past_days=int(os.getenv("PAST_DAYS", "2")),
        forecast_days=int(os.getenv("FORECAST_DAYS", "2")),
        ingest_interval_minutes=int(os.getenv("INGEST_INTERVAL_MINUTES", "15")),
    )


def get_logger(name: str, log_file: Path | None = None) -> logging.Logger:
    """Create or retrieve a configured logger writing to stdout and docs/ingest_log.txt."""
    logger = logging.getLogger(name)
    target_log = Path(log_file or load_config().log_file_path).resolve()
    target_log.parent.mkdir(parents=True, exist_ok=True)

    formatter = logging.Formatter(
        "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
        datefmt="%Y-%m-%dT%H:%M:%SZ",
    )
    formatter.converter = time.gmtime

    if not logger.handlers:
        logger.setLevel(logging.INFO)
        stream_handler = logging.StreamHandler()
        stream_handler.setFormatter(formatter)
        logger.addHandler(stream_handler)
        logger.propagate = False

    # Ensure FileHandler targets the requested log_file path
    existing_file_handlers = [h for h in logger.handlers if isinstance(h, logging.FileHandler)]
    if not existing_file_handlers or Path(existing_file_handlers[0].baseFilename).resolve() != target_log:
        for old_handler in existing_file_handlers:
            logger.removeHandler(old_handler)
            old_handler.close()
        file_handler = logging.FileHandler(target_log, encoding="utf-8")
        file_handler.setFormatter(formatter)
        logger.addHandler(file_handler)

    return logger


def utc_now_iso() -> str:
    """Return current UTC timestamp formatted as ISO-8601 with Z suffix."""
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def normalize_utc_timestamp(ts: str) -> str:
    """Normalize an Open-Meteo GMT/UTC timestamp string to YYYY-MM-DDTHH:MM:SSZ."""
    cleaned = ts.strip()
    if cleaned.endswith("Z"):
        cleaned = cleaned[:-1] + "+00:00"
    parsed = datetime.fromisoformat(cleaned)
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)
    else:
        parsed = parsed.astimezone(UTC)
    return parsed.strftime("%Y-%m-%dT%H:%M:%SZ")


def safe_float(value: Any) -> float | None:
    """Convert numeric API value to float or return None if missing/invalid."""
    if value is None:
        return None
    try:
        num = float(value)
    except (TypeError, ValueError):
        return None
    if num != num:  # NaN guard
        return None
    return num


def safe_int(value: Any) -> int | None:
    """Convert numeric API value to int or return None if missing/invalid."""
    num = safe_float(value)
    if num is None:
        return None
    return int(round(num))


def fetch_json_with_retries(
    url: str,
    params: dict[str, Any],
    *,
    session: requests.Session | None = None,
    timeout: float = 15.0,
    max_retries: int = 3,
    backoff_factor: float = 1.5,
    logger: logging.Logger | None = None,
) -> dict[str, Any]:
    """Execute HTTP GET with retry/backoff and validate JSON payload."""
    log = logger or get_logger("api_client")
    client = session or requests.Session()
    retryable_status = {429, 500, 502, 503, 504}
    last_error: Exception | None = None

    for attempt in range(1, max_retries + 1):
        try:
            response = client.get(url, params=params, timeout=timeout)
            if response.status_code in retryable_status:
                raise requests.HTTPError(
                    f"Retryable HTTP {response.status_code} from {url}",
                    response=response,
                )
            response.raise_for_status()
            payload = response.json()
            if not isinstance(payload, dict):
                raise APIError(f"Expected JSON object from {url}, got {type(payload).__name__}")
            if payload.get("error"):
                reason = payload.get("reason", "Unknown API error")
                raise APIError(f"Open-Meteo returned API error: {reason}")
            return payload
        except (requests.Timeout, requests.ConnectionError, requests.HTTPError, ValueError) as exc:
            last_error = exc
            # Non-retryable 4xx (other than 429) should fail immediately.
            if isinstance(exc, requests.HTTPError) and exc.response is not None:
                if 400 <= exc.response.status_code < 500 and exc.response.status_code != 429:
                    log.error("Non-retryable HTTP %s for %s: %s", exc.response.status_code, url, exc)
                    raise APIError(str(exc)) from exc

            log.warning(
                "API attempt %d/%d failed for %s (%s): %s",
                attempt,
                max_retries,
                url,
                params.get("latitude"),
                exc,
            )
            if attempt < max_retries:
                sleep_seconds = backoff_factor * (2 ** (attempt - 1))
                time.sleep(sleep_seconds)
        except APIError as exc:
            log.error("API payload error for %s: %s", url, exc)
            raise

    log.error("Exhausted %d retries for %s: %s", max_retries, url, last_error)
    raise APIError(f"Failed to fetch {url} after {max_retries} attempts: {last_error}") from last_error


def validate_series_payload(
    payload: dict[str, Any],
    required_hourly_vars: tuple[str, ...],
    required_current_vars: tuple[str, ...],
) -> None:
    """Validate Open-Meteo response structure for current and hourly series."""
    current = payload.get("current")
    if not isinstance(current, dict) or "time" not in current:
        raise APIError("Missing or invalid 'current' block with 'time' field in API response")

    for var in required_current_vars:
        if var not in current:
            raise APIError(f"Missing expected current variable '{var}' in API response")

    hourly = payload.get("hourly")
    if not isinstance(hourly, dict) or not isinstance(hourly.get("time"), list):
        raise APIError("Missing or invalid 'hourly.time' list in API response")

    n_times = len(hourly["time"])
    if n_times == 0:
        raise APIError("API returned empty 'hourly.time' array")

    for var in required_hourly_vars:
        series = hourly.get(var)
        if not isinstance(series, list) or len(series) != n_times:
            raise APIError(
                f"Hourly variable '{var}' missing or length mismatch "
                f"(expected {n_times}, got {len(series) if isinstance(series, list) else type(series).__name__})"
            )
