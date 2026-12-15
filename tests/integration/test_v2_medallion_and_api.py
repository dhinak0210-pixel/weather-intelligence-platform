"""Integration tests for Bronze/Silver/Gold, WarehouseManager, Alerts, and FastAPI."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from api.main import app
from api.routes.environmental import get_warehouse
from ingestion.config import CityConfig, load_platform_config
from ingestion.connectors.open_meteo_connector import APIResponseEnvelope
from monitoring.alerts import acknowledge_alert, evaluate_enterprise_alerts
from storage.gold.gold_builder import build_gold_layer
from storage.silver.silver_processor import process_bronze_files_to_silver
from warehouse.warehouse_manager import WarehouseManager


def _make_cfg(tmp_path: Path):
    base = load_platform_config()
    cities_csv = tmp_path / "cities.csv"
    cities_csv.write_text(
        "city,country,region,latitude,longitude,timezone,population_tier\n"
        "TestMetro,India,South Asia,11.0168,76.9558,Asia/Kolkata,metro\n",
        encoding="utf-8",
    )
    from dataclasses import replace

    return replace(
        base,
        bronze_dir=tmp_path / "bronze",
        silver_dir=tmp_path / "silver",
        gold_dir=tmp_path / "gold",
        archive_dir=tmp_path / "archive",
        powerbi_dir=tmp_path / "powerbi",
        cities_csv_path=cities_csv,
        sqlite_fallback_path=tmp_path / "v2_test.db",
        database_url=f"sqlite:///{tmp_path / 'v2_test.db'}",
        log_file_path=tmp_path / "v2.log",
    )


def test_medallion_warehouse_alert_lifecycle_and_fastapi(tmp_path: Path) -> None:
    cfg = _make_cfg(tmp_path)
    city = CityConfig("TestMetro", "India", "South Asia", 11.0168, 76.9558, "Asia/Kolkata")

    w_env = APIResponseEnvelope(
        request_id="req-w-1",
        source_name="open_meteo_weather",
        endpoint_url=cfg.weather_url,
        params={},
        http_status=200,
        latency_ms=42.0,
        ingested_at_utc="2026-12-15T12:05:00Z",
        payload={
            "current": {
                "time": "2026-12-15T12:00",
                "temperature_2m": 42.0,
                "apparent_temperature": 45.0,
                "relative_humidity_2m": 40.0,
                "precipitation": 0.0,
                "rain": 0.0,
                "wind_speed_10m": 15.0,
                "wind_direction_10m": 180.0,
                "weather_code": 0,
            },
            "hourly": {
                "time": ["2026-12-15T11:00", "2026-12-15T12:00", "2026-12-15T13:00"],
                "temperature_2m": [40.0, 42.0, 43.0],
                "apparent_temperature": [42.0, 45.0, 46.0],
                "relative_humidity_2m": [42.0, 40.0, 38.0],
                "precipitation": [0.0, 0.0, 0.0],
                "rain": [0.0, 0.0, 0.0],
                "wind_speed_10m": [14.0, 15.0, 16.0],
                "wind_direction_10m": [170.0, 180.0, 185.0],
                "weather_code": [0, 0, 0],
            },
        },
    )
    a_env = APIResponseEnvelope(
        request_id="req-a-1",
        source_name="open_meteo_air_quality",
        endpoint_url=cfg.air_quality_url,
        params={},
        http_status=200,
        latency_ms=38.0,
        ingested_at_utc="2026-12-15T12:05:00Z",
        payload={
            "current": {
                "time": "2026-12-15T12:00",
                "pm2_5": 80.0,
                "pm10": 120.0,
                "european_aqi": 70.0,
                "us_aqi": 165.0,
                "nitrogen_dioxide": 30.0,
                "ozone": 60.0,
                "carbon_monoxide": 500.0,
                "sulphur_dioxide": 12.0,
            },
            "hourly": {
                "time": ["2026-12-15T11:00", "2026-12-15T12:00", "2026-12-15T13:00"],
                "pm2_5": [75.0, 80.0, 85.0],
                "pm10": [115.0, 120.0, 125.0],
                "european_aqi": [68.0, 70.0, 72.0],
                "us_aqi": [160.0, 165.0, 170.0],
                "nitrogen_dioxide": [28.0, 30.0, 32.0],
                "ozone": [58.0, 60.0, 62.0],
                "carbon_monoxide": [480.0, 500.0, 520.0],
                "sulphur_dioxide": [11.0, 12.0, 13.0],
            },
        },
    )

    from storage.bronze.bronze_store import persist_bronze_envelope

    p1 = persist_bronze_envelope(cfg.bronze_dir, "run1", city, w_env)
    p2 = persist_bronze_envelope(cfg.bronze_dir, "run1", city, a_env)
    silver = process_bronze_files_to_silver([p1, p2], cfg)
    assert silver.weather_rows_total == 2
    assert silver.aq_rows_total == 2
    assert silver.forecast_rows_total == 1

    gold = build_gold_layer(cfg)
    assert gold["dim_city"].exists() and gold["fact_weather"].exists()

    wh = WarehouseManager(database_url=cfg.database_url, cfg=cfg)
    counts = wh.load_gold_to_warehouse()
    assert counts["dim_city"] == 1
    assert counts["fact_weather"] == 2

    # Alert creation + deduplication + acknowledgement
    al1 = evaluate_enterprise_alerts(cfg, wh)
    al2 = evaluate_enterprise_alerts(cfg, wh)
    assert al1["created"] >= 3  # HIGH_PM2_5, HIGH_PM10, HIGH_US_AQI, EXTREME_HEAT
    assert al2["created"] == 0

    alerts_df = wh.query_dataframe("SELECT alert_id FROM fact_environmental_alerts LIMIT 1")
    first_aid = int(alerts_df.iloc[0]["alert_id"])
    assert acknowledge_alert(wh, first_aid, "ops_lead") is True

    # Test FastAPI endpoints using dependency override to isolated SQLite warehouse
    app.dependency_overrides[get_warehouse] = lambda: wh
    try:
        with (
            patch("api.main.WarehouseManager", return_value=wh),
            patch("api.main.load_platform_config", return_value=cfg),
        ):
            client = TestClient(app)
            assert client.get("/health").status_code == 200
            assert client.get("/api/v1/cities").json()["count"] == 1
            assert client.get("/api/v1/weather?city=TestMetro&limit=10").json()["pagination"]["total"] == 2
            assert client.get("/api/v1/air-quality?city=TestMetro").json()["pagination"]["total"] == 2
            assert client.get("/api/v1/alerts").json()["pagination"]["total"] >= 3
            assert client.get("/api/v1/environmental-risk").status_code == 200
            assert client.get("/api/v1/pipeline-status").status_code == 200
            assert client.get("/api/v1/data-quality").status_code == 200
    finally:
        app.dependency_overrides.clear()


def test_fastapi_api_key_auth_and_rate_limiting(tmp_path: Path, monkeypatch) -> None:
    from dataclasses import replace

    cfg = replace(_make_cfg(tmp_path), api_key="test-secret-key", rate_limit_per_minute=3)
    wh = WarehouseManager(database_url=cfg.database_url, cfg=cfg)
    wh.load_gold_to_warehouse()

    from api.main import _RATE_BUCKETS

    _RATE_BUCKETS.clear()
    app.dependency_overrides[get_warehouse] = lambda: wh
    try:
        with (
            patch("api.main.WarehouseManager", return_value=wh),
            patch("api.main.load_platform_config", return_value=cfg),
            patch("api.routes.environmental.load_platform_config", return_value=cfg),
        ):
            client = TestClient(app)
            # /health stays open even when API_KEY is enforced
            assert client.get("/health").status_code == 200
            # Missing / invalid X-API-Key -> 401
            assert client.get("/api/v1/cities").status_code == 401
            assert client.get("/api/v1/cities", headers={"X-API-Key": "wrong"}).status_code == 401
            # Valid X-API-Key -> 200 (requests 1 and 2 of rate limit)
            assert client.get("/api/v1/cities", headers={"X-API-Key": "test-secret-key"}).status_code == 200
            # Request 3 within 60s -> 429 rate limited
            resp_429 = client.get("/api/v1/cities", headers={"X-API-Key": "test-secret-key"})
            assert resp_429.status_code == 429
    finally:
        _RATE_BUCKETS.clear()
        app.dependency_overrides.clear()
