"""Pydantic response schemas for the Weather Intelligence REST API."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class PaginationMeta(BaseModel):
    total: int
    limit: int
    offset: int


class HealthResponse(BaseModel):
    status: str
    checked_at_utc: str
    database_connected: bool
    database_backend: str
    active_alerts: int
    latest_pipeline_run: dict[str, Any] | None = None


class CityItem(BaseModel):
    city_id: int
    city: str
    country: str
    region: str | None = None
    latitude: float
    longitude: float
    timezone: str
    population_tier: str | None = None


class CitiesResponse(BaseModel):
    count: int
    items: list[CityItem]


class PaginatedRecordsResponse(BaseModel):
    pagination: PaginationMeta
    items: list[dict[str, Any]]


class RiskResponse(BaseModel):
    disclaimer: str = Field(
        default="Analytical composite environmental risk index (0-100); not an official medical or government index."
    )
    count: int
    items: list[dict[str, Any]]


class PipelineStatusResponse(BaseModel):
    latest_run: dict[str, Any] | None = None
    recent_runs: list[dict[str, Any]]


class DataQualityResponse(BaseModel):
    latest_report: dict[str, Any] | None = None
    history: list[dict[str, Any]]
