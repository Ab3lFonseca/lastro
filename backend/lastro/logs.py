import logging
import sys
from collections.abc import MutableMapping
from typing import Any

import structlog

_SENSITIVE = {"password", "token", "authorization", "cookie", "secret"}


def _redact(_logger, _method, event: MutableMapping[str, Any]) -> MutableMapping[str, Any]:
    for key in event:
        if any(word in key.lower() for word in _SENSITIVE):
            event[key] = "[oculto]"
    return event


def configure_logging(level: str = "INFO") -> None:
    logging.basicConfig(level=level, stream=sys.stdout, format="%(message)s")
    # httpx registra a URL inteira em INFO; mantemos só avisos para não vazar parâmetros.
    logging.getLogger("httpx").setLevel(logging.WARNING)
    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            structlog.processors.add_log_level,
            structlog.processors.TimeStamper(fmt="iso", utc=True),
            _redact,
            structlog.processors.format_exc_info,
            structlog.processors.JSONRenderer(ensure_ascii=False),
        ],
        wrapper_class=structlog.make_filtering_bound_logger(logging.getLevelNamesMapping()[level]),
        cache_logger_on_first_use=True,
    )


log = structlog.get_logger("lastro")
