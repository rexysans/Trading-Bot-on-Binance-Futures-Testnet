"""
utils/logger.py
===============
Rotating JSON-formatted file logger for API audit trails.

Every log record is emitted as a single-line JSON object so that logs can
be ingested by any structured-logging tool (e.g. CloudWatch, ELK stack).
"""

from __future__ import annotations

import json
import logging
import logging.handlers
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


# ---------------------------------------------------------------------------
# Directory configuration
# ---------------------------------------------------------------------------

_LOGS_DIR: Path = Path(__file__).resolve().parent.parent / "logs"
_LOGS_DIR.mkdir(parents=True, exist_ok=True)

_LOG_FILE: Path = _LOGS_DIR / "trading_bot.log"
_MAX_BYTES: int = 10 * 1024 * 1024  # 10 MB per file
_BACKUP_COUNT: int = 5  # keep 5 rotated files


# ---------------------------------------------------------------------------
# JSON formatter
# ---------------------------------------------------------------------------


class _JsonFormatter(logging.Formatter):
    """Emit each log record as a single-line JSON string."""

    def format(self, record: logging.LogRecord) -> str:  # noqa: D102
        payload: dict[str, Any] = {
            "timestamp": datetime.fromtimestamp(
                record.created, tz=timezone.utc
            ).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "module": record.module,
            "function": record.funcName,
            "line": record.lineno,
            "message": record.getMessage(),
        }
        # Attach any extra structured fields passed via log's `extra` kwarg.
        for key, value in record.__dict__.items():
            if key not in logging.LogRecord.__dict__ and key not in payload:
                payload[key] = value

        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)

        return json.dumps(payload, default=str)


# ---------------------------------------------------------------------------
# Public factory
# ---------------------------------------------------------------------------


def get_logger(name: str = "trading_bot") -> logging.Logger:
    """
    Return a logger that writes JSON records to a rotating file.

    Parameters
    ----------
    name:
        Logger namespace; defaults to ``"trading_bot"``.

    Returns
    -------
    logging.Logger
        Configured logger instance.

    Example
    -------
    >>> log = get_logger(__name__)
    >>> log.info("Order placed", extra={"order_id": 12345})
    """
    logger = logging.getLogger(name)

    # Prevent duplicate handlers when the function is called multiple times.
    if logger.handlers:
        return logger

    logger.setLevel(logging.DEBUG)

    handler = logging.handlers.RotatingFileHandler(
        _LOG_FILE,
        maxBytes=_MAX_BYTES,
        backupCount=_BACKUP_COUNT,
        encoding="utf-8",
    )
    handler.setLevel(logging.DEBUG)
    handler.setFormatter(_JsonFormatter())

    logger.addHandler(handler)
    logger.propagate = False  # Do NOT bubble up to the root logger.
    return logger
