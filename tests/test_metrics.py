"""Tests for environmental metrics, AQI classifications, alert engine, and Power BI exports."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from scripts.alert_engine import AlertThresholds, evaluate_alerts
from scripts.calculate_metrics import (
    US_PM25_BREAKPOINTS,
    classify_european_aqi,
    classify_pm10_us,
    classify_pm25_us,
    classify_us_aqi,
    compute_city_summary_metrics,
    compute_daily_weather_metrics,
    compute_pollutant_subindex,
)
from scripts.database import (
    get_connection,
    init_db,
    insert_air_quality_readings,
    insert_weather_readings,
    record_ingestion_run,
    upsert_cities,
    upsert_forecast_records,
)
from scripts.export_powerbi import export_all_powerbi_tables, validate_sql_baseline_metrics


def test_us_and_european_aqi_classifications_are_distinct() -> None:
    assert classify_us_aqi(35) == "Good"
    assert classify_us_aqi(85) == "Moderate"
    assert classify_us_aqi(125) == "Unhealthy for Sensitive Groups"
    assert classify_us_aqi(175) == "Unhealthy"
    assert classify_us_aqi(250) == "Very Unhealthy"
    assert classify_us_aqi(350) == "Hazardous"
    assert classify_us_aqi(None) == "Unknown"

    assert classify_european_aqi(15) == "Good"
    assert classify_european_aqi(35) == "Fair"
    assert classify_european_aqi(55) == "Moderate"
    assert classify_european_aqi(75) == "Poor"
    assert classify_european_aqi(95) == "Very Poor"
    assert classify_european_aqi(120) == "Extremely Poor"


def test_pollutant_subindex_and_categories() -> None:
    sub_idx, cat = compute_pollutant_subindex(25.0, US_PM25_BREAKPOINTS)
    assert cat == "Moderate"
    assert 51 <= sub_idx <= 100
    assert classify_pm25_us(160.0) == "Very Unhealthy"
    assert classify_pm10_us(280.0) == "Unhealthy"


def test_24h_metrics_completeness_and_rainfall_non_double_counting(tmp_path) -> None:
    db_file = tmp_path / "metrics.db"
    init_db(db_file)
    base_ts = datetime(2026, 12, 14, 13, 0, tzinfo=UTC)

    with get_connection(db_file) as conn:
        cid_map = upsert_cities(
            conn,
            [
                {"city": "CityFull", "country": "India", "latitude": 11.0, "longitude": 77.0},
                {"city": "CityPartial", "country": "India", "latitude": 12.0, "longitude": 77.0},
            ],
        )
        full_id = cid_map[("CityFull", "India")]
        partial_id = cid_map[("CityPartial", "India")]

        # 24 hourly observations + 1 current 15-min snapshot for CityFull
        w_full = []
        aq_full = []
        for h in range(24):
            ts = (base_ts + timedelta(hours=h)).strftime("%Y-%m-%dT%H:%M:%SZ")
            w_full.append(
                {
                    "city": "CityFull",
                    "country": "India",
                    "observation_time_utc": ts,
                    "temperature_c": 20.0 + (0.5 if h == 23 else 0.0),
                    "relative_humidity_pct": 60.0,
                    "precipitation_mm": 1.0,
                    "rain_mm": 1.0,
                    "wind_speed_kmh": 10.0,
                    "wind_direction_deg": 90.0,
                    "weather_code": 61,
                    "record_type": "hourly_observed",
                    "ingested_at_utc": ts,
                }
            )
            aq_full.append(
                {
                    "city": "CityFull",
                    "country": "India",
                    "observation_time_utc": ts,
                    "pm2_5": 60.0,
                    "pm10": 110.0,
                    "european_aqi": 65.0,
                    "us_aqi": 155.0,
                    "nitrogen_dioxide": 20.0,
                    "ozone": 50.0,
                    "carbon_monoxide": 400.0,
                    "record_type": "hourly_observed",
                    "ingested_at_utc": ts,
                }
            )

        # Add 15-min current snapshot with rain=1.0; must NOT double count into 24h rainfall
        snap_ts = (base_ts + timedelta(hours=23, minutes=15)).strftime("%Y-%m-%dT%H:%M:%SZ")
        w_full.append(
            {
                "city": "CityFull",
                "country": "India",
                "observation_time_utc": snap_ts,
                "temperature_c": 22.0,
                "relative_humidity_pct": 62.0,
                "precipitation_mm": 1.0,
                "rain_mm": 1.0,
                "wind_speed_kmh": 12.0,
                "wind_direction_deg": 95.0,
                "weather_code": 61,
                "record_type": "current",
                "ingested_at_utc": snap_ts,
            }
        )
        insert_weather_readings(conn, full_id, w_full)
        insert_air_quality_readings(conn, full_id, aq_full)

        # Forecast matching final hour for error check (forecast=21.5 vs actual=20.5 -> error=1.0)
        upsert_forecast_records(
            conn,
            full_id,
            [
                {
                    "city": "CityFull",
                    "country": "India",
                    "forecast_time_utc": (base_ts + timedelta(hours=23)).strftime("%Y-%m-%dT%H:%M:%SZ"),
                    "forecast_generated_at_utc": base_ts.strftime("%Y-%m-%dT%H:%M:%SZ"),
                    "temperature_c": 21.5,
                    "ingested_at_utc": base_ts.strftime("%Y-%m-%dT%H:%M:%SZ"),
                }
            ],
        )

        # CityPartial only gets 5 hours (< 18 threshold -> labeled INCOMPLETE)
        w_partial = [
            {
                "city": "CityPartial",
                "country": "India",
                "observation_time_utc": (base_ts + timedelta(hours=h)).strftime("%Y-%m-%dT%H:%M:%SZ"),
                "temperature_c": 25.0,
                "rain_mm": 2.0,
                "record_type": "hourly_observed",
                "ingested_at_utc": base_ts.strftime("%Y-%m-%dT%H:%M:%SZ"),
            }
            for h in range(5)
        ]
        insert_weather_readings(conn, partial_id, w_partial)
        record_ingestion_run(conn, "2026-12-15T12:00:00Z", "2026-12-15T12:15:00Z", 2, 0, 50, "SUCCESS")

        summary_df = compute_city_summary_metrics(conn)
        daily_df = compute_daily_weather_metrics(conn)

    full_row = summary_df[summary_df["city"] == "CityFull"].iloc[0]
    partial_row = summary_df[summary_df["city"] == "CityPartial"].iloc[0]

    assert full_row["latest_temperature_c"] == 22.0
    assert full_row["temp_change_24h_c"] == 2.0  # 22.0 - 20.0
    assert full_row["total_rainfall_24h_mm"] == 24.0  # 24 * 1.0 (15-min snapshot excluded)
    assert full_row["avg_pm2_5_24h"] == 60.0
    assert full_row["forecast_temp_mae_c"] == 1.0
    assert "COMPLETE" in full_row["weather_24h_window_status"]

    assert "INCOMPLETE" in partial_row["weather_24h_window_status"]
    assert partial_row["total_rainfall_24h_mm"] != partial_row["total_rainfall_24h_mm"]  # NaN / None
    assert not daily_df.empty

    # Alert engine: create, avoid duplicates, and resolve when pollutant drops
    res1 = evaluate_alerts(db_path=db_file, thresholds=AlertThresholds())
    res2 = evaluate_alerts(db_path=db_file, thresholds=AlertThresholds())
    assert res1["created"] == 3  # HIGH_PM2_5, HIGH_PM10, UNHEALTHY_US_AQI
    assert res2["created"] == 0
    assert res2["active_total"] == 3

    # Simulate clean observation arriving -> existing alerts should resolve
    clean_ts = (base_ts + timedelta(hours=25)).strftime("%Y-%m-%dT%H:%M:%SZ")
    with get_connection(db_file) as conn:
        insert_air_quality_readings(
            conn,
            full_id,
            [
                {
                    "city": "CityFull",
                    "country": "India",
                    "observation_time_utc": clean_ts,
                    "pm2_5": 5.0,
                    "pm10": 10.0,
                    "european_aqi": 15.0,
                    "us_aqi": 25.0,
                    "record_type": "current",
                    "ingested_at_utc": clean_ts,
                }
            ],
        )
    res3 = evaluate_alerts(db_path=db_file, thresholds=AlertThresholds())
    assert res3["resolved"] == 3
    assert res3["active_total"] == 0

    # Power BI exports & SQL baseline validation
    export_dir = tmp_path / "pbi"
    exported = export_all_powerbi_tables(db_path=db_file, export_dir=export_dir)
    for required in ("cities", "weather_readings", "air_quality_readings", "forecast", "alerts", "date_dimension"):
        assert exported[required].exists()

    baseline = validate_sql_baseline_metrics(db_path=db_file)
    assert baseline["total_monitored_cities"] == 2
    assert baseline["active_alerts"] == 0
