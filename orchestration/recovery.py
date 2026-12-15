"""Safe recovery utilities: Bronze replay to Silver/Gold/Warehouse and failed-city retries."""

from __future__ import annotations

from pathlib import Path

from ingestion.config import PlatformConfig, load_cities, load_platform_config
from ingestion.ingestion_manager import PipelineRunResult, run_incremental_ingestion
from storage.gold.gold_builder import build_gold_layer
from storage.silver.silver_processor import SilverBatchStats, process_bronze_files_to_silver
from warehouse.warehouse_manager import WarehouseManager


def replay_bronze_to_warehouse(
    *,
    cfg: PlatformConfig | None = None,
    database_url: str | None = None,
) -> dict[str, object]:
    """Reprocess all immutable Bronze JSON files into Silver, Gold, and Warehouse idempotently."""
    config = cfg or load_platform_config()
    bronze_files = sorted(Path(config.bronze_dir).rglob("*.json"))
    if not bronze_files:
        return {"bronze_files": 0, "silver": None, "warehouse": {}}

    silver_stats: SilverBatchStats = process_bronze_files_to_silver(bronze_files, config)
    build_gold_layer(config)
    wh = WarehouseManager(database_url=database_url, cfg=config)
    wh_counts = wh.load_gold_to_warehouse()
    return {
        "bronze_files": len(bronze_files),
        "silver": silver_stats,
        "warehouse": wh_counts,
    }


def retry_specific_cities(
    city_names: list[str],
    *,
    cfg: PlatformConfig | None = None,
) -> PipelineRunResult:
    """Safely re-run incremental ingestion only for a subset of failed cities."""
    config = cfg or load_platform_config()
    wanted = {name.strip().lower() for name in city_names}
    subset = [c for c in load_cities(config.cities_csv_path) if c.city.lower() in wanted]
    if not subset:
        raise ValueError(f"No matching cities found for recovery: {city_names}")
    return run_incremental_ingestion(cfg=config, cities=subset)
