from app.core.redis import close_redis_client, get_redis_client


async def test_client_is_cached_and_closed_cleanly() -> None:
    first = get_redis_client()

    assert get_redis_client() is first

    await close_redis_client()

    assert get_redis_client() is not first
    await close_redis_client()


async def test_closing_without_a_client_is_a_no_op() -> None:
    await close_redis_client()
    await close_redis_client()
