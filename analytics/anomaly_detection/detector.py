"""Statistical anomaly detection (Z-score, IQR, and sudden pollution spikes)."""

from __future__ import annotations

from typing import Any

import pandas as pd

from ingestion.config import PlatformConfig


def _detect_series_anomalies(
    df: pd.DataFrame,
    metric_col: str,
    metric_label: str,
    *,
    window_hours: int,
    z_thresh: float,
    iqr_mult: float,
    min_obs: int,
    ts_col: str = "observation_time_utc",
) -> list[dict[str, Any]]:
    anomalies: list[dict[str, Any]] = []
    if df.empty or metric_col not in df.columns:
        return anomalies

    for (city, country), grp in df.groupby(["city", "country"]):
        sub = grp.dropna(subset=[metric_col]).sort_values(ts_col).copy()
        if len(sub) < min_obs:
            continue

        values = sub[metric_col].astype(float)
        roll_mean = values.rolling(window=window_hours, min_periods=min_obs).mean()
        roll_std = values.rolling(window=window_hours, min_periods=min_obs).std(ddof=0)

        q1 = float(values.quantile(0.25))
        q3 = float(values.quantile(0.75))
        iqr = q3 - q1
        upper_fence = q3 + iqr_mult * iqr
        lower_fence = q1 - iqr_mult * iqr

        for idx in sub.index:
            val = float(sub.loc[idx, metric_col])
            mu = roll_mean.loc[idx]
            sd = roll_std.loc[idx]
            if pd.isna(mu):
                continue

            z = ((val - float(mu)) / float(sd)) if pd.notna(sd) and float(sd) > 1e-6 else 0.0
            iqr_flag = bool(iqr > 0 and (val > upper_fence or val < lower_fence))
            z_flag = abs(z) >= z_thresh

            if z_flag or iqr_flag:
                severity = "High" if (abs(z) >= z_thresh + 1.0 or (z_flag and iqr_flag)) else "Moderate"
                anomalies.append(
                    {
                        "city": city,
                        "country": country,
                        "observation_time_utc": sub.loc[idx, ts_col],
                        "metric": metric_label,
                        "observed_value": round(val, 2),
                        "rolling_mean": round(float(mu), 2),
                        "rolling_std": round(float(sd), 2) if pd.notna(sd) else 0.0,
                        "z_score": round(z, 2),
                        "iqr_flag": iqr_flag,
                        "severity": severity,
                        "explanation": (
                            f"{metric_label}={val:.2f} deviated from rolling mean {float(mu):.2f} "
                            f"(z={z:.2f}, IQR_outlier={iqr_flag})"
                        ),
                    }
                )
    return anomalies


def detect_environmental_anomalies(
    weather_df: pd.DataFrame,
    aq_df: pd.DataFrame,
    cfg: PlatformConfig,
) -> pd.DataFrame:
    """Detect Z-score, IQR, and 1-hour pollution spike anomalies without treating nulls as anomalies."""
    acfg = cfg.thresholds.get("anomaly_detection", {})
    win = int(acfg.get("rolling_window_hours", 24))
    z_thresh = float(acfg.get("z_score_threshold", 2.5))
    iqr_mult = float(acfg.get("iqr_multiplier", 1.5))
    min_obs = int(acfg.get("min_observations", 12))
    spike_pct = float(cfg.thresholds.get("alerts", {}).get("pm2_5", {}).get("spike_pct_1h", 50.0))

    findings: list[dict[str, Any]] = []
    findings.extend(
        _detect_series_anomalies(
            aq_df, "pm2_5", "PM2_5", window_hours=win, z_thresh=z_thresh, iqr_mult=iqr_mult, min_obs=min_obs
        )
    )
    findings.extend(
        _detect_series_anomalies(
            weather_df,
            "temperature_c",
            "TEMPERATURE_C",
            window_hours=win,
            z_thresh=z_thresh,
            iqr_mult=iqr_mult,
            min_obs=min_obs,
        )
    )
    findings.extend(
        _detect_series_anomalies(
            weather_df,
            "rain_mm",
            "RAINFALL_MM",
            window_hours=win,
            z_thresh=z_thresh,
            iqr_mult=iqr_mult,
            min_obs=min_obs,
        )
    )

    # Sudden 1-hour PM2.5 spike check
    if not aq_df.empty and "pm2_5" in aq_df.columns:
        for (city, country), grp in aq_df.groupby(["city", "country"]):
            sub = grp.dropna(subset=["pm2_5"]).sort_values("observation_time_utc").copy()
            if len(sub) < 2:
                continue
            sub["prev_pm25"] = sub["pm2_5"].shift(1)
            for _, row in sub.iterrows():
                prev = row["prev_pm25"]
                cur = float(row["pm2_5"])
                if pd.isna(prev) or float(prev) < 10.0:
                    continue
                pct = ((cur - float(prev)) / float(prev)) * 100.0
                if pct >= spike_pct and (cur - float(prev)) >= 15.0:
                    findings.append(
                        {
                            "city": city,
                            "country": country,
                            "observation_time_utc": row["observation_time_utc"],
                            "metric": "PM2_5_SPIKE",
                            "observed_value": round(cur, 2),
                            "rolling_mean": round(float(prev), 2),
                            "rolling_std": 0.0,
                            "z_score": 0.0,
                            "iqr_flag": False,
                            "severity": "High" if pct >= 100.0 else "Moderate",
                            "explanation": f"Sudden 1h PM2.5 spike from {float(prev):.1f} to {cur:.1f} µg/m³ (+{pct:.1f}%)",
                        }
                    )

    if not findings:
        return pd.DataFrame(
            columns=[
                "city",
                "country",
                "observation_time_utc",
                "metric",
                "observed_value",
                "rolling_mean",
                "rolling_std",
                "z_score",
                "iqr_flag",
                "severity",
                "explanation",
            ]
        )

    return (
        pd.DataFrame(findings)
        .drop_duplicates(subset=["city", "country", "observation_time_utc", "metric"])
        .reset_index(drop=True)
    )
