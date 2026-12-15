"""FastAPI v1 routes exposing environmental telemetry, risk scores, alerts, and DQ metrics."""

from __future__ import annotations

import hmac
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Security
from fastapi.security import APIKeyHeader

from api.schemas.responses import (
    CitiesResponse,
    DataQualityResponse,
    PaginatedRecordsResponse,
    PaginationMeta,
    PipelineStatusResponse,
    RiskResponse,
)
from ingestion.config import load_platform_config
from warehouse.warehouse_manager import WarehouseManager

_API_KEY_HEADER = APIKeyHeader(name="X-API-Key", auto_error=False)


def require_api_key(api_key: str | None = Security(_API_KEY_HEADER)) -> None:
    """Enforce X-API-Key authentication on /api/v1 routes when API_KEY is configured."""
    expected = load_platform_config().api_key
    if not expected:
        return
    if not api_key or not hmac.compare_digest(api_key, expected):
        raise HTTPException(status_code=401, detail="Invalid or missing X-API-Key")


router = APIRouter(
    prefix="/api/v1",
    tags=["Environmental Intelligence"],
    dependencies=[Depends(require_api_key)],
)


def get_warehouse() -> WarehouseManager:
    """Resolve active warehouse connection (PostgreSQL primary or SQLite fallback)."""
    cfg = load_platform_config()
    wh = WarehouseManager(cfg=cfg)
    if not wh.health_check():
        wh = WarehouseManager(database_url=f"sqlite:///{cfg.sqlite_fallback_path}", cfg=cfg)
        if not wh.health_check():
            raise HTTPException(status_code=503, detail="Analytical warehouse unavailable")
    return wh


def _serialize_rows(df) -> list[dict[str, Any]]:
    records = []
    for row in df.to_dict(orient="records"):
        cleaned = {}
        for k, v in row.items():
            if v != v:  # NaN
                cleaned[k] = None
            elif hasattr(v, "isoformat"):
                cleaned[k] = v.isoformat()
            else:
                cleaned[k] = v
        records.append(cleaned)
    return records


@router.get("/cities", response_model=CitiesResponse)
def list_cities(wh: WarehouseManager = Depends(get_warehouse)) -> CitiesResponse:
    df = wh.query_dataframe(
        "SELECT city_id, city, country, region, latitude, longitude, timezone, population_tier "
        "FROM dim_city ORDER BY city"
    )
    items = _serialize_rows(df)
    return CitiesResponse(count=len(items), items=items)


@router.get("/weather", response_model=PaginatedRecordsResponse)
def get_weather(
    city: str | None = Query(default=None, max_length=80),
    limit: int = Query(default=50, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    wh: WarehouseManager = Depends(get_warehouse),
) -> PaginatedRecordsResponse:
    params: dict[str, Any] = {"city": city, "limit": limit, "offset": offset}
    total_df = wh.query_dataframe(
        "SELECT COUNT(*) AS cnt FROM fact_weather w "
        "JOIN dim_city c ON w.city_id = c.city_id "
        "WHERE (:city IS NULL OR LOWER(c.city) = LOWER(:city))",
        params,
    )
    total = int(total_df.iloc[0]["cnt"])
    df = wh.query_dataframe(
        "SELECT c.city, c.country, w.observation_time_utc, w.temperature_c, w.apparent_temperature_c, "
        "w.relative_humidity_pct, w.precipitation_mm, w.rain_mm, w.wind_speed_kmh, "
        "w.wind_direction_deg, w.weather_condition, w.record_type "
        "FROM fact_weather w "
        "JOIN dim_city c ON w.city_id = c.city_id "
        "WHERE (:city IS NULL OR LOWER(c.city) = LOWER(:city)) "
        "ORDER BY w.observation_time_utc DESC, c.city "
        "LIMIT :limit OFFSET :offset",
        params,
    )
    return PaginatedRecordsResponse(
        pagination=PaginationMeta(total=total, limit=limit, offset=offset),
        items=_serialize_rows(df),
    )


@router.get("/air-quality", response_model=PaginatedRecordsResponse)
def get_air_quality(
    city: str | None = Query(default=None, max_length=80),
    limit: int = Query(default=50, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    wh: WarehouseManager = Depends(get_warehouse),
) -> PaginatedRecordsResponse:
    params: dict[str, Any] = {"city": city, "limit": limit, "offset": offset}
    total_df = wh.query_dataframe(
        "SELECT COUNT(*) AS cnt FROM fact_air_quality a "
        "JOIN dim_city c ON a.city_id = c.city_id "
        "WHERE (:city IS NULL OR LOWER(c.city) = LOWER(:city))",
        params,
    )
    total = int(total_df.iloc[0]["cnt"])
    df = wh.query_dataframe(
        "SELECT c.city, c.country, a.observation_time_utc, a.pm2_5, a.pm10, "
        "a.us_aqi, a.us_aqi_category, a.european_aqi, a.european_aqi_category, "
        "a.nitrogen_dioxide, a.ozone, a.carbon_monoxide, a.sulphur_dioxide "
        "FROM fact_air_quality a "
        "JOIN dim_city c ON a.city_id = c.city_id "
        "WHERE (:city IS NULL OR LOWER(c.city) = LOWER(:city)) "
        "ORDER BY a.observation_time_utc DESC, c.city "
        "LIMIT :limit OFFSET :offset",
        params,
    )
    return PaginatedRecordsResponse(
        pagination=PaginationMeta(total=total, limit=limit, offset=offset),
        items=_serialize_rows(df),
    )


@router.get("/alerts", response_model=PaginatedRecordsResponse)
def get_alerts(
    status: str | None = Query(default=None, pattern="^(OPEN|ACKNOWLEDGED|ESCALATED|RESOLVED)$"),
    limit: int = Query(default=50, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    wh: WarehouseManager = Depends(get_warehouse),
) -> PaginatedRecordsResponse:
    params: dict[str, Any] = {"status": status, "limit": limit, "offset": offset}
    total = int(
        wh.query_dataframe(
            "SELECT COUNT(*) AS cnt FROM fact_environmental_alerts al WHERE (:status IS NULL OR al.status = :status)",
            params,
        ).iloc[0]["cnt"]
    )
    df = wh.query_dataframe(
        "SELECT al.alert_id, c.city, c.country, al.metric, al.current_value, al.threshold_value, "
        "al.severity, al.status, al.acknowledged, al.root_cause, "
        "al.triggered_at_utc, al.last_seen_at_utc, al.resolved_at_utc "
        "FROM fact_environmental_alerts al "
        "JOIN dim_city c ON al.city_id = c.city_id "
        "WHERE (:status IS NULL OR al.status = :status) "
        "ORDER BY al.last_seen_at_utc DESC, al.alert_id DESC "
        "LIMIT :limit OFFSET :offset",
        params,
    )
    return PaginatedRecordsResponse(
        pagination=PaginationMeta(total=total, limit=limit, offset=offset),
        items=_serialize_rows(df),
    )


@router.get("/environmental-risk", response_model=RiskResponse)
def get_environmental_risk(wh: WarehouseManager = Depends(get_warehouse)) -> RiskResponse:
    df = wh.query_dataframe(
        "SELECT r.city_id, c.city, c.country, c.region, r.computed_at_utc, "
        "r.us_aqi_score, r.pm25_score, r.pm10_score, "
        "r.temperature_extreme_score, r.rainfall_anomaly_score, "
        "r.composite_risk_score, r.risk_band, r.explanation "
        "FROM fact_environmental_risk r "
        "JOIN dim_city c ON r.city_id = c.city_id "
        "ORDER BY r.composite_risk_score DESC"
    )
    items = _serialize_rows(df)
    return RiskResponse(count=len(items), items=items)


@router.get("/pipeline-status", response_model=PipelineStatusResponse)
def get_pipeline_status(wh: WarehouseManager = Depends(get_warehouse)) -> PipelineStatusResponse:
    df = wh.query_dataframe(
        "SELECT run_id, started_at_utc, completed_at_utc, duration_seconds, status, "
        "successful_cities, failed_cities, records_processed, records_rejected, avg_api_latency_ms "
        "FROM pipeline_runs ORDER BY started_at_utc DESC LIMIT 20"
    )
    rows = _serialize_rows(df)
    return PipelineStatusResponse(latest_run=rows[0] if rows else None, recent_runs=rows)


@router.get("/data-quality", response_model=DataQualityResponse)
def get_data_quality(wh: WarehouseManager = Depends(get_warehouse)) -> DataQualityResponse:
    df = wh.query_dataframe(
        "SELECT dq_id, run_id, checked_at_utc, completeness_score, uniqueness_score, "
        "validity_score, freshness_score, referential_integrity_score, "
        "overall_dq_score, expected_records, received_records, "
        "rejected_records, duplicate_records, missing_fields_count "
        "FROM data_quality_reports ORDER BY checked_at_utc DESC LIMIT 20"
    )
    rows = _serialize_rows(df)
    return DataQualityResponse(latest_report=rows[0] if rows else None, history=rows)
