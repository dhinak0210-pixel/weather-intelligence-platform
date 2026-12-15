"""Official US EPA AQI, European EAQI, and WMO weather interpretation standards."""

from __future__ import annotations

WMO_WEATHER_LABELS: dict[int, str] = {
    0: "Clear sky",
    1: "Mainly clear",
    2: "Partly cloudy",
    3: "Overcast",
    45: "Fog",
    48: "Depositing rime fog",
    51: "Light drizzle",
    53: "Moderate drizzle",
    55: "Dense drizzle",
    56: "Light freezing drizzle",
    57: "Dense freezing drizzle",
    61: "Slight rain",
    63: "Moderate rain",
    65: "Heavy rain",
    66: "Light freezing rain",
    67: "Heavy freezing rain",
    71: "Slight snow fall",
    73: "Moderate snow fall",
    75: "Heavy snow fall",
    77: "Snow grains",
    80: "Slight rain showers",
    81: "Moderate rain showers",
    82: "Violent rain showers",
    85: "Slight snow showers",
    86: "Heavy snow showers",
    95: "Thunderstorm",
    96: "Thunderstorm with slight hail",
    99: "Thunderstorm with heavy hail",
}


def weather_code_to_label(code: int | None) -> str:
    """Convert numeric WMO weather interpretation code to human-readable text."""
    if code is None or code != code:
        return "Unknown"
    return WMO_WEATHER_LABELS.get(int(code), f"WMO {int(code)}")


def classify_us_aqi(us_aqi: float | None) -> str:
    """Classify US EPA AQI (0-500 scale)."""
    if us_aqi is None or us_aqi != us_aqi or float(us_aqi) < 0:
        return "Unknown"
    val = float(us_aqi)
    if val <= 50:
        return "Good"
    if val <= 100:
        return "Moderate"
    if val <= 150:
        return "Unhealthy for Sensitive Groups"
    if val <= 200:
        return "Unhealthy"
    if val <= 300:
        return "Very Unhealthy"
    return "Hazardous"


def classify_european_aqi(eaqi: float | None) -> str:
    """Classify European EEA EAQI (distinct 0-100+ scale)."""
    if eaqi is None or eaqi != eaqi or float(eaqi) < 0:
        return "Unknown"
    val = float(eaqi)
    if val <= 20:
        return "Good"
    if val <= 40:
        return "Fair"
    if val <= 60:
        return "Moderate"
    if val <= 80:
        return "Poor"
    if val <= 100:
        return "Very Poor"
    return "Extremely Poor"
