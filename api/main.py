"""FastAPI entrypoint for Weather Intelligence & Environmental Risk Platform."""

from __future__ import annotations

import threading
import time
from collections import defaultdict, deque

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from api.routes.environmental import router as v1_router
from api.schemas.responses import HealthResponse
from ingestion.config import load_platform_config
from monitoring.health_check import get_platform_health
from warehouse.warehouse_manager import WarehouseManager

_cfg = load_platform_config()

app = FastAPI(
    title="Weather Intelligence & Environmental Risk Analytics API",
    version="2.0.0",
    description="Enterprise weather, air quality, composite risk, alert lifecycle, and data quality endpoints.",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=list(_cfg.cors_origins),
    allow_credentials=False,
    allow_methods=["GET"],
    allow_headers=["X-API-Key", "Content-Type"],
)

_RATE_BUCKETS: dict[str, deque[float]] = defaultdict(deque)
_RATE_LOCK = threading.Lock()


@app.middleware("http")
async def rate_limit_middleware(request: Request, call_next):
    """Apply a sliding 60-second per-IP rate limit on /api/v1/* endpoints."""
    if request.url.path.startswith("/api/v1"):
        limit = load_platform_config().rate_limit_per_minute
        if limit > 0:
            client_ip = request.client.host if request.client else "unknown"
            now = time.monotonic()
            with _RATE_LOCK:
                bucket = _RATE_BUCKETS[client_ip]
                while bucket and now - bucket[0] >= 60.0:
                    bucket.popleft()
                if len(bucket) >= limit:
                    return JSONResponse(
                        status_code=429,
                        content={"detail": "Rate limit exceeded. Try again later."},
                        headers={"Retry-After": "60"},
                    )
                bucket.append(now)
    return await call_next(request)


app.include_router(v1_router)


@app.get("/health", response_model=HealthResponse, tags=["Platform Health"])
def health() -> HealthResponse:
    cfg = load_platform_config()
    wh = WarehouseManager(cfg=cfg)
    if not wh.health_check():
        wh = WarehouseManager(database_url=f"sqlite:///{cfg.sqlite_fallback_path}", cfg=cfg)
    return HealthResponse(**get_platform_health(cfg=cfg, warehouse=wh))
