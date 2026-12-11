"""Password hashing and access tokens.

Passwords are hashed with Argon2 (pwdlib's recommended settings). Access tokens are
short-lived JWTs signed with HS256 (ADR-004); decoding pins the algorithm, so a token
can't choose its own (the classic "alg: none" and algorithm-confusion attacks).
"""

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from functools import lru_cache

import jwt
from pwdlib import PasswordHash

from app.core.config import Settings

TOKEN_TYPE_ACCESS = "access"  # noqa: S105  (a claim value, not a secret)
REQUIRED_CLAIMS = ["sub", "iat", "exp", "type"]


@lru_cache
def _password_hash() -> PasswordHash:
    return PasswordHash.recommended()


def hash_password(password: str) -> str:
    return _password_hash().hash(password)


def verify_password(password: str, password_hash: str) -> tuple[bool, str | None]:
    """Check a password against its hash.

    Returns (valid, new_hash): new_hash is set when the stored hash uses outdated
    parameters and should be replaced, so hashes upgrade as users log in.
    """
    return _password_hash().verify_and_update(password, password_hash)


@lru_cache
def _dummy_hash() -> str:
    return hash_password("dummy password used only to equalize login timing")


def burn_password_check(password: str) -> None:
    """Spend the same time as a real password check.

    Called when a login names an email with no account, so the response time doesn't
    reveal which emails are registered.
    """
    _password_hash().verify(password, _dummy_hash())


class InvalidTokenError(Exception):
    """The token is missing, malformed, expired, or not signed by this server."""


@dataclass(frozen=True)
class AccessToken:
    token: str
    expires_in: int  # seconds


def create_access_token(user_id: uuid.UUID, settings: Settings) -> AccessToken:
    now = datetime.now(UTC)
    expires_in = settings.access_token_expire_minutes * 60
    payload = {
        "sub": str(user_id),
        "iat": now,
        "exp": now + timedelta(seconds=expires_in),
        "type": TOKEN_TYPE_ACCESS,
        "jti": uuid.uuid4().hex,  # unique per token; enables a denylist later (ADR-004)
    }
    token = jwt.encode(
        payload, settings.jwt_secret_key.get_secret_value(), algorithm=settings.jwt_algorithm
    )
    return AccessToken(token=token, expires_in=expires_in)


def decode_access_token(token: str, settings: Settings) -> uuid.UUID:
    """Validate a token and return the user id it was issued to."""
    try:
        payload = jwt.decode(
            token,
            settings.jwt_secret_key.get_secret_value(),
            algorithms=[settings.jwt_algorithm],
            options={"require": REQUIRED_CLAIMS},
        )
        if payload["type"] != TOKEN_TYPE_ACCESS:
            raise InvalidTokenError("not an access token")
        return uuid.UUID(payload["sub"])
    except (jwt.InvalidTokenError, ValueError, TypeError) as exc:
        raise InvalidTokenError(str(exc)) from exc
