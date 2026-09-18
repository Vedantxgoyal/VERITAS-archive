from prometheus_client import Counter, Gauge, Histogram

HTTP_REQUESTS = Counter(
    "veritas_http_requests_total",
    "HTTP requests by method, route template and status code",
    ["method", "route", "status"],
)
HTTP_DURATION = Histogram(
    "veritas_http_request_duration_seconds",
    "HTTP request latency by method and route template",
    ["method", "route"],
    buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0),
)
AUTH_EVENTS = Counter(
    "veritas_auth_events_total",
    "Authentication events by type",
    ["event"],
)
DEPENDENCY_UP = Gauge(
    "veritas_dependency_up",
    "Whether a backing dependency responded to a health probe (1 up, 0 down)",
    ["dependency"],
)
