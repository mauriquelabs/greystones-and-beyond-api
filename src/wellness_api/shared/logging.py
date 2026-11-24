from __future__ import annotations

import logging
from contextvars import ContextVar

import structlog

from wellness_api.config import get_settings

correlation_id: ContextVar[str] = ContextVar("correlation_id", default="")


def current_request_id() -> str:
    value = correlation_id.get()
    return value or "unknown"


def configure_logging() -> None:
    level_name = get_settings().log_level.upper()
    level = getattr(logging, level_name, logging.INFO)
    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            structlog.processors.add_log_level,
            structlog.processors.TimeStamper(fmt="iso", utc=True),
            structlog.processors.JSONRenderer(),
        ],
        wrapper_class=structlog.make_filtering_bound_logger(level),
        logger_factory=structlog.PrintLoggerFactory(),
        cache_logger_on_first_use=False,
    )
