"""Automated ingestion scheduler with overlap protection and structured logging."""

from __future__ import annotations

import argparse
import logging
import signal
import sys
import threading
import time
from collections.abc import Callable

import schedule

from scripts.common import AppConfig, get_logger, load_config, utc_now_iso
from scripts.ingest import IngestionSummary, run_ingestion

_JOB_LOCK = threading.Lock()


def execute_scheduled_job(
    *,
    config: AppConfig | None = None,
    logger: logging.Logger | None = None,
    post_ingest_hook: Callable[[IngestionSummary], None] | None = None,
) -> IngestionSummary | None:
    """Run one ingestion cycle guarded by a non-blocking lock to prevent overlap."""
    cfg = config or load_config()
    log = logger or get_logger("scheduler", cfg.log_file_path)

    if not _JOB_LOCK.acquire(blocking=False):
        log.warning("Skipping scheduled run at %s: previous ingestion job is still active.", utc_now_iso())
        return None

    start_ts = utc_now_iso()
    log.info("Scheduled ingestion job started at %s", start_ts)
    try:
        summary = run_ingestion(config=cfg, logger=log)
        if post_ingest_hook is not None:
            post_ingest_hook(summary)
        end_ts = utc_now_iso()
        log.info(
            "Scheduled ingestion job completed at %s | status=%s | ok=%d (%s) | failed=%d (%s) | rows_inserted=%d",
            end_ts,
            summary.status,
            len(summary.successful_cities),
            ",".join(summary.successful_cities) or "none",
            len(summary.failed_cities),
            ",".join(f["city"] for f in summary.failed_cities) or "none",
            summary.total_rows_inserted,
        )
        return summary
    except Exception as exc:
        log.exception("Unhandled error in scheduled ingestion job: %s", exc)
        return None
    finally:
        _JOB_LOCK.release()


def run_scheduler(
    *,
    interval_minutes: int | None = None,
    interval_seconds: int | None = None,
    max_runs: int | None = None,
    run_immediately: bool = True,
    config: AppConfig | None = None,
    post_ingest_hook: Callable[[IngestionSummary], None] | None = None,
) -> list[IngestionSummary]:
    """Start the schedule loop for periodic ingestion (defaults to every 15 minutes)."""
    cfg = config or load_config()
    log = get_logger("scheduler", cfg.log_file_path)
    results: list[IngestionSummary] = []
    stop_requested = False

    def _handle_signal(signum: int, _frame: object) -> None:
        nonlocal stop_requested
        log.info("Received signal %s, stopping scheduler after current cycle.", signum)
        stop_requested = True

    if threading.current_thread() is threading.main_thread():
        signal.signal(signal.SIGINT, _handle_signal)
        signal.signal(signal.SIGTERM, _handle_signal)

    def _wrapped_job() -> None:
        summary = execute_scheduled_job(config=cfg, logger=log, post_ingest_hook=post_ingest_hook)
        if summary is not None:
            results.append(summary)

    scheduler = schedule.Scheduler()
    if interval_seconds is not None and interval_seconds > 0:
        scheduler.every(interval_seconds).seconds.do(_wrapped_job)
        cadence_label = f"{interval_seconds} seconds"
    else:
        mins = interval_minutes or cfg.ingest_interval_minutes
        scheduler.every(mins).minutes.do(_wrapped_job)
        cadence_label = f"{mins} minutes"

    log.info("Scheduler initialized with cadence=%s (max_runs=%s)", cadence_label, max_runs)

    if run_immediately:
        _wrapped_job()

    while not stop_requested:
        if max_runs is not None and len(results) >= max_runs:
            break
        scheduler.run_pending()
        if max_runs is not None and len(results) >= max_runs:
            break
        time.sleep(0.5)

    log.info("Scheduler exited cleanly after %d completed run(s).", len(results))
    return results


def _default_post_ingest(summary: IngestionSummary) -> None:
    """Run alert evaluation and Power BI export after ingestion when modules are ready."""
    try:
        from scripts.alert_engine import evaluate_alerts
        from scripts.export_powerbi import export_all_powerbi_tables

        evaluate_alerts()
        export_all_powerbi_tables()
    except ImportError:
        pass


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Live Weather & Air Quality Ingestion Scheduler")
    parser.add_argument("--interval-minutes", type=int, default=None, help="Run every N minutes (default 15)")
    parser.add_argument("--interval-seconds", type=int, default=None, help="Run every N seconds (useful for testing)")
    parser.add_argument("--max-runs", type=int, default=None, help="Stop automatically after N runs")
    parser.add_argument("--no-immediate", action="store_true", help="Wait for first interval before running")
    parser.add_argument(
        "--with-pipeline", action="store_true", help="Also run alerts and Power BI CSV export after each run"
    )
    args = parser.parse_args(argv)

    hook = _default_post_ingest if args.with_pipeline else None
    run_scheduler(
        interval_minutes=args.interval_minutes,
        interval_seconds=args.interval_seconds,
        max_runs=args.max_runs,
        run_immediately=not args.no_immediate,
        post_ingest_hook=hook,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
