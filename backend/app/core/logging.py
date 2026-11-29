"""Structured logging configuration for HEVIKA AI."""

import logging
import os
import sys
from pathlib import Path


class Formatter(logging.Formatter):
    """Custom formatter with clean structured log output."""

    def format(self, record: logging.LogRecord) -> str:
        # Standard structured timestamp and message
        return super().format(record)


def setup_logging(log_level: str = "INFO", log_file: str | None = None) -> None:
    """Configure root logger with console and optional file handlers."""
    level = getattr(logging, log_level.upper(), logging.INFO)

    # Format: [2026-11-25 23:18:00] [INFO] [app.main] Log message
    fmt = "[%(asctime)s] [%(levelname)s] [%(name)s] %(message)s"
    datefmt = "%Y-%m-%d %H:%M:%S"
    formatter = logging.Formatter(fmt=fmt, datefmt=datefmt)

    root_logger = logging.getLogger()
    root_logger.setLevel(level)

    # Avoid duplicate handlers if setup_logging is called multiple times
    if not root_logger.handlers and sys.stdout is not None:
        console_handler = logging.StreamHandler(sys.stdout)
        console_handler.setLevel(level)
        console_handler.setFormatter(formatter)
        root_logger.addHandler(console_handler)

    if log_file:
        try:
            log_path = Path(log_file)
            if not log_path.is_absolute() and getattr(sys, "frozen", False):
                appdata = os.environ.get("APPDATA")
                if appdata:
                    log_path = Path(appdata) / "HEVIKA" / log_path
            log_path.parent.mkdir(parents=True, exist_ok=True)
            file_handler = logging.FileHandler(str(log_path), encoding="utf-8")
            file_handler.setLevel(level)
            file_handler.setFormatter(formatter)
            root_logger.addHandler(file_handler)
        except Exception as e:
            root_logger.warning(f"Could not initialize file logger at {log_file}: {e}")

    # Silence overly verbose external libraries
    logging.getLogger("uvicorn.access").setLevel(logging.WARNING)


def get_logger(name: str) -> logging.Logger:
    """Return a logger instance for the given module name."""
    return logging.getLogger(name)
