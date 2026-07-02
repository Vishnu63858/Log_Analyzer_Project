"""Centralized logging configuration for log_analyzer.

Call `configure_logging()` once from the application entry point. Library
modules just do `logging.getLogger(__name__)` as usual.
"""

from __future__ import annotations

import logging
import sys
from pathlib import Path


def configure_logging(
    level: int = logging.INFO,
    log_file: str | Path | None = "log_analyzer.log",
    verbose: bool = False,
) -> logging.Logger:
    """Configure root logging for the application.

    Args:
        level: Logging level for console output.
        log_file: If given, also log to this file at DEBUG level.
        verbose: If True, force DEBUG level on console too.

    Returns:
        The configured root logger for log_analyzer.
    """
    logger = logging.getLogger("log_analyzer")
    logger.setLevel(logging.DEBUG)
    logger.handlers.clear()

    fmt = logging.Formatter(
        "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    console_handler = logging.StreamHandler(sys.stderr)
    console_handler.setLevel(logging.DEBUG if verbose else level)
    console_handler.setFormatter(fmt)
    logger.addHandler(console_handler)

    if log_file:
        file_handler = logging.FileHandler(log_file, encoding="utf-8")
        file_handler.setLevel(logging.DEBUG)
        file_handler.setFormatter(fmt)
        logger.addHandler(file_handler)

    logger.propagate = False
    return logger
