from datetime import UTC, datetime, timedelta

import jwt
import pytest

from app.core.config import get_settings
from app.core.security import (
    TokenError,
    burn_password_check,
    create_access_token,
    decode_access_token,
    generate_refresh_token,
    hash_password,
    hash_refresh_token,
    verify_password,
)

SUBJECT = "11111111-1111-1111-1111-111111111111"


def _forge(payload: dict, secret: str | None = None, algorithm: str = "HS256") -> str:
    return jwt.encode(payload, secret or get_settings().jwt_secret_key, algorithm=algorithm)


def test_hash_password_produces_verifiable_hash() -> None:
    hashed = hash_password("correct horse battery staple")

    assert hashed != "correct horse battery staple"
    assert verify_password("correct horse battery staple", hashed)
    assert not verify_password("wrong password", hashed)


def test_hash_password_uses_unique_salts() -> None:
    assert hash_password("same-password") != hash_password("same-password")


def test_hash_password_rejects_input_beyond_bcrypt_limit() -> None:
    with pytest.raises(ValueError):
        hash_password("x" * 73)


def test_hash_password_counts_bytes_not_characters() -> None:
    with pytest.raises(ValueError):
        hash_password("é" * 40)


def test_verify_password_returns_false_for_oversized_input() -> None:
    assert not verify_password("x" * 100, hash_password("x" * 72))


def test_verify_password_returns_false_for_malformed_hash() -> None:
    assert not verify_password("anything", "not-a-bcrypt-hash")


def test_burn_password_check_never_raises() -> None:
    burn_password_check("anything")
    burn_password_check("x" * 200)


def test_token_round_trips_claims() -> None:
    access = create_access_token(subject=SUBJECT)
    claims = decode_access_token(access.token)

    assert claims.subject == SUBJECT
    assert claims.jti == access.jti
    assert claims.expires_at > datetime.now(UTC)


def test_every_token_gets_a_unique_id() -> None:
    assert create_access_token(SUBJECT).jti != create_access_token(SUBJECT).jti


def test_token_rejects_garbage() -> None:
    with pytest.raises(TokenError):
        decode_access_token("not-a-real-token")


def test_token_rejects_expired() -> None:
    access = create_access_token(SUBJECT, expires_delta=timedelta(seconds=-1))

    with pytest.raises(TokenError):
        decode_access_token(access.token)


def test_token_rejects_wrong_signing_secret() -> None:
    now = datetime.now(UTC)
    token = _forge(
        {"sub": SUBJECT, "jti": "abc", "iat": now, "exp": now + timedelta(minutes=5)},
        secret="a-different-secret-that-is-long-enough",
    )

    with pytest.raises(TokenError):
        decode_access_token(token)


@pytest.mark.parametrize("missing", ["sub", "iat", "exp", "jti"])
def test_token_rejects_missing_required_claim(missing: str) -> None:
    now = datetime.now(UTC)
    payload = {"sub": SUBJECT, "jti": "abc", "iat": now, "exp": now + timedelta(minutes=5)}
    del payload[missing]

    with pytest.raises(TokenError):
        decode_access_token(_forge(payload))


def test_token_rejects_unsigned_none_algorithm() -> None:
    now = datetime.now(UTC)
    unsigned = jwt.encode(
        {"sub": SUBJECT, "jti": "abc", "iat": now, "exp": now + timedelta(minutes=5)},
        key=None,
        algorithm="none",
    )

    with pytest.raises(TokenError):
        decode_access_token(unsigned)


def test_refresh_tokens_are_unique_and_high_entropy() -> None:
    tokens = {generate_refresh_token() for _ in range(50)}

    assert len(tokens) == 50
    assert all(len(token) >= 64 for token in tokens)


def test_refresh_token_hash_is_deterministic_and_hides_the_token() -> None:
    token = generate_refresh_token()

    assert hash_refresh_token(token) == hash_refresh_token(token)
    assert token not in hash_refresh_token(token)
    assert len(hash_refresh_token(token)) == 64
