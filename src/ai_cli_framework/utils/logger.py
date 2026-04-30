"""Logging configuration for AI CLI Framework."""

import logging
import os
import sys
import traceback
from pathlib import Path

LOG_DIR = Path.home() / ".ai_cli_logs"
LOG_FILE = LOG_DIR / "ai_cli.log"

_logger: logging.Logger | None = None


def setup_logger(level: int = logging.DEBUG) -> logging.Logger:
    global _logger

    if _logger is not None:
        return _logger

    LOG_DIR.mkdir(parents=True, exist_ok=True)

    _logger = logging.getLogger("ai_cli_framework")
    _logger.setLevel(level)

    formatter = logging.Formatter(
        fmt="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    file_handler = logging.FileHandler(LOG_FILE, encoding="utf-8")
    file_handler.setLevel(logging.DEBUG)
    file_handler.setFormatter(formatter)

    console_handler = logging.StreamHandler(sys.stderr)
    console_handler.setLevel(logging.WARNING)
    console_handler.setFormatter(formatter)

    _logger.addHandler(file_handler)
    _logger.addHandler(console_handler)

    sys.excepthook = _global_exception_hook

    _logger.info(f"Logger initialized. Log file: {LOG_FILE}")

    return _logger


def _global_exception_hook(exc_type, exc_value, exc_tb):
    if _logger:
        _logger.critical(
            "Unhandled exception",
            exc_info=(exc_type, exc_value, exc_tb)
        )
    sys.__excepthook__(exc_type, exc_value, exc_tb)


def get_logger(name: str | None = None) -> logging.Logger:
    if _logger is None:
        setup_logger()

    if name:
        return _logger.getChild(name)
    return _logger


def get_log_file_path() -> Path:
    return LOG_FILE