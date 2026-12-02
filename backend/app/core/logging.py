"""Structured logging configuration with rotation and secret redaction for HEVIKA AI."""

import logging
from logging.handlers import RotatingFileHandler
import os
import re
import sys
from pathlib import Path
from typing import Tuple


_REDACTION_PATTERNS: Tuple[Tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"(?i)(authorization\s*[:=]\s*bearer\s+)[A-Za-z0-9._\-]+"), r"\1[REDACTED]"),
    (re.compile(r"(?i)\bbearer\s+[A-Za-z0-9._\-]{10,}"), "Bearer [REDACTED]"),
    (re.compile(r"\bhevika_usr_[A-Za-z0-9_\-]{8,}"), "hevika_usr_[REDACTED]"),
    (re.compile(r"\bhvk_adm_[A-Za-z0-9_\-]{8,}"), "hvk_adm_[REDACTED]"),
    (re.compile(r"\bhvk_dev_[A-Za-z0-9_\-]{8,}"), "hvk_dev_[REDACTED]"),
    (re.compile(r"\bHVK-[A-Z0-9]{4}(?:-[A-Z0-9]{4}){2,}"), "HVK-[REDACTED_CODE]"),
    (re.compile(r"\bgsk_[A-Za-z0-9_\-]{8,}"), "gsk_[REDACTED]"),
    (re.compile(r"\b(?:ghp|gho|ghu|ghs)_[A-Za-z0-9]{10,}"), "[REDACTED_GH_TOKEN]"),
    (re.compile(r"\bAKIA[0-9A-Z]{16}\b"), "[REDACTED_AWS_KEY]"),
    (re.compile(r"\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{6,}"), "[REDACTED_JWT]"),
    (re.compile(r"(?i)(postgres(?:ql)?://[^:\s/]+:)[^@\s]+(@)"), r"\1[REDACTED]\2"),
    (re.compile(r"(?i)\b(x-admin-secret|x-hevika-shutdown-token|admin_secret|admin_bootstrap_token|bootstrap_token|admin_password|access_code_pepper|shutdown_token|auth_token|access_token|refresh_token|registration_code|access_code|code|password|passwd|api_key)\b(\s*[:=]\s*[\"']?)([^\s,;\"'\}]+)"), r"\1\2[REDACTED]"),
    (re.compile(r"(?i)\bPIN\s+\d{4,8}\b"), "PIN [REDACTED]"),
)


def redact_sensitive_text(text: str) -> str:
    """Redact credentials, tokens, database passwords, and neutralize CRLF log injection."""
    if not text:
        return text
    cleaned = str(text).replace("\r", "\\r").replace("\n", "\\n")
    for pattern, replacement in _REDACTION_PATTERNS:
        cleaned = pattern.sub(replacement, cleaned)
    return cleaned


class RedactingFilter(logging.Filter):
    """Logging filter that strips secrets, headers tokens, and CRLF breaks from log records."""

    def filter(self, record: logging.LogRecord) -> bool:
        try:
            rendered = record.getMessage()
            sanitized = redact_sensitive_text(rendered)
            record.msg = sanitized
            record.args = ()
            if record.exc_text:
                record.exc_text = redact_sensitive_text(record.exc_text)
        except Exception:
            pass
        return True


class Formatter(logging.Formatter):
    """Custom formatter with clean structured log output."""

    def format(self, record: logging.LogRecord) -> str:
        formatted = super().format(record)
        return redact_sensitive_text(formatted)


def setup_logging(log_level: str = "INFO", log_file: str | None = None) -> None:
    """Configure root logger with console, rotation, and redaction filters."""
    level = getattr(logging, log_level.upper(), logging.INFO)

    fmt = "[%(asctime)s] [%(levelname)s] [%(name)s] %(message)s"
    datefmt = "%Y-%m-%d %H:%M:%S"
    formatter = Formatter(fmt=fmt, datefmt=datefmt)
    redacting_filter = RedactingFilter()

    root_logger = logging.getLogger()
    root_logger.setLevel(level)

    if not any(isinstance(f, RedactingFilter) for f in root_logger.filters):
        root_logger.addFilter(redacting_filter)

    if not any(isinstance(h, logging.StreamHandler) and not isinstance(h, RotatingFileHandler) for h in root_logger.handlers) and sys.stdout is not None:
        console_handler = logging.StreamHandler(sys.stdout)
        console_handler.setLevel(level)
        console_handler.setFormatter(formatter)
        console_handler.addFilter(redacting_filter)
        root_logger.addHandler(console_handler)

    if log_file:
        try:
            log_path = Path(log_file)
            if not log_path.is_absolute() and getattr(sys, "frozen", False):
                appdata = os.environ.get("APPDATA")
                if appdata:
                    log_path = Path(appdata) / "HEVIKA" / log_path
            log_path.parent.mkdir(parents=True, exist_ok=True)
            resolved_str = str(log_path.resolve())
            already_attached = any(
                isinstance(h, RotatingFileHandler) and os.path.normcase(getattr(h, "baseFilename", "")) == os.path.normcase(resolved_str)
                for h in root_logger.handlers
            )
            if not already_attached:
                file_handler = RotatingFileHandler(
                    resolved_str,
                    maxBytes=5 * 1024 * 1024,
                    backupCount=3,
                    encoding="utf-8",
                )
                file_handler.setLevel(level)
                file_handler.setFormatter(formatter)
                file_handler.addFilter(redacting_filter)
                root_logger.addHandler(file_handler)
        except Exception as e:
            root_logger.warning(f"Could not initialize file logger: {e}")

    # Silence overly verbose external libraries
    logging.getLogger("uvicorn.access").setLevel(logging.WARNING)
    logging.getLogger("httpx").setLevel(logging.WARNING)


def get_logger(name: str) -> logging.Logger:
    """Return a logger instance for the given module name."""
    return logging.getLogger(name)
