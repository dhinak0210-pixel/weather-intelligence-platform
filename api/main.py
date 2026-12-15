"""FastAPI entrypoint for Weather Intelligence & Environmental Risk Platform."""

from __future__ import annotations

from fastapi import FastAPI

from api.routes.environmental import router as v1_router
from api.schemas.responses import HealthResponse
from ingestion.config import load_platform_config
from monitoring.health_check import get_platform_health
from warehouse.warehouse_manager import WarehouseManager

app = FastAPI(
    title="Weather Intelligence & Environmental Risk Analytics API",
    version="2.0.0",
    description="Enterprise weather, air quality, composite risk, alert lifecycle, and data quality endpoints.",
)

app.include_router(v1_router)


@app.get("/health", response_model=HealthResponse, tags=["Platform Health"])
def health() -> HealthResponse:
    cfg = load_platform_config()
    wh = WarehouseManager(cfg=cfg)
    if not wh.health_check():
        wh = WarehouseManager(database_url=f"sqlite:///{cfg.sqlite_fallback_path}", cfg=cfg)
    return HealthResponse(**get_platform_health(cfg=cfg, warehouse=wh))
