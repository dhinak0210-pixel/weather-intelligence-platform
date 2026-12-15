"""Environmental Intelligence synthesizer separating measured facts from analytical interpretations."""

from __future__ import annotations

from typing import Any

import pandas as pd


def generate_environmental_insights(
    *,
    trends_df: pd.DataFrame,
    risk_df: pd.DataFrame,
    anomalies_df: pd.DataFrame,
    forecast_eval: dict[str, pd.DataFrame],
    alerts_df: pd.DataFrame | None = None,
) -> dict[str, Any]:
    """Produce structured intelligence findings distinguishing measured facts from interpretations."""
    facts: list[dict[str, str]] = []
    interpretations: list[dict[str, str]] = []

    if not trends_df.empty:
        top_pol = trends_df.iloc[0]
        facts.append(
            {
                "insight_type": "highest_pollution_city",
                "city": str(top_pol["city"]),
                "statement": f"{top_pol['city']} recorded the highest latest US AQI ({top_pol['latest_us_aqi']}).",
            }
        )
        valid_chg = trends_df.dropna(subset=["pm2_5_24h_pct_change"])
        if not valid_chg.empty:
            fastest = valid_chg.sort_values("pm2_5_24h_pct_change", ascending=False).iloc[0]
            facts.append(
                {
                    "insight_type": "fastest_pollution_increase",
                    "city": str(fastest["city"]),
                    "statement": (
                        f"{fastest['city']} showed the largest 24h PM2.5 percentage increase "
                        f"({fastest['pm2_5_24h_pct_change']:+.1f}%)."
                    ),
                }
            )

    if not risk_df.empty:
        top_risk = risk_df.iloc[0]
        interpretations.append(
            {
                "insight_type": "highest_composite_risk",
                "city": str(top_risk["city"]),
                "statement": (
                    f"{top_risk['city']} ranks highest on the composite environmental risk index "
                    f"({top_risk['composite_risk_score']}/100, {top_risk['risk_band']}), "
                    f"driven primarily by {top_risk['primary_driver']}."
                ),
            }
        )

    if not anomalies_df.empty:
        temp_anom = anomalies_df[anomalies_df["metric"] == "TEMPERATURE_C"]
        if not temp_anom.empty:
            cities = sorted(temp_anom["city"].unique().tolist())
            interpretations.append(
                {
                    "insight_type": "abnormal_temperature_cities",
                    "city": ", ".join(cities),
                    "statement": f"Statistical temperature anomalies detected in: {', '.join(cities)}.",
                }
            )

    horizon_df = forecast_eval.get("by_horizon", pd.DataFrame())
    if not horizon_df.empty:
        best_h = horizon_df.sort_values("temp_mae_c", ascending=True).iloc[0]
        facts.append(
            {
                "insight_type": "most_reliable_forecast_horizon",
                "city": "All Cities",
                "statement": (
                    f"Forecast horizon {best_h['horizon_bucket']} had the lowest temperature MAE "
                    f"({best_h['temp_mae_c']}°C across {best_h['matched_hours']} matched hours)."
                ),
            }
        )

    if alerts_df is not None and not alerts_df.empty:
        counts = alerts_df.groupby("city").size().sort_values(ascending=False)
        if not counts.empty:
            top_city = str(counts.index[0])
            facts.append(
                {
                    "insight_type": "repeated_alert_city",
                    "city": top_city,
                    "statement": f"{top_city} currently holds {int(counts.iloc[0])} environmental alert record(s).",
                }
            )

    return {
        "measured_facts": facts,
        "analytical_interpretations": interpretations,
    }
