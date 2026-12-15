"""Platform health checks for database, data freshness, and pipeline availability."""

from __future__ import annotations

import json
from typing import Any

from sqlalchemy import text

from ingestion.config import PlatformConfig, load_platform_config
from ingestion.connectors.open_meteo_connector import utc_now_iso
from warehouse.warehouse_manager import WarehouseManager


def get_platform_health(
    *,
    cfg: PlatformConfig | None = None,
    warehouse: WarehouseManager | None = None,
) -> dict[str, Any]:
    """Return structured health summary for API / CLI monitoring."""
    config = cfg or load_platform_config()
    wh = warehouse or WarehouseManager(cfg=config)

    db_ok = wh.health_check()
    latest_run = None
    active_alerts = 0
    if db_ok:
        with wh.engine.connect() as conn:
            row = (
                conn.execute(
                    text(
                        "SELECT run_id, status, completed_at_utc, duration_seconds "
                        "FROM pipeline_runs ORDER BY started_at_utc DESC LIMIT 1"
                    )
                )
                .mappings()
                .first()
            )
            if row:
                latest_run = {k: (v.isoformat() if hasattr(v, "isoformat") else v) for k, v in dict(row).items()}
            active_alerts = int(
                conn.execute(
                    text(
                        "SELECT COUNT(*) FROM fact_environmental_alerts "
                        "WHERE status IN ('OPEN', 'ACKNOWLEDGED', 'ESCALATED')"
                    )
                ).scalar_one()
            )

    health_file = config.gold_dir / "latest_pipeline_health.json"
    cached_health = json.loads(health_file.read_text(encoding="utf-8")) if health_file.exists() else None

    return {
        "status": "healthy" if db_ok else "degraded",
        "checked_at_utc": utc_now_iso(),
        "database_connected": db_ok,
        "database_backend": "postgresql" if wh.is_postgres else "sqlite",
        "active_alerts": active_alerts,
        "latest_pipeline_run": latest_run or cached_health,
    }
