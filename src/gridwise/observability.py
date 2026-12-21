"""Request observability: request ids, access logging, and in-process metrics."""

import logging
import uuid
from collections.abc import Awaitable, Callable
from contextvars import ContextVar
from threading import Lock
from time import perf_counter

from fastapi import Request, Response

logger = logging.getLogger("gridwise.http")

REQUEST_ID_HEADER = "X-Request-ID"

_request_id: ContextVar[str | None] = ContextVar("request_id", default=None)


def current_request_id() -> str | None:
    return _request_id.get()


class Metrics:
    """Thread-safe in-process counters and latency totals."""

    def __init__(self) -> None:
        self._lock = Lock()
        self._counters: dict[str, int] = {}
        self._duration_total_ms = 0.0
        self._duration_count = 0

    def increment(self, name: str, amount: int = 1) -> None:
        with self._lock:
            self._counters[name] = self._counters.get(name, 0) + amount

    def observe_ms(self, milliseconds: float) -> None:
        with self._lock:
            self._duration_total_ms += milliseconds
            self._duration_count += 1

    def snapshot(self) -> dict[str, float]:
        with self._lock:
            data: dict[str, float] = {name: float(value) for name, value in self._counters.items()}
            if self._duration_count:
                data["http_request_duration_ms_avg"] = (
                    self._duration_total_ms / self._duration_count
                )
            return data

    def render_prometheus(self) -> str:
        lines = [f"{name} {value}" for name, value in sorted(self.snapshot().items())]
        return "\n".join(lines) + "\n"


metrics = Metrics()

NextCall = Callable[[Request], Awaitable[Response]]


async def observability_middleware(request: Request, call_next: NextCall) -> Response:
    request_id = request.headers.get(REQUEST_ID_HEADER) or str(uuid.uuid4())
    token = _request_id.set(request_id)
    started = perf_counter()
    try:
        response = await call_next(request)
    except Exception:
        metrics.increment("http_errors_total")
        raise
    finally:
        _request_id.reset(token)

    elapsed_ms = (perf_counter() - started) * 1000
    metrics.increment("http_requests_total")
    metrics.observe_ms(elapsed_ms)
    response.headers[REQUEST_ID_HEADER] = request_id
    logger.info(
        "request method=%s path=%s status=%s duration_ms=%.1f request_id=%s",
        request.method,
        request.url.path,
        response.status_code,
        elapsed_ms,
        request_id,
    )
    return response
