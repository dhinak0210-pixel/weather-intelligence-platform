# Open-Meteo API Integration Notes

## 1. Endpoints

| Service | Base URL | Auth Required | License |
|---|---|---|---|
| Weather Forecast API | `https://api.open-meteo.com/v1/forecast` | No (Free non-commercial) | CC BY 4.0 |
| Air Quality API | `https://air-quality-api.open-meteo.com/v1/air-quality` | No (Free non-commercial) | CC BY 4.0 |

## 2. Weather API Parameters & Collected Variables

- `latitude`, `longitude`: WGS84 decimal coordinates.
- `timezone`: `GMT` (UTC) for consistent cross-city storage and time-series alignment.
- `past_days`: `2` (48h historical hourly observations for rolling 24h metrics and forecast-vs-actual evaluation).
- `forecast_days`: `2` (48h forward forecast horizon).
- `current` & `hourly` variables:
  - `temperature_2m` (°C) — Air temperature at 2 meters above ground.
  - `relative_humidity_2m` (%) — Relative humidity at 2 meters.
  - `precipitation` (mm) — Total precipitation (rain + showers + snow).
  - `rain` (mm) — Rain amount from large-scale and convective precipitation.
  - `wind_speed_10m` (km/h) — Wind speed at 10 meters above ground.
  - `wind_direction_10m` (°) — Wind direction at 10 meters (0–360°).
  - `weather_code` (WMO code) — Standard WMO weather interpretation code.

## 3. Air Quality API Parameters & Collected Variables

- Underlying models: CAMS European Air Quality (~11 km) and CAMS Global (~45 km), automatically selected via `domains=auto`.
- `timezone`: `GMT` (UTC).
- `past_days`: `2`, `forecast_days`: `2`.
- `current` & `hourly` variables:
  - `pm2_5` (µg/m³) — Fine particulate matter (< 2.5 µm).
  - `pm10` (µg/m³) — Coarse particulate matter (< 10 µm).
  - `european_aqi` (Index: 0–100+) — European Common Air Quality Index (CAQI/EAQI).
  - `us_aqi` (Index: 0–500) — US EPA Air Quality Index.
  - `nitrogen_dioxide` (µg/m³) — $\text{NO}_2$ concentration.
  - `ozone` (µg/m³) — $\text{O}_3$ concentration.
  - `carbon_monoxide` (µg/m³) — CO concentration.

## 4. Rate Limits & Usage Restrictions

- **Free Non-Commercial Tier Limits:**
  - 600 calls / minute
  - 5,000 calls / hour
  - 10,000 calls / day (enforced per IP & User-Agent)
- **System Budget:**
  - 11 cities × 2 endpoints = 22 requests per 15-minute run.
  - 96 runs/day × 22 requests = 2,112 requests/day (well within the 10,000/day limit).
- **Restrictions:** Non-commercial use only on free endpoints; CC BY 4.0 attribution required for Open-Meteo and Copernicus CAMS. No SLA/uptime guarantee on free tier, so our client implements exponential backoff retries, timeouts, and per-city fault isolation.

## 5. Timestamp & Forecast vs. Historical Semantics

- All API calls explicitly request `timezone=GMT` so every `current.time` and `hourly.time` value is normalized to UTC ISO-8601 (`YYYY-MM-DDTHH:MM:SSZ` or `YYYY-MM-DDTHH:MM`).
- `hourly` responses contain both **past observations** (for `time <= current.time`) and **future forecasts** (for `time > current.time`).
- During ingestion (`scripts/ingest.py`), historical hourly observations (`time <= current.time`) are separated from future forecast horizons (`time > current.time`), ensuring historical observations are never conflated with forecast rows or duplicated across runs.
