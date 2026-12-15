"""Explainable composite Environmental Risk Scoring engine (0-100 analytical index)."""

from __future__ import annotations

from typing import Any

import pandas as pd

from ingestion.config import PlatformConfig
from ingestion.connectors.open_meteo_connector import utc_now_iso

RISK_DISCLAIMER = (
    "Analytical composite environmental risk index (0-100) combining AQI, particulates, "
    "thermal extremes, and rainfall intensity; not an official government or medical index."
)


def _normalize_linear(val: float | None, low: float, high: float) -> float:
    if val is None or val != val:
        return 0.0
    if val <= low:
        return 0.0
    if val >= high:
        return 100.0
    return round(((val - low) / (high - low)) * 100.0, 2)


def _temperature_extreme_score(temp_c: float | None) -> float:
    """Score thermal stress (0-100) relative to comfortable ambient band (10°C to 32°C)."""
    if temp_c is None or temp_c != temp_c:
        return 0.0
    t = float(temp_c)
    if 10.0 <= t <= 32.0:
        return 0.0
    if t > 32.0:
        return _normalize_linear(t, 32.0, 46.0)
    return _normalize_linear(10.0 - t, 0.0, 25.0)


def _risk_band(score: float, bands: dict[str, float]) -> str:
    if score <= float(bands.get("low_max", 25.0)):
        return "Low"
    if score <= float(bands.get("moderate_max", 50.0)):
        return "Moderate"
    if score <= float(bands.get("high_max", 75.0)):
        return "High"
    return "Critical"


def compute_environmental_risk_scores(
    weather_df: pd.DataFrame,
    aq_df: pd.DataFrame,
    cfg: PlatformConfig,
) -> pd.DataFrame:
    """Compute explainable composite risk scores per city from latest Silver/Gold observations."""
    risk_cfg = cfg.thresholds.get("risk_scoring", {})
    weights = risk_cfg.get("weights", {})
    bands = risk_cfg.get("bands", {})

    w_aqi = float(weights.get("us_aqi", 0.35))
    w_pm25 = float(weights.get("pm2_5", 0.25))
    w_pm10 = float(weights.get("pm10", 0.15))
    w_temp = float(weights.get("temperature_extreme", 0.15))
    w_rain = float(weights.get("rainfall_anomaly", 0.10))

    latest_w = (
        weather_df.sort_values("observation_time_utc").groupby(["city", "country"], as_index=False).last()
        if not weather_df.empty
        else pd.DataFrame()
    )
    latest_a = (
        aq_df.sort_values("observation_time_utc").groupby(["city", "country"], as_index=False).last()
        if not aq_df.empty
        else pd.DataFrame()
    )

    if latest_w.empty and latest_a.empty:
        return pd.DataFrame()

    merged = (
        latest_a.merge(
            latest_w[["city", "country", "temperature_c", "rain_mm", "observation_time_utc"]],
            on=["city", "country"],
            how="outer",
            suffixes=("_aq", "_weather"),
        )
        if not latest_a.empty and not latest_w.empty
        else (latest_a if not latest_a.empty else latest_w)
    )

    now_utc = utc_now_iso()
    rows: list[dict[str, Any]] = []
    for _, r in merged.iterrows():
        us_aqi = None if pd.isna(r.get("us_aqi")) else float(r["us_aqi"])
        pm25 = None if pd.isna(r.get("pm2_5")) else float(r["pm2_5"])
        pm10 = None if pd.isna(r.get("pm10")) else float(r["pm10"])
        temp_c = None if pd.isna(r.get("temperature_c")) else float(r["temperature_c"])
        rain_mm = None if pd.isna(r.get("rain_mm")) else float(r["rain_mm"])

        s_aqi = _normalize_linear(us_aqi, 0.0, 300.0)
        s_pm25 = _normalize_linear(pm25, 0.0, 150.0)
        s_pm10 = _normalize_linear(pm10, 0.0, 350.0)
        s_temp = _temperature_extreme_score(temp_c)
        s_rain = _normalize_linear(rain_mm, 0.0, 35.0)

        composite = round(
            (w_aqi * s_aqi) + (w_pm25 * s_pm25) + (w_pm10 * s_pm10) + (w_temp * s_temp) + (w_rain * s_rain),
            2,
        )
        band = _risk_band(composite, bands)
        drivers = sorted(
            [
                ("US AQI", w_aqi * s_aqi),
                ("PM2.5", w_pm25 * s_pm25),
                ("PM10", w_pm10 * s_pm10),
                ("Temp Extreme", w_temp * s_temp),
                ("Rainfall", w_rain * s_rain),
            ],
            key=lambda x: x[1],
            reverse=True,
        )
        top_driver = drivers[0][0] if drivers[0][1] > 0 else "Baseline Normal Conditions"
        rows.append(
            {
                "city": r["city"],
                "country": r["country"],
                "computed_at_utc": now_utc,
                "us_aqi_score": s_aqi,
                "pm25_score": s_pm25,
                "pm10_score": s_pm10,
                "temperature_extreme_score": s_temp,
                "rainfall_anomaly_score": s_rain,
                "composite_risk_score": composite,
                "risk_band": band,
                "primary_driver": top_driver,
                "explanation": f"{band} risk ({composite}/100); primary driver: {top_driver}. {RISK_DISCLAIMER}",
            }
        )

    return pd.DataFrame(rows).sort_values("composite_risk_score", ascending=False).reset_index(drop=True)
