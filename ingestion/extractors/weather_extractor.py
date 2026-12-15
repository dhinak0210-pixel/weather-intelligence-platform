"""Weather forecast and observation extractor for Open-Meteo /v1/forecast."""

from __future__ import annotations

from ingestion.config import CityConfig, PlatformConfig
from ingestion.connectors.open_meteo_connector import APIResponseEnvelope, OpenMeteoConnector

WEATHER_VARIABLES: tuple[str, ...] = (
    "temperature_2m",
    "apparent_temperature",
    "relative_humidity_2m",
    "precipitation",
    "rain",
    "wind_speed_10m",
    "wind_direction_10m",
    "weather_code",
)


def extract_weather(
    connector: OpenMeteoConnector,
    city: CityConfig,
    cfg: PlatformConfig,
    *,
    past_days: int | None = None,
    forecast_days: int | None = None,
    start_date: str | None = None,
    end_date: str | None = None,
) -> APIResponseEnvelope:
    """Extract current, historical hourly, and forecast weather data for a city."""
    var_csv = ",".join(WEATHER_VARIABLES)
    params: dict[str, object] = {
        "latitude": city.latitude,
        "longitude": city.longitude,
        "hourly": var_csv,
        "timezone": "GMT",
    }
    if start_date and end_date:
        params["start_date"] = start_date
        params["end_date"] = end_date
    else:
        params["current"] = var_csv
        params["past_days"] = cfg.past_days if past_days is None else past_days
        params["forecast_days"] = cfg.forecast_days if forecast_days is None else forecast_days

    return connector.fetch("open_meteo_weather", cfg.weather_url, params)
