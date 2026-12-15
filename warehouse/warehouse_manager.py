"""PostgreSQL (primary) and SQLite (fallback) warehouse manager with pooling & bulk upserts."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

import pandas as pd
from sqlalchemy import MetaData, Table, create_engine, text
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.engine import Engine
from sqlalchemy.exc import SQLAlchemyError

from ingestion.config import PlatformConfig, load_platform_config


class WarehouseManager:
    """Manages schema migrations, pooled connections, and idempotent star-schema loads."""

    def __init__(
        self,
        database_url: str | None = None,
        *,
        cfg: PlatformConfig | None = None,
        logger: logging.Logger | None = None,
    ) -> None:
        self.cfg = cfg or load_platform_config()
        self.database_url = database_url or self.cfg.database_url
        self.is_postgres = self.database_url.startswith("postgresql")
        self.logger = logger or logging.getLogger("warehouse.manager")

        if self.is_postgres:
            self.engine: Engine = create_engine(
                self.database_url,
                pool_size=5,
                max_overflow=10,
                pool_pre_ping=True,
                connect_args={"options": "-csearch_path=analytics,ops,public"},
                future=True,
            )
        else:
            db_file = self.database_url.replace("sqlite:///", "")
            if db_file and db_file != ":memory:":
                Path(db_file).parent.mkdir(parents=True, exist_ok=True)
            self.engine = create_engine(self.database_url, future=True)

    def health_check(self) -> bool:
        """Verify database connectivity."""
        try:
            with self.engine.connect() as conn:
                conn.execute(text("SELECT 1"))
            return True
        except SQLAlchemyError as exc:
            self.logger.error("Database health check failed: %s", exc)
            return False

    def apply_schema(self, schema_sql_path: Path | None = None) -> None:
        """Apply PostgreSQL DDL (or SQLite-adapted DDL for fallback testing)."""
        sql_path = schema_sql_path or (self.cfg.root_dir / "warehouse" / "schemas" / "001_init_schemas.sql")
        raw_sql = sql_path.read_text(encoding="utf-8")

        if self.is_postgres:
            with self.engine.begin() as conn:
                conn.execute(text(raw_sql))
        else:
            # SQLite fallback: strip Postgres schemas/BIGSERIAL/TIMESTAMPTZ keywords cleanly
            adapted = self._adapt_sql_for_sqlite(raw_sql)
            raw_conn = self.engine.raw_connection()
            try:
                raw_conn.executescript(adapted)
                raw_conn.commit()
            finally:
                raw_conn.close()

    @staticmethod
    def _adapt_sql_for_sqlite(sql_text: str) -> str:
        lines = []
        for line in sql_text.splitlines():
            if line.strip().upper().startswith("CREATE SCHEMA"):
                continue
            cleaned = (
                line.replace("analytics.", "")
                .replace("ops.", "")
                .replace("raw.", "")
                .replace("staging.", "")
                .replace("BIGSERIAL PRIMARY KEY", "INTEGER PRIMARY KEY AUTOINCREMENT")
                .replace("TIMESTAMPTZ", "TEXT")
                .replace("DOUBLE PRECISION", "REAL")
                .replace("SMALLINT", "INTEGER")
                .replace("BOOLEAN", "INTEGER")
                .replace("DATE NOT NULL", "TEXT NOT NULL")
                .replace("DEFAULT NOW()", "DEFAULT CURRENT_TIMESTAMP")
                .replace("DEFAULT FALSE", "DEFAULT 0")
            )
            lines.append(cleaned)
        return "\n".join(lines)

    def _upsert_dataframe(
        self,
        table_name: str,
        df: pd.DataFrame,
        conflict_cols: list[str],
        *,
        schema: str = "analytics",
        update_cols: list[str] | None = None,
        exclude_cols: list[str] | None = None,
    ) -> int:
        if df.empty:
            return 0

        target_schema = schema if self.is_postgres else None
        metadata = MetaData()
        table = Table(table_name, metadata, autoload_with=self.engine, schema=target_schema)
        allowed_cols = {col.name for col in table.columns} - set(exclude_cols or [])

        records: list[dict[str, Any]] = []
        for row in df.to_dict(orient="records"):
            cleaned = {}
            for k, v in row.items():
                if k not in allowed_cols:
                    continue
                if pd.isna(v):
                    cleaned[k] = None
                elif hasattr(v, "isoformat"):
                    cleaned[k] = v.isoformat()
                else:
                    cleaned[k] = v
            records.append(cleaned)

        if not records:
            return 0

        insert_fn = pg_insert if self.is_postgres else sqlite_insert
        chunk_size = 500
        total_processed = 0
        with self.engine.begin() as conn:
            for start in range(0, len(records), chunk_size):
                chunk = records[start : start + chunk_size]
                stmt = insert_fn(table).values(chunk)
                if update_cols:
                    set_map = {col: getattr(stmt.excluded, col) for col in update_cols if col in chunk[0]}
                    stmt = stmt.on_conflict_do_update(index_elements=conflict_cols, set_=set_map)
                else:
                    stmt = stmt.on_conflict_do_nothing(index_elements=conflict_cols)
                res = conn.execute(stmt)
                total_processed += max(res.rowcount or 0, 0)
        return total_processed

    def load_gold_to_warehouse(self) -> dict[str, int]:
        """Load Gold Parquet dimensions and facts idempotently into PostgreSQL/SQLite."""
        self.apply_schema()
        gold = self.cfg.gold_dir
        counts: dict[str, int] = {}

        dim_specs = [
            ("dim_city", ["city", "country"], ["region", "latitude", "longitude", "timezone", "population_tier"]),
            ("dim_date", ["date_key"], None),
            ("dim_time", ["time_key"], None),
            ("dim_pollutant", ["pollutant_code"], ["pollutant_name", "unit", "who_24h_guideline"]),
        ]
        for name, conflict_cols, update_cols in dim_specs:
            p = gold / f"{name}.parquet"
            if p.exists():
                df = pd.read_parquet(p)
                counts[name] = self._upsert_dataframe(name, df, conflict_cols, update_cols=update_cols)

        fact_specs = [
            ("fact_weather", "weather_id", ["city_id", "observation_time_utc"], None),
            ("fact_air_quality", "aq_id", ["city_id", "observation_time_utc"], None),
            (
                "fact_forecast",
                "forecast_id",
                ["city_id", "forecast_target_time_utc", "forecast_generated_at_utc"],
                ["actual_temperature_c", "actual_rain_mm", "temperature_error_c", "abs_temperature_error_c"],
            ),
        ]
        _seq_sync_sql = {
            "fact_weather": (
                "SELECT setval(pg_get_serial_sequence('analytics.fact_weather', 'weather_id'), "
                "COALESCE((SELECT MAX(weather_id) FROM analytics.fact_weather), 1), "
                "EXISTS (SELECT 1 FROM analytics.fact_weather))"
            ),
            "fact_air_quality": (
                "SELECT setval(pg_get_serial_sequence('analytics.fact_air_quality', 'aq_id'), "
                "COALESCE((SELECT MAX(aq_id) FROM analytics.fact_air_quality), 1), "
                "EXISTS (SELECT 1 FROM analytics.fact_air_quality))"
            ),
            "fact_forecast": (
                "SELECT setval(pg_get_serial_sequence('analytics.fact_forecast', 'forecast_id'), "
                "COALESCE((SELECT MAX(forecast_id) FROM analytics.fact_forecast), 1), "
                "EXISTS (SELECT 1 FROM analytics.fact_forecast))"
            ),
        }
        for name, pk_col, conflict_cols, update_cols in fact_specs:
            p = gold / f"{name}.parquet"
            if p.exists():
                if self.is_postgres:
                    with self.engine.begin() as conn:
                        conn.execute(text(_seq_sync_sql[name]))
                df = pd.read_parquet(p)
                counts[name] = self._upsert_dataframe(
                    name, df, conflict_cols, update_cols=update_cols, exclude_cols=[pk_col]
                )

        return counts

    def query_dataframe(self, sql: str, params: dict[str, Any] | None = None) -> pd.DataFrame:
        """Execute parameterized read query and return DataFrame."""
        with self.engine.connect() as conn:
            return pd.read_sql_query(text(sql), conn, params=params or {})
