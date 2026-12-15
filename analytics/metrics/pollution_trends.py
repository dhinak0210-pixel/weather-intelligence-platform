"""Multi-horizon pollution trend analytics (24h, 7d, 30d, pct change, city rankings)."""

from __future__ import annotations

from datetime import timedelta
from typing import Any

import pandas as pd


def compute_pollution_trends(aq_df: pd.DataFrame) -> pd.DataFrame:
    """Calculate 24h, 7d, 30d PM2.5 averages, 24h % change, and city rankings."""
    if aq_df.empty:
        return pd.DataFrame()

    df = aq_df.copy()
    df["ts"] = pd.to_datetime(df["observation_time_utc"], utc=True)

    rows: list[dict[str, Any]] = []
    for (city, country), grp in df.groupby(["city", "country"]):
        grp = grp.sort_values("ts")
        latest_ts = grp["ts"].max()

        w24 = grp[grp["ts"] >= latest_ts - timedelta(hours=23)]["pm2_5"].dropna()
        prev24 = grp[(grp["ts"] >= latest_ts - timedelta(hours=47)) & (grp["ts"] < latest_ts - timedelta(hours=23))][
            "pm2_5"
        ].dropna()
        w7d = grp[grp["ts"] >= latest_ts - timedelta(days=7)]["pm2_5"].dropna()
        w30d = grp[grp["ts"] >= latest_ts - timedelta(days=30)]["pm2_5"].dropna()

        avg_24h = round(float(w24.mean()), 2) if len(w24) >= 18 else None
        avg_prev24 = round(float(prev24.mean()), 2) if len(prev24) >= 18 else None
        pct_change = (
            round(((avg_24h - avg_prev24) / avg_prev24) * 100.0, 2)
            if avg_24h is not None and avg_prev24 is not None and avg_prev24 > 0
            else None
        )
        avg_7d = round(float(w7d.mean()), 2) if len(w7d) >= 126 else None
        avg_30d = round(float(w30d.mean()), 2) if len(w30d) >= 540 else None

        latest_row = grp.iloc[-1]
        rows.append(
            {
                "city": city,
                "country": country,
                "latest_observation_utc": latest_ts.strftime("%Y-%m-%dT%H:%M:%SZ"),
                "latest_us_aqi": None if pd.isna(latest_row["us_aqi"]) else float(latest_row["us_aqi"]),
                "latest_pm2_5": None if pd.isna(latest_row["pm2_5"]) else float(latest_row["pm2_5"]),
                "pm2_5_24h_avg": avg_24h,
                "pm2_5_24h_hours": int(len(w24)),
                "pm2_5_prev24h_avg": avg_prev24,
                "pm2_5_24h_pct_change": pct_change,
                "pm2_5_7d_avg": avg_7d,
                "pm2_5_7d_status": "COMPLETE" if avg_7d is not None else f"INCOMPLETE ({len(w7d)}/168h)",
                "pm2_5_30d_avg": avg_30d,
                "pm2_5_30d_status": "COMPLETE" if avg_30d is not None else f"INCOMPLETE ({len(w30d)}/720h)",
            }
        )

    out = pd.DataFrame(rows)
    out["pollution_rank"] = out["latest_us_aqi"].rank(ascending=False, method="min").astype("Int64")
    return out.sort_values("pollution_rank").reset_index(drop=True)
