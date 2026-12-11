"""Unit tests for password hashing and access tokens (no database)."""

import uuid
from collections.abc import Callable
from datetime import UTC, datetime, timedelta

import jwt
import pytest

from app.core.config import get_settings
from app.core.security import (
    InvalidTokenError,
    create_access_token,
    decode_access_token,
    hash_password,
    verify_password,
)

SECRET = get_settings().jwt_secret_key.get_secret_value()


def claims(**overrides: object) -> dict[str, object]:
    now = datetime.now(UTC)
    base: dict[str, object] = {
        "sub": str(uuid.uuid4()),
        "iat": now,
        "exp": now + timedelta(minutes=5),
        "type": "access",
    }
    base.update(overrides)
    return {k: v for k, v in base.items() if v is not None}


def test_password_hash_roundtrip() -> None:
    hashed = hash_password("correct horse battery staple")

    assert hashed.startswith("$argon2id$")
    assert "correct horse" not in hashed
    assert verify_password("correct horse battery staple", hashed) == (True, None)
    assert verify_password("wrong password", hashed)[0] is False


def test_same_password_hashes_differently() -> None:
    assert hash_password("same password") != hash_password("same password")  # random salt


def test_token_roundtrip() -> None:
    user_id = uuid.uuid4()
    token = create_access_token(user_id, get_settings())

    assert token.expires_in == get_settings().access_token_expire_minutes * 60
    assert decode_access_token(token.token, get_settings()) == user_id


def test_tokens_are_unique() -> None:
    user_id = uuid.uuid4()
    first = create_access_token(user_id, get_settings()).token
    second = create_access_token(user_id, get_settings()).token
    assert first != second  # jti differs even within the same second


# Tokens are built inside the test (factories), so the HS512 case's expected warning (the test
# secret is too short for HS512; that's the point) is raised where the filter applies.
@pytest.mark.filterwarnings("ignore::jwt.warnings.InsecureKeyLengthWarning")
@pytest.mark.parametrize(
    "make_token",
    [
        pytest.param(
            lambda: jwt.encode(claims(exp=datetime.now(UTC) - timedelta(seconds=1)), SECRET),
            id="expired",
        ),
        pytest.param(lambda: jwt.encode(claims(), "another-secret-" * 4), id="wrong-secret"),
        pytest.param(lambda: jwt.encode(claims(), SECRET, algorithm="HS512"), id="other-algorithm"),
        pytest.param(lambda: jwt.encode(claims(), None, algorithm="none"), id="alg-none"),
        pytest.param(lambda: jwt.encode(claims(exp=None), SECRET), id="no-expiry"),
        pytest.param(lambda: jwt.encode(claims(type="refresh"), SECRET), id="wrong-type"),
        pytest.param(lambda: jwt.encode(claims(sub="not-a-uuid"), SECRET), id="bad-subject"),
        pytest.param(lambda: "not.a.jwt", id="garbage"),
        pytest.param(lambda: "", id="empty"),
    ],
)
def test_invalid_tokens_rejected(make_token: Callable[[], str]) -> None:
    token = make_token()
    with pytest.raises(InvalidTokenError):
        decode_access_token(token, get_settings())


def test_tampered_token_rejected() -> None:
    token = create_access_token(uuid.uuid4(), get_settings()).token
    header, payload, signature = token.split(".")
    forged_payload = jwt.utils.base64url_encode(
        jwt.utils.base64url_decode(payload).replace(b'"access"', b'"access" ')
    ).decode()

    with pytest.raises(InvalidTokenError):
        decode_access_token(f"{header}.{forged_payload}.{signature}", get_settings())
