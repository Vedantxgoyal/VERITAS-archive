from httpx import AsyncClient


async def test_response_carries_generated_request_id_and_security_header(
    client: AsyncClient,
) -> None:
    response = await client.get("/system/live")

    assert len(response.headers["X-Request-ID"]) == 32
    assert response.headers["X-Content-Type-Options"] == "nosniff"


async def test_valid_client_request_id_is_echoed(client: AsyncClient) -> None:
    response = await client.get("/system/live", headers={"X-Request-ID": "trace-abc-123"})

    assert response.headers["X-Request-ID"] == "trace-abc-123"


async def test_malformed_client_request_id_is_replaced(client: AsyncClient) -> None:
    response = await client.get("/system/live", headers={"X-Request-ID": "bad id\twith spaces"})

    assert response.headers["X-Request-ID"] != "bad id\twith spaces"
    assert len(response.headers["X-Request-ID"]) == 32


async def test_cors_preflight_only_allows_declared_origin(client: AsyncClient) -> None:
    allowed = await client.options(
        "/auth/login",
        headers={"Origin": "http://localhost:5173", "Access-Control-Request-Method": "POST"},
    )
    denied = await client.options(
        "/auth/login",
        headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "POST"},
    )

    assert allowed.headers["access-control-allow-origin"] == "http://localhost:5173"
    assert "access-control-allow-origin" not in denied.headers
