"""Non-overlapping enterprise pipeline scheduler (15-minute default cadence)."""

from __future__ import annotations

import argparse
import signal
import sys
import threading
import time

import schedule

from ingestion.config import PlatformConfig, load_platform_config
from monitoring.logging_config import get_platform_logger
from orchestration.pipeline import run_full_platform_pipeline

_RUN_LOCK = threading.Lock()


def trigger_locked_cycle(cfg: PlatformConfig | None = None) -> dict | None:
    """Run one full pipeline cycle guarded against concurrent overlap."""
    config = cfg or load_platform_config()
    log = get_platform_logger("orchestration.scheduler", log_file=config.log_file_path)
    if not _RUN_LOCK.acquire(blocking=False):
        log.warning("Skipping scheduled cycle: previous pipeline cycle still running.")
        return None
    try:
        return run_full_platform_pipeline(cfg=config)
    finally:
        _RUN_LOCK.release()


def start_scheduler(
    *,
    interval_minutes: int | None = None,
    interval_seconds: int | None = None,
    max_runs: int | None = None,
    run_immediately: bool = True,
) -> list[dict]:
    """Start periodic pipeline scheduling."""
    cfg = load_platform_config()
    log = get_platform_logger("orchestration.scheduler", log_file=cfg.log_file_path)
    results: list[dict] = []
    stop_flag = False

    def _on_signal(signum: int, _frame: object) -> None:
        nonlocal stop_flag
        log.info("Received signal %s; shutting down scheduler cleanly.", signum)
        stop_flag = True

    if threading.current_thread() is threading.main_thread():
        signal.signal(signal.SIGINT, _on_signal)
        signal.signal(signal.SIGTERM, _on_signal)

    def _job() -> None:
        res = trigger_locked_cycle(cfg)
        if res is not None:
            results.append(res)

    sched = schedule.Scheduler()
    if interval_seconds and interval_seconds > 0:
        sched.every(interval_seconds).seconds.do(_job)
    else:
        sched.every(interval_minutes or cfg.schedule_interval_minutes).minutes.do(_job)

    if run_immediately:
        _job()

    while not stop_flag:
        if max_runs is not None and len(results) >= max_runs:
            break
        sched.run_pending()
        if max_runs is not None and len(results) >= max_runs:
            break
        time.sleep(0.5)

    return results


if __name__ == "__main__":
    p = argparse.ArgumentParser(description="Enterprise Weather Platform Scheduler")
    p.add_argument("--interval-minutes", type=int, default=None)
    p.add_argument("--interval-seconds", type=int, default=None)
    p.add_argument("--max-runs", type=int, default=None)
    p.add_argument("--no-immediate", action="store_true")
    args = p.parse_args()
    start_scheduler(
        interval_minutes=args.interval_minutes,
        interval_seconds=args.interval_seconds,
        max_runs=args.max_runs,
        run_immediately=not args.no_immediate,
    )
    sys.exit(0)
