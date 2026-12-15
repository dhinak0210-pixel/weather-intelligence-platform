"""Environmental metric calculations, AQI classification, and forecast error analytics."""

from __future__ import annotations

import sqlite3
from datetime import timedelta
from pathlib import Path
from typing import Any

import pandas as pd

from scripts.common import load_config
from scripts.database import get_connection
from scripts.transform import (
    load_air_quality_dataframe,
    load_forecast_dataframe,
    load_weather_dataframe,
)

# Minimum valid hourly observations required in a 24h window (75% completeness rule)
MIN_HOURS_24H_WINDOW = 18

# US EPA Breakpoints: (C_low, C_high, I_low, I_high, category)
US_PM25_BREAKPOINTS: tuple[tuple[float, float, int, int, str], ...] = (
    (0.0, 9.0, 0, 50, "Good"),
    (9.1, 35.4, 51, 100, "Moderate"),
    (35.5, 55.4, 101, 150, "Unhealthy for Sensitive Groups"),
    (55.5, 125.4, 151, 200, "Unhealthy"),
    (125.5, 225.4, 201, 300, "Very Unhealthy"),
    (225.5, 500.4, 301, 500, "Hazardous"),
)

US_PM10_BREAKPOINTS: tuple[tuple[float, float, int, int, str], ...] = (
    (0.0, 54.0, 0, 50, "Good"),
    (55.0, 154.0, 51, 100, "Moderate"),
    (155.0, 254.0, 101, 150, "Unhealthy for Sensitive Groups"),
    (255.0, 354.0, 151, 200, "Unhealthy"),
    (355.0, 424.0, 201, 300, "Very Unhealthy"),
    (425.0, 604.0, 301, 500, "Hazardous"),
)


def classify_us_aqi(us_aqi: float | None) -> str:
    """Classify a US AQI value (0-500) using official US EPA categories."""
    if us_aqi is None or pd.isna(us_aqi):
        return "Unknown"
    val = float(us_aqi)
    if val < 0:
        return "Unknown"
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
    """Classify a European AQI value using EEA bands (distinct from US AQI)."""
    if eaqi is None or pd.isna(eaqi):
        return "Unknown"
    val = float(eaqi)
    if val < 0:
        return "Unknown"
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


def compute_pollutant_subindex(
    concentration: float | None,
    breakpoints: tuple[tuple[float, float, int, int, str], ...],
    precision: int = 1,
) -> tuple[int | None, str]:
    """Compute US EPA linear sub-index and category for PM2.5 or PM10."""
    if concentration is None or pd.isna(concentration):
        return None, "Unknown"
    c = round(float(concentration), precision)
    if c < 0:
        return None, "Unknown"

    for c_low, c_high, i_low, i_high, category in breakpoints:
        if c_low <= c <= c_high:
            sub_idx = ((i_high - i_low) / (c_high - c_low)) * (c - c_low) + i_low
            return int(round(sub_idx)), category

    # Concentrations above upper breakpoint remain Hazardous (capped at 500+)
    return 500, "Hazardous"


def classify_pm25_us(pm25: float | None) -> str:
    """Classify PM2.5 concentration (µg/m³) using US EPA breakpoints."""
    _, category = compute_pollutant_subindex(pm25, US_PM25_BREAKPOINTS, precision=1)
    return category


def classify_pm10_us(pm10: float | None) -> str:
    """Classify PM10 concentration (µg/m³) using US EPA breakpoints."""
    _, category = compute_pollutant_subindex(pm10, US_PM10_BREAKPOINTS, precision=0)
    return category


def compute_city_summary_metrics(conn: sqlite3.Connection) -> pd.DataFrame:
    """Compute city-level live, 24h rolling, and forecast-vs-actual metrics."""
    cities_df = pd.read_sql_query(
        "SELECT city_id, city, country, region FROM cities ORDER BY country, city",
        conn,
    )
    weather_df = load_weather_dataframe(conn)
    aq_df = load_air_quality_dataframe(conn)
    forecast_df = load_forecast_dataframe(conn)

    if not weather_df.empty:
        weather_df["ts"] = pd.to_datetime(weather_df["observation_time_utc"], utc=True)
    if not aq_df.empty:
        aq_df["ts"] = pd.to_datetime(aq_df["observation_time_utc"], utc=True)

    rows: list[dict[str, Any]] = []
    for _, city_row in cities_df.iterrows():
        cid = int(city_row["city_id"])
        w_city = weather_df[weather_df["city_id"] == cid].sort_values("ts") if not weather_df.empty else pd.DataFrame()
        a_city = aq_df[aq_df["city_id"] == cid].sort_values("ts") if not aq_df.empty else pd.DataFrame()
        f_city = forecast_df[forecast_df["city_id"] == cid] if not forecast_df.empty else pd.DataFrame()

        # Latest weather observation (includes 'current' 15-min reading if fresher)
        latest_temp = None
        latest_humidity = None
        latest_wind = None
        latest_w_ts = None
        temp_change_24h = None
        total_rain_24h = None
        weather_window_status = "INCOMPLETE (0/24h)"

        if not w_city.empty:
            latest_w = w_city.iloc[-1]
            latest_w_ts = latest_w["ts"]
            latest_temp = None if pd.isna(latest_w["temperature_c"]) else float(latest_w["temperature_c"])
            latest_humidity = (
                None if pd.isna(latest_w["relative_humidity_pct"]) else float(latest_w["relative_humidity_pct"])
            )
            latest_wind = None if pd.isna(latest_w["wind_speed_kmh"]) else float(latest_w["wind_speed_kmh"])

            # Use hourly_observed for 24h totals to avoid double-counting 15-min snapshots
            w_hourly = w_city[w_city["record_type"] == "hourly_observed"]
            ref_ts = w_hourly["ts"].max() if not w_hourly.empty else latest_w_ts
            cutoff_24h = ref_ts - timedelta(hours=23)
            win_w = w_hourly[(w_hourly["ts"] >= cutoff_24h) & (w_hourly["ts"] <= ref_ts)]
            valid_rain = win_w["rain_mm"].dropna()
            valid_temp = win_w["temperature_c"].dropna()

            if len(valid_temp) >= MIN_HOURS_24H_WINDOW:
                weather_window_status = f"COMPLETE ({len(valid_temp)}/24h)"
                total_rain_24h = round(float(valid_rain.sum()), 2) if len(valid_rain) >= MIN_HOURS_24H_WINDOW else None
                # Compare latest temp against observation closest to 24h ago (within +/- 2h)
                target_24h_ago = latest_w_ts - timedelta(hours=24)
                diffs = (w_city["ts"] - target_24h_ago).abs()
                nearest_idx = diffs.idxmin()
                if diffs.loc[nearest_idx] <= timedelta(hours=2):
                    prev_temp = w_city.loc[nearest_idx, "temperature_c"]
                    if pd.notna(prev_temp) and latest_temp is not None:
                        temp_change_24h = round(latest_temp - float(prev_temp), 2)
            else:
                weather_window_status = f"INCOMPLETE ({len(valid_temp)}/24h)"

        # Latest air quality & 24h averages
        latest_us_aqi = None
        latest_eu_aqi = None
        latest_pm25 = None
        latest_pm10 = None
        avg_pm25_24h = None
        avg_pm10_24h = None
        aq_window_status = "INCOMPLETE (0/24h)"
        latest_aq_ts = None

        if not a_city.empty:
            latest_a = a_city.iloc[-1]
            latest_aq_ts = latest_a["ts"]
            latest_us_aqi = None if pd.isna(latest_a["us_aqi"]) else float(latest_a["us_aqi"])
            latest_eu_aqi = None if pd.isna(latest_a["european_aqi"]) else float(latest_a["european_aqi"])
            latest_pm25 = None if pd.isna(latest_a["pm2_5"]) else float(latest_a["pm2_5"])
            latest_pm10 = None if pd.isna(latest_a["pm10"]) else float(latest_a["pm10"])

            a_hourly = a_city[a_city["record_type"].isin(["hourly_observed", "current"])]
            cutoff_aq = latest_aq_ts - timedelta(hours=23)
            win_a = a_hourly[(a_hourly["ts"] >= cutoff_aq) & (a_hourly["ts"] <= latest_aq_ts)]
            valid_pm25 = win_a["pm2_5"].dropna()
            valid_pm10 = win_a["pm10"].dropna()

            if len(valid_pm25) >= MIN_HOURS_24H_WINDOW:
                avg_pm25_24h = round(float(valid_pm25.mean()), 2)
                aq_window_status = f"COMPLETE ({len(valid_pm25)}/24h)"
            else:
                aq_window_status = f"INCOMPLETE ({len(valid_pm25)}/24h)"

            if len(valid_pm10) >= MIN_HOURS_24H_WINDOW:
                avg_pm10_24h = round(float(valid_pm10.mean()), 2)

        # Forecast vs actual error
        forecast_mae = None
        forecast_bias = None
        matched_forecasts = 0
        if not f_city.empty:
            matched = f_city.dropna(subset=["actual_temperature_c", "forecast_temperature_c"])
            matched_forecasts = int(len(matched))
            if matched_forecasts > 0:
                forecast_mae = round(float(matched["abs_temperature_error_c"].mean()), 2)
                forecast_bias = round(float(matched["temperature_error_c"].mean()), 2)

        rows.append(
            {
                "city_id": cid,
                "city": city_row["city"],
                "country": city_row["country"],
                "region": city_row["region"],
                "latest_weather_time_utc": latest_w_ts.strftime("%Y-%m-%dT%H:%M:%SZ")
                if latest_w_ts is not None
                else None,
                "latest_temperature_c": latest_temp,
                "temp_change_24h_c": temp_change_24h,
                "latest_humidity_pct": latest_humidity,
                "latest_wind_speed_kmh": latest_wind,
                "total_rainfall_24h_mm": total_rain_24h,
                "weather_24h_window_status": weather_window_status,
                "latest_aq_time_utc": latest_aq_ts.strftime("%Y-%m-%dT%H:%M:%SZ") if latest_aq_ts is not None else None,
                "latest_us_aqi": latest_us_aqi,
                "latest_us_aqi_category": classify_us_aqi(latest_us_aqi),
                "latest_european_aqi": latest_eu_aqi,
                "latest_european_aqi_category": classify_european_aqi(latest_eu_aqi),
                "latest_pm2_5": latest_pm25,
                "latest_pm2_5_category": classify_pm25_us(latest_pm25),
                "latest_pm10": latest_pm10,
                "latest_pm10_category": classify_pm10_us(latest_pm10),
                "avg_pm2_5_24h": avg_pm25_24h,
                "avg_pm10_24h": avg_pm10_24h,
                "aq_24h_window_status": aq_window_status,
                "matched_forecast_hours": matched_forecasts,
                "forecast_temp_mae_c": forecast_mae,
                "forecast_temp_bias_c": forecast_bias,
            }
        )

    return pd.DataFrame(rows)


def compute_daily_weather_metrics(conn: sqlite3.Connection) -> pd.DataFrame:
    """Compute daily average temperature and daily total rainfall per city and UTC date."""
    weather_df = load_weather_dataframe(conn)
    if weather_df.empty:
        return pd.DataFrame(
            columns=[
                "city_id",
                "city",
                "country",
                "date_key",
                "date_utc",
                "hourly_observations",
                "daily_avg_temp_c",
                "daily_rainfall_mm",
                "daily_window_status",
            ]
        )

    hourly = weather_df[weather_df["record_type"] == "hourly_observed"].copy()
    grouped = (
        hourly.groupby(["city_id", "city", "country", "date_key", "date_utc"], as_index=False)
        .agg(
            hourly_observations=("temperature_c", "count"),
            daily_avg_temp_c=("temperature_c", "mean"),
            daily_rainfall_mm=("rain_mm", "sum"),
        )
        .sort_values(["city_id", "date_utc"])
    )
    grouped["daily_avg_temp_c"] = grouped["daily_avg_temp_c"].round(2)
    grouped["daily_rainfall_mm"] = grouped["daily_rainfall_mm"].round(2)
    grouped["daily_window_status"] = grouped["hourly_observations"].apply(
        lambda n: "COMPLETE" if n >= MIN_HOURS_24H_WINDOW else f"PARTIAL ({n}/24h)"
    )
    return grouped


def save_calculated_metrics(db_path: Path | None = None) -> dict[str, Path]:
    """Compute and export summary and daily analytical datasets to data/processed/."""
    cfg = load_config()
    out_dir = cfg.powerbi_export_dir.parent
    out_dir.mkdir(parents=True, exist_ok=True)
    with get_connection(db_path or cfg.db_path) as conn:
        city_summary = compute_city_summary_metrics(conn)
        daily_weather = compute_daily_weather_metrics(conn)
        summary_path = out_dir / "city_metrics_summary.csv"
        daily_path = out_dir / "daily_weather_metrics.csv"
        city_summary.to_csv(summary_path, index=False)
        daily_weather.to_csv(daily_path, index=False)
    return {"city_metrics_summary": summary_path, "daily_weather_metrics": daily_path}


if __name__ == "__main__":
    paths = save_calculated_metrics()
    df = pd.read_csv(paths["city_metrics_summary"])
    print(
        df[
            [
                "city",
                "latest_temperature_c",
                "temp_change_24h_c",
                "latest_us_aqi",
                "latest_us_aqi_category",
                "avg_pm2_5_24h",
            ]
        ].to_string(index=False)
    )
