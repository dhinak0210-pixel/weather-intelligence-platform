"""Resilient Open-Meteo HTTP connector with request provenance, retries, and latency tracking."""

from __future__ import annotations

import logging
import time
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

import requests


class ConnectorError(RuntimeError):
    """Raised when an upstream API request fails after retries or returns an invalid envelope."""


@dataclass(frozen=True)
class APIResponseEnvelope:
    """Immutable capture of an HTTP API response plus provenance metadata."""

    request_id: str
    source_name: str
    endpoint_url: str
    params: dict[str, Any]
    http_status: int
    latency_ms: float
    ingested_at_utc: str
    payload: dict[str, Any]


def utc_now_iso() -> str:
    """Return current UTC timestamp in ISO-8601 Z format."""
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def normalize_utc_timestamp(ts: str) -> str:
    """Normalize an ISO timestamp (naive GMT or offset-aware) to YYYY-MM-DDTHH:MM:SSZ."""
    cleaned = ts.strip()
    if cleaned.endswith("Z"):
        cleaned = cleaned[:-1] + "+00:00"
    parsed = datetime.fromisoformat(cleaned)
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)
    else:
        parsed = parsed.astimezone(UTC)
    return parsed.strftime("%Y-%m-%dT%H:%M:%SZ")


class OpenMeteoConnector:
    """HTTP connector with exponential backoff, timeout control, and provenance capture."""

    RETRYABLE_CODES = {429, 500, 502, 503, 504}

    def __init__(
        self,
        *,
        session: requests.Session | None = None,
        timeout_seconds: float = 15.0,
        max_retries: int = 3,
        backoff_factor: float = 1.5,
        logger: logging.Logger | None = None,
    ) -> None:
        self._session = session or requests.Session()
        self._owns_session = session is None
        self.timeout_seconds = timeout_seconds
        self.max_retries = max_retries
        self.backoff_factor = backoff_factor
        self.logger = logger or logging.getLogger("ingestion.connector")

    def close(self) -> None:
        if self._owns_session:
            self._session.close()

    def fetch(self, source_name: str, url: str, params: dict[str, Any]) -> APIResponseEnvelope:
        """Execute GET request with bounded retries and return provenance-wrapped JSON."""
        request_id = str(uuid.uuid4())
        last_exc: Exception | None = None

        for attempt in range(1, self.max_retries + 1):
            t0 = time.perf_counter()
            try:
                resp = self._session.get(url, params=params, timeout=self.timeout_seconds)
                latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)

                if resp.status_code in self.RETRYABLE_CODES:
                    raise requests.HTTPError(
                        f"Retryable HTTP {resp.status_code} from {url}",
                        response=resp,
                    )
                resp.raise_for_status()

                payload = resp.json()
                if not isinstance(payload, dict):
                    raise ConnectorError(f"Expected dict payload from {url}, got {type(payload).__name__}")
                if payload.get("error"):
                    raise ConnectorError(f"Open-Meteo API error: {payload.get('reason', 'Unknown error')}")

                return APIResponseEnvelope(
                    request_id=request_id,
                    source_name=source_name,
                    endpoint_url=url,
                    params=dict(params),
                    http_status=resp.status_code,
                    latency_ms=latency_ms,
                    ingested_at_utc=utc_now_iso(),
                    payload=payload,
                )
            except (requests.Timeout, requests.ConnectionError, requests.HTTPError, ValueError) as exc:
                last_exc = exc
                if isinstance(exc, requests.HTTPError) and exc.response is not None:
                    if 400 <= exc.response.status_code < 500 and exc.response.status_code != 429:
                        self.logger.error(
                            "Non-retryable HTTP %s for %s (%s): %s",
                            exc.response.status_code,
                            source_name,
                            request_id,
                            exc,
                        )
                        raise ConnectorError(str(exc)) from exc

                self.logger.warning(
                    "Attempt %d/%d failed for %s (request_id=%s): %s",
                    attempt,
                    self.max_retries,
                    source_name,
                    request_id,
                    exc,
                )
                if attempt < self.max_retries:
                    time.sleep(self.backoff_factor * (2 ** (attempt - 1)))

        raise ConnectorError(f"Exhausted {self.max_retries} retries for {source_name}: {last_exc}") from last_exc
