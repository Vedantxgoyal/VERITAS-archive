import re
import time
import uuid
from collections.abc import Awaitable, Callable

import structlog
from fastapi import Request, Response

from app.core.metrics import HTTP_DURATION, HTTP_REQUESTS

logger = structlog.get_logger("app.request")

REQUEST_ID_HEADER = "X-Request-ID"
VALID_REQUEST_ID = re.compile(r"^[A-Za-z0-9-]{1,64}$")
QUIET_PATH_PREFIXES = ("/system/", "/metrics")
UNMATCHED_ROUTE = "unmatched"


def _resolve_request_id(request: Request) -> str:
    supplied = request.headers.get(REQUEST_ID_HEADER, "")
    return supplied if VALID_REQUEST_ID.match(supplied) else uuid.uuid4().hex


def _route_template(request: Request) -> str:
    route = request.scope.get("route")
    return getattr(route, "path", UNMATCHED_ROUTE)


def _elapsed_seconds(started: float) -> float:
    return time.perf_counter() - started


async def request_context_middleware(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    request_id = _resolve_request_id(request)
    structlog.contextvars.clear_contextvars()
    structlog.contextvars.bind_contextvars(
        request_id=request_id, method=request.method, path=request.url.path
    )

    started = time.perf_counter()
    try:
        response = await call_next(request)
    except Exception:
        elapsed = _elapsed_seconds(started)
        HTTP_REQUESTS.labels(request.method, _route_template(request), "500").inc()
        logger.exception("request_failed", duration_ms=round(elapsed * 1000, 2))
        raise

    elapsed = _elapsed_seconds(started)
    route = _route_template(request)
    HTTP_REQUESTS.labels(request.method, route, str(response.status_code)).inc()
    HTTP_DURATION.labels(request.method, route).observe(elapsed)

    response.headers[REQUEST_ID_HEADER] = request_id
    response.headers["X-Content-Type-Options"] = "nosniff"

    quiet = request.url.path.startswith(QUIET_PATH_PREFIXES)
    log = logger.debug if quiet else logger.info
    log(
        "request_completed",
        status_code=response.status_code,
        duration_ms=round(elapsed * 1000, 2),
    )
    return response
