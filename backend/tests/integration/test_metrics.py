from httpx import AsyncClient
from prometheus_client.parser import text_string_to_metric_families

from app.api.deps import get_redis
from app.main import app


class BrokenRedis:
    async def ping(self) -> bool:
        raise ConnectionError("redis down")


def _samples(body: str) -> dict[tuple[str, tuple[tuple[str, str], ...]], float]:
    return {
        (sample.name, tuple(sorted(sample.labels.items()))): sample.value
        for family in text_string_to_metric_families(body)
        for sample in family.samples
    }


def _value(body: str, name: str, **labels: str) -> float:
    return _samples(body).get((name, tuple(sorted(labels.items()))), 0.0)


async def test_metrics_endpoint_exposes_prometheus_format(client: AsyncClient) -> None:
    response = await client.get("/metrics")

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/plain")
    assert "veritas_http_requests_total" in response.text


async def test_metrics_endpoint_is_hidden_from_openapi(client: AsyncClient) -> None:
    schema = (await client.get("/openapi.json")).json()

    assert "/metrics" not in schema["paths"]


async def test_dependency_gauge_reports_up(client: AsyncClient) -> None:
    body = (await client.get("/metrics")).text

    assert _value(body, "veritas_dependency_up", dependency="database") == 1.0
    assert _value(body, "veritas_dependency_up", dependency="redis") == 1.0


async def test_dependency_gauge_reports_down_when_redis_fails(client: AsyncClient) -> None:
    app.dependency_overrides[get_redis] = lambda: BrokenRedis()

    body = (await client.get("/metrics")).text

    assert _value(body, "veritas_dependency_up", dependency="redis") == 0.0


async def test_requests_are_counted_by_route_template_not_raw_path(client: AsyncClient) -> None:
    before = _value(
        (await client.get("/metrics")).text,
        "veritas_http_requests_total",
        method="GET",
        route="/system/live",
        status="200",
    )

    await client.get("/system/live")
    await client.get("/system/live")
    after = _value(
        (await client.get("/metrics")).text,
        "veritas_http_requests_total",
        method="GET",
        route="/system/live",
        status="200",
    )

    assert after - before == 2


async def test_unknown_paths_do_not_create_unbounded_label_values(client: AsyncClient) -> None:
    await client.get("/no/such/path/12345")

    body = (await client.get("/metrics")).text

    assert "/no/such/path/12345" not in body
    assert (
        _value(body, "veritas_http_requests_total", method="GET", route="unmatched", status="404")
        >= 1
    )


async def test_failed_login_increments_auth_event_counter(client: AsyncClient) -> None:
    before = _value(
        (await client.get("/metrics")).text, "veritas_auth_events_total", event="login_failed"
    )

    await client.post("/auth/login", json={"email": "nobody@veritascorp.com", "password": "x"})
    after = _value(
        (await client.get("/metrics")).text, "veritas_auth_events_total", event="login_failed"
    )

    assert after - before == 1
