"""Air quality extractor for Open-Meteo /v1/air-quality."""

from __future__ import annotations

from ingestion.config import CityConfig, PlatformConfig
from ingestion.connectors.open_meteo_connector import APIResponseEnvelope, OpenMeteoConnector

AIR_QUALITY_VARIABLES: tuple[str, ...] = (
    "pm2_5",
    "pm10",
    "european_aqi",
    "us_aqi",
    "nitrogen_dioxide",
    "ozone",
    "carbon_monoxide",
    "sulphur_dioxide",
)


def extract_air_quality(
    connector: OpenMeteoConnector,
    city: CityConfig,
    cfg: PlatformConfig,
    *,
    past_days: int | None = None,
    forecast_days: int | None = None,
    start_date: str | None = None,
    end_date: str | None = None,
) -> APIResponseEnvelope:
    """Extract current and hourly air quality telemetry for a city."""
    var_csv = ",".join(AIR_QUALITY_VARIABLES)
    params: dict[str, object] = {
        "latitude": city.latitude,
        "longitude": city.longitude,
        "hourly": var_csv,
        "domains": "auto",
        "timezone": "GMT",
    }
    if start_date and end_date:
        params["start_date"] = start_date
        params["end_date"] = end_date
    else:
        params["current"] = var_csv
        params["past_days"] = cfg.past_days if past_days is None else past_days
        params["forecast_days"] = cfg.forecast_days if forecast_days is None else forecast_days

    return connector.fetch("open_meteo_air_quality", cfg.air_quality_url, params)
