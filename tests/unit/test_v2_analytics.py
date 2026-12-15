"""Unit tests for V2 analytics: risk scoring, pollution trends, anomalies, forecast eval."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pandas as pd

from analytics.anomaly_detection.detector import detect_environmental_anomalies
from analytics.forecasting.forecast_evaluator import evaluate_forecast_accuracy
from analytics.metrics.aqi_standards import classify_european_aqi, classify_us_aqi, weather_code_to_label
from analytics.metrics.pollution_trends import compute_pollution_trends
from analytics.risk_scoring.risk_scorer import RISK_DISCLAIMER, compute_environmental_risk_scores
from ingestion.config import load_platform_config


def test_aqi_and_wmo_standards() -> None:
    assert classify_us_aqi(40) == "Good"
    assert classify_us_aqi(170) == "Unhealthy"
    assert classify_european_aqi(35) == "Fair"
    assert classify_european_aqi(110) == "Extremely Poor"
    assert weather_code_to_label(0) == "Clear sky"
    assert weather_code_to_label(None) == "Unknown"


def test_environmental_risk_scoring_explainability() -> None:
    cfg = load_platform_config()
    w = pd.DataFrame(
        [
            {
                "city": "HotPolluted",
                "country": "X",
                "observation_time_utc": "2026-12-15T12:00:00Z",
                "temperature_c": 44.0,
                "rain_mm": 0.0,
            },
            {
                "city": "CleanMild",
                "country": "Y",
                "observation_time_utc": "2026-12-15T12:00:00Z",
                "temperature_c": 22.0,
                "rain_mm": 0.0,
            },
        ]
    )
    a = pd.DataFrame(
        [
            {
                "city": "HotPolluted",
                "country": "X",
                "observation_time_utc": "2026-12-15T12:00:00Z",
                "us_aqi": 280.0,
                "pm2_5": 140.0,
                "pm10": 300.0,
            },
            {
                "city": "CleanMild",
                "country": "Y",
                "observation_time_utc": "2026-12-15T12:00:00Z",
                "us_aqi": 25.0,
                "pm2_5": 6.0,
                "pm10": 12.0,
            },
        ]
    )
    res = compute_environmental_risk_scores(w, a, cfg)
    assert len(res) == 2
    assert res.iloc[0]["city"] == "HotPolluted"
    assert res.iloc[0]["composite_risk_score"] > 75.0
    assert res.iloc[0]["risk_band"] == "Critical"
    assert res.iloc[1]["risk_band"] == "Low"
    assert RISK_DISCLAIMER in res.iloc[0]["explanation"]


def test_anomaly_detector_ignores_nulls_and_catches_spikes() -> None:
    cfg = load_platform_config()
    base = datetime(2026, 12, 14, 0, 0, tzinfo=UTC)
    aq_rows = []
    for h in range(20):
        ts = (base + timedelta(hours=h)).strftime("%Y-%m-%dT%H:%M:%SZ")
        val = None if h == 5 else (20.0 if h < 19 else 160.0)
        aq_rows.append(
            {
                "city": "TestCity",
                "country": "TestLand",
                "observation_time_utc": ts,
                "pm2_5": val,
                "pm10": 30.0,
                "us_aqi": 50.0,
            }
        )

    aq_df = pd.DataFrame(aq_rows)
    w_df = pd.DataFrame(columns=["city", "country", "observation_time_utc", "temperature_c", "rain_mm"])
    anomalies = detect_environmental_anomalies(w_df, aq_df, cfg)
    assert not anomalies.empty
    assert "PM2_5_SPIKE" in set(anomalies["metric"])
    # Null timestamp (hour 5) must never appear as an anomaly
    null_ts = (base + timedelta(hours=5)).strftime("%Y-%m-%dT%H:%M:%SZ")
    assert null_ts not in set(anomalies["observation_time_utc"])


def test_forecast_evaluator_matches_exact_timestamps() -> None:
    f_df = pd.DataFrame(
        [
            {
                "city": "C1",
                "country": "IN",
                "forecast_target_time_utc": "2026-12-15T12:00:00Z",
                "forecast_lead_time_hours": 6,
                "temperature_c": 20.0,
                "rain_mm": 1.0,
            },
            {
                "city": "C1",
                "country": "IN",
                "forecast_target_time_utc": "2026-12-15T18:00:00Z",
                "forecast_lead_time_hours": 18,
                "temperature_c": 24.0,
                "rain_mm": 0.0,
            },
        ]
    )
    w_df = pd.DataFrame(
        [
            {
                "city": "C1",
                "country": "IN",
                "observation_time_utc": "2026-12-15T12:00:00Z",
                "temperature_c": 22.0,
                "rain_mm": 1.5,
            },
        ]
    )
    res = evaluate_forecast_accuracy(f_df, w_df)
    assert res["by_city"].iloc[0]["matched_hours"] == 1
    assert res["by_city"].iloc[0]["temp_mae_c"] == 2.0
    assert res["by_city"].iloc[0]["temp_bias_c"] == 2.0
    assert res["by_horizon"].iloc[0]["horizon_bucket"] == "01-12h"


def test_pollution_trends_flags_incomplete_windows() -> None:
    base = datetime(2026, 12, 15, 0, 0, tzinfo=UTC)
    df = pd.DataFrame(
        [
            {
                "city": "ShortWin",
                "country": "IN",
                "observation_time_utc": (base + timedelta(hours=h)).strftime("%Y-%m-%dT%H:%M:%SZ"),
                "pm2_5": 25.0,
                "us_aqi": 70.0,
            }
            for h in range(5)
        ]
    )
    out = compute_pollution_trends(df)
    assert pd.isna(out.iloc[0]["pm2_5_24h_avg"])
    assert "INCOMPLETE" in out.iloc[0]["pm2_5_7d_status"]


def test_forecast_evaluator_filters_current_snapshots_and_deduplicates() -> None:
    f_df = pd.DataFrame(
        [
            {
                "city": "C1",
                "country": "IN",
                "forecast_target_time_utc": "2026-12-15T12:00:00Z",
                "forecast_generated_at_utc": "2026-12-15T06:00:00Z",
                "forecast_lead_time_hours": 6,
                "temperature_c": 20.0,
                "rain_mm": 0.0,
            },
            # Duplicate generated snapshot should be deduplicated
            {
                "city": "C1",
                "country": "IN",
                "forecast_target_time_utc": "2026-12-15T12:00:00Z",
                "forecast_generated_at_utc": "2026-12-15T06:00:00Z",
                "forecast_lead_time_hours": 6,
                "temperature_c": 20.0,
                "rain_mm": 0.0,
            },
        ]
    )
    w_df = pd.DataFrame(
        [
            {
                "city": "C1",
                "country": "IN",
                "observation_time_utc": "2026-12-15T12:00:00Z",
                "temperature_c": 99.0,
                "rain_mm": 5.0,
                "record_type": "current",
            },
            {
                "city": "C1",
                "country": "IN",
                "observation_time_utc": "2026-12-15T12:00:00Z",
                "temperature_c": 21.5,
                "rain_mm": 0.0,
                "record_type": "hourly_observed",
            },
        ]
    )
    res = evaluate_forecast_accuracy(f_df, w_df)
    assert res["by_city"].iloc[0]["matched_hours"] == 1
    assert res["by_city"].iloc[0]["temp_mae_c"] == 1.5


def test_anomaly_deduplication_preserves_same_city_name_in_different_countries() -> None:
    cfg = load_platform_config()
    base = datetime(2026, 12, 14, 0, 0, tzinfo=UTC)
    aq_rows = []
    for country in ("USA", "UK"):
        for h in range(20):
            ts = (base + timedelta(hours=h)).strftime("%Y-%m-%dT%H:%M:%SZ")
            val = 20.0 if h < 19 else 160.0
            aq_rows.append(
                {
                    "city": "Springfield",
                    "country": country,
                    "observation_time_utc": ts,
                    "pm2_5": val,
                    "pm10": 30.0,
                    "us_aqi": 50.0,
                }
            )
    anomalies = detect_environmental_anomalies(
        pd.DataFrame(columns=["city", "country", "observation_time_utc", "temperature_c", "rain_mm"]),
        pd.DataFrame(aq_rows),
        cfg,
    )
    countries = set(anomalies[anomalies["city"] == "Springfield"]["country"])
    assert countries == {"USA", "UK"}
