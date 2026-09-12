from datetime import UTC, datetime

import pytest

from app.core.security import (
    TokenError,
    create_access_token,
    decode_access_token,
    hash_password,
    verify_password,
)


def test_hash_password_produces_verifiable_hash() -> None:
    password = "correct horse battery staple"
    hashed = hash_password(password)

    assert hashed != password
    assert verify_password(password, hashed)
    assert not verify_password("wrong password", hashed)


def test_create_and_decode_access_token_round_trips_subject() -> None:
    subject = "11111111-1111-1111-1111-111111111111"

    token, expires_at = create_access_token(subject=subject)

    assert expires_at > datetime.now(UTC)
    assert decode_access_token(token) == subject


def test_decode_access_token_rejects_garbage_token() -> None:
    with pytest.raises(TokenError):
        decode_access_token("not-a-real-token")
