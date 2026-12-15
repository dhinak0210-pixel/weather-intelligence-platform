"""Structured logging configuration with secret redaction and run_id correlation."""

from __future__ import annotations

import logging
import re
import time
from pathlib import Path

_SECRET_PATTERN = re.compile(r"(://[^:\s]+:)([^@\s]+)(@)")


class RedactingFormatter(logging.Formatter):
    """Formatter that masks credentials embedded in URLs or connection strings."""

    def format(self, record: logging.LogRecord) -> str:
        rendered = super().format(record)
        return _SECRET_PATTERN.sub(r"\1***\3", rendered)


def get_platform_logger(
    name: str,
    *,
    log_file: Path | None = None,
    level: int = logging.INFO,
) -> logging.Logger:
    """Create or retrieve a UTC logger writing to stdout and optional log file."""
    logger = logging.getLogger(name)
    logger.setLevel(level)

    formatter = RedactingFormatter(
        "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
        datefmt="%Y-%m-%dT%H:%M:%SZ",
    )
    formatter.converter = time.gmtime

    if not any(
        isinstance(h, logging.StreamHandler) and not isinstance(h, logging.FileHandler) for h in logger.handlers
    ):
        stream_handler = logging.StreamHandler()
        stream_handler.setFormatter(formatter)
        logger.addHandler(stream_handler)

    if log_file is not None:
        resolved = Path(log_file).resolve()
        resolved.parent.mkdir(parents=True, exist_ok=True)
        existing_files = [h for h in logger.handlers if isinstance(h, logging.FileHandler)]
        if not existing_files or Path(existing_files[0].baseFilename).resolve() != resolved:
            for old in existing_files:
                logger.removeHandler(old)
                old.close()
            fh = logging.FileHandler(resolved, encoding="utf-8")
            fh.setFormatter(formatter)
            logger.addHandler(fh)

    logger.propagate = False
    return logger
