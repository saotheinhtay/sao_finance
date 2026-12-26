"""Structured request logging and low-cardinality Prometheus metrics."""
import json
import logging
import time
import uuid

from prometheus_client import Counter, Histogram

HTTP_REQUESTS = Counter(
    "sao_http_requests_total",
    "Total HTTP requests handled by the SAO Finance API.",
    ("method", "route", "status"),
)
HTTP_REQUEST_DURATION = Histogram(
    "sao_http_request_duration_seconds",
    "HTTP request duration in seconds.",
    ("method", "route"),
)


class JsonLogFormatter(logging.Formatter):
    """Emit structured JSON without request bodies, credentials, or query strings."""

    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "timestamp": self.formatTime(record, datefmt="%Y-%m-%dT%H:%M:%S"),
            "level": record.levelname.lower(),
            "logger": record.name,
            "message": record.getMessage(),
        }
        for key in ("event", "request_id", "method", "route", "status_code", "duration_ms"):
            value = getattr(record, key, None)
            if value is not None:
                payload[key] = value
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload, separators=(",", ":"), ensure_ascii=False)


def configure_logging() -> None:
    handler = logging.StreamHandler()
    handler.setFormatter(JsonLogFormatter())
    root = logging.getLogger()
    root.handlers.clear()
    root.addHandler(handler)
    root.setLevel(logging.INFO)


def request_id(value: str | None) -> str:
    """Accept only a UUID-shaped caller ID; otherwise generate a safe correlation ID."""
    try:
        return str(uuid.UUID(value)) if value else str(uuid.uuid4())
    except (ValueError, AttributeError, TypeError):
        return str(uuid.uuid4())


def record_http_request(method: str, route: str, status_code: int, duration: float) -> None:
    HTTP_REQUESTS.labels(method=method, route=route, status=str(status_code)).inc()
    HTTP_REQUEST_DURATION.labels(method=method, route=route).observe(duration)
