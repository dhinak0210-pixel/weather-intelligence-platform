"""Forecast accuracy evaluator (MAE, RMSE, MAPE, Bias by city & lead-time horizon)."""

from __future__ import annotations

import math
from typing import Any

import pandas as pd


def _horizon_bucket(lead_hours: int) -> str:
    if lead_hours <= 12:
        return "01-12h"
    if lead_hours <= 24:
        return "13-24h"
    return "25-48h+"


def _compute_error_stats(df: pd.DataFrame, forecast_col: str, actual_col: str) -> dict[str, Any]:
    matched = df.dropna(subset=[forecast_col, actual_col]).copy()
    n = int(len(matched))
    if n == 0:
        return {"matched_count": 0, "mae": None, "rmse": None, "mape_pct": None, "bias": None}

    err = matched[actual_col].astype(float) - matched[forecast_col].astype(float)
    abs_err = err.abs()
    mae = round(float(abs_err.mean()), 3)
    rmse = round(math.sqrt(float((err**2).mean())), 3)
    bias = round(float(err.mean()), 3)

    # MAPE is meaningful only when |actual| >= 1.0 to avoid near-zero blow-up
    valid_mape = matched[matched[actual_col].abs() >= 1.0]
    if not valid_mape.empty:
        mape_series = (
            (valid_mape[actual_col].astype(float) - valid_mape[forecast_col].astype(float)).abs()
            / valid_mape[actual_col].astype(float).abs()
        ) * 100.0
        mape = round(float(mape_series.mean()), 2)
    else:
        mape = None

    return {"matched_count": n, "mae": mae, "rmse": rmse, "mape_pct": mape, "bias": bias}


def evaluate_forecast_accuracy(
    forecast_df: pd.DataFrame,
    weather_df: pd.DataFrame,
) -> dict[str, pd.DataFrame]:
    """Compare forecast snapshots against exact matching observed valid timestamps."""
    if forecast_df.empty or weather_df.empty:
        empty = pd.DataFrame()
        return {"by_city": empty, "by_horizon": empty}

    observed = (
        weather_df[weather_df["record_type"].isin(["hourly_observed", "historical_backfill"])].copy()
        if "record_type" in weather_df.columns
        else weather_df.copy()
    )
    if observed.empty:
        empty = pd.DataFrame()
        return {"by_city": empty, "by_horizon": empty}

    actuals = (
        observed[["city", "country", "observation_time_utc", "temperature_c", "rain_mm"]]
        .drop_duplicates(subset=["city", "country", "observation_time_utc"], keep="first")
        .rename(
            columns={
                "observation_time_utc": "forecast_target_time_utc",
                "temperature_c": "actual_temperature_c",
                "rain_mm": "actual_rain_mm",
            }
        )
    )
    f_dedup_cols = [
        c
        for c in ("city", "country", "forecast_target_time_utc", "forecast_generated_at_utc")
        if c in forecast_df.columns
    ]
    f_clean = forecast_df.drop_duplicates(subset=f_dedup_cols, keep="last") if f_dedup_cols else forecast_df
    joined = f_clean.merge(actuals, on=["city", "country", "forecast_target_time_utc"], how="inner")
    if joined.empty:
        empty = pd.DataFrame()
        return {"by_city": empty, "by_horizon": empty}

    joined["horizon_bucket"] = joined["forecast_lead_time_hours"].astype(int).apply(_horizon_bucket)

    city_rows = []
    for (city, country), grp in joined.groupby(["city", "country"]):
        t_stats = _compute_error_stats(grp, "temperature_c", "actual_temperature_c")
        r_stats = _compute_error_stats(grp, "rain_mm", "actual_rain_mm")
        city_rows.append(
            {
                "city": city,
                "country": country,
                "matched_hours": t_stats["matched_count"],
                "temp_mae_c": t_stats["mae"],
                "temp_rmse_c": t_stats["rmse"],
                "temp_mape_pct": t_stats["mape_pct"],
                "temp_bias_c": t_stats["bias"],
                "rain_mae_mm": r_stats["mae"],
                "rain_rmse_mm": r_stats["rmse"],
            }
        )

    horizon_rows = []
    for bucket, grp in joined.groupby("horizon_bucket"):
        t_stats = _compute_error_stats(grp, "temperature_c", "actual_temperature_c")
        horizon_rows.append(
            {
                "horizon_bucket": bucket,
                "matched_hours": t_stats["matched_count"],
                "temp_mae_c": t_stats["mae"],
                "temp_rmse_c": t_stats["rmse"],
                "temp_bias_c": t_stats["bias"],
            }
        )

    return {
        "by_city": pd.DataFrame(city_rows).sort_values("temp_mae_c", ascending=False).reset_index(drop=True),
        "by_horizon": pd.DataFrame(horizon_rows).sort_values("horizon_bucket").reset_index(drop=True),
    }
