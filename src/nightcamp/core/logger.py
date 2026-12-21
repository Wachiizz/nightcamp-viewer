"""Logging setup shared by the worker, hub and tests."""

from __future__ import annotations

import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path

from .config import LoggingSettings

_FORMAT = "%(asctime)s | %(levelname)-7s | %(name)s | %(message)s"


def setup_logging(settings: LoggingSettings, logs_dir: Path) -> logging.Logger:
    """Configure the ``nightcamp`` logger with rotating UTF-8 file output."""

    logger = logging.getLogger("nightcamp")
    logger.setLevel(getattr(logging, settings.level, logging.INFO))
    logger.propagate = False
    for handler in list(logger.handlers):
        logger.removeHandler(handler)
        try:
            handler.close()
        except OSError:
            pass
    formatter = logging.Formatter(_FORMAT)
    if settings.console:
        console = logging.StreamHandler()
        console.setFormatter(formatter)
        console.setLevel(getattr(logging, settings.level, logging.INFO))
        logger.addHandler(console)
    try:
        logs_dir.mkdir(parents=True, exist_ok=True)
        file_handler = RotatingFileHandler(
            logs_dir / settings.file,
            maxBytes=settings.max_bytes,
            backupCount=settings.backup_count,
            encoding="utf-8",
        )
        file_handler.setFormatter(formatter)
        file_handler.setLevel(getattr(logging, settings.level, logging.INFO))
        logger.addHandler(file_handler)
    except OSError as exc:
        if not logger.handlers:
            logger.addHandler(logging.NullHandler())
        logger.warning("เปิด log file ไม่ได้: %s", exc)
    return logger


def get_logger(name: str = "nightcamp") -> logging.Logger:
    return logging.getLogger(name if name.startswith("nightcamp") else f"nightcamp.{name}")


__all__ = ["get_logger", "setup_logging"]

