"""API tests for registration, login and the CurrentUser dependency (real database)."""

import uuid

import pytest
from fastapi.testclient import TestClient
from pwdlib import PasswordHash
from pwdlib.hashers.argon2 import Argon2Hasher
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.auth import service as auth_service
from app.core.config import get_settings
from app.core.security import create_access_token
from app.users.models import User

PASSWORD = "correct horse battery staple"


def register(api: TestClient, email: str = "ada@example.com", **extra: object) -> dict:
    response = api.post(
        "/api/v1/auth/register", json={"email": email, "password": PASSWORD, **extra}
    )
    assert response.status_code == 201, response.text
    return response.json()


def login(api: TestClient, email: str = "ada@example.com", password: str = PASSWORD):
    return api.post("/api/v1/auth/login", json={"email": email, "password": password})


def me(api: TestClient, token: str):
    return api.get("/api/v1/users/me", headers={"Authorization": f"Bearer {token}"})


# --- Registration ------------------------------------------------------------------------------


def test_register_returns_token_and_user(api: TestClient) -> None:
    body = register(api, full_name="  Ada Lovelace ")

    assert body["token_type"] == "bearer"
    assert body["expires_in"] == get_settings().access_token_expire_minutes * 60
    assert body["user"]["email"] == "ada@example.com"
    assert body["user"]["full_name"] == "Ada Lovelace"
    assert set(body["user"]) == {"id", "email", "full_name", "created_at"}
    assert me(api, body["access_token"]).json()["id"] == body["user"]["id"]


def test_register_stores_only_a_password_hash(api: TestClient, db: Session) -> None:
    register(api)
    user = db.scalar(select(User).where(User.email == "ada@example.com"))

    assert user is not None
    assert user.password_hash.startswith("$argon2id$")
    assert PASSWORD not in user.password_hash


def test_register_normalizes_email_and_rejects_duplicates_in_any_case(api: TestClient) -> None:
    assert register(api, "Ada@Example.COM")["user"]["email"] == "ada@example.com"

    response = api.post(
        "/api/v1/auth/register", json={"email": "ADA@example.com", "password": PASSWORD}
    )

    assert response.status_code == 409
    assert response.json() == {"detail": "An account with this email already exists"}


def test_register_blank_full_name_becomes_null(api: TestClient) -> None:
    assert register(api, full_name="   ")["user"]["full_name"] is None


@pytest.mark.parametrize(
    ("payload", "field"),
    [
        ({"email": "not-an-email", "password": PASSWORD}, "email"),
        ({"email": "ada@example.com", "password": "short"}, "password"),
        ({"email": "ada@example.com", "password": " " * 12}, "password"),
        ({"email": "ada@example.com", "password": "x" * 129}, "password"),
        ({"email": "ada@example.com", "password": PASSWORD, "full_name": "x" * 101}, "full_name"),
        ({"password": PASSWORD}, "email"),
    ],
)
def test_register_validation(api: TestClient, payload: dict, field: str) -> None:
    response = api.post("/api/v1/auth/register", json=payload)

    assert response.status_code == 422
    assert field in {error["loc"][-1] for error in response.json()["detail"]}


# --- Login -------------------------------------------------------------------------------------


def test_login_succeeds_with_any_email_case(api: TestClient) -> None:
    user_id = register(api)["user"]["id"]

    response = login(api, "  ADA@example.com")

    assert response.status_code == 200
    assert me(api, response.json()["access_token"]).json()["id"] == user_id


def test_wrong_password_and_unknown_email_look_the_same(
    api: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    register(api)
    burned: list[str] = []
    real_burn = auth_service.burn_password_check
    monkeypatch.setattr(
        auth_service, "burn_password_check", lambda pw: (burned.append(pw), real_burn(pw))
    )

    wrong_password = login(api, password="wrong password")
    unknown_email = login(api, email="nobody@example.com")

    for response in (wrong_password, unknown_email):
        assert response.status_code == 401
        assert response.json() == {"detail": "Incorrect email or password"}
        assert response.headers["www-authenticate"] == "Bearer"
    assert burned == [PASSWORD]  # unknown email still paid for a password check


def test_disabled_account_cannot_log_in(api: TestClient, db: Session) -> None:
    register(api)
    db.query(User).update({User.is_active: False})

    assert login(api).status_code == 403
    assert login(api, password="wrong password").status_code == 401  # no hint without password


def test_login_upgrades_outdated_password_hash(api: TestClient, db: Session) -> None:
    weak = PasswordHash((Argon2Hasher(time_cost=1, memory_cost=8192, parallelism=1),))
    db.add(User(email="old@example.com", password_hash=weak.hash(PASSWORD)))
    db.flush()
    old_hash = db.scalar(select(User.password_hash).where(User.email == "old@example.com"))

    assert login(api, "old@example.com").status_code == 200

    db.expire_all()
    new_hash = db.scalar(select(User.password_hash).where(User.email == "old@example.com"))
    assert new_hash != old_hash
    assert "m=8192" in old_hash and "m=8192" not in new_hash
    assert login(api, "old@example.com").status_code == 200


# --- CurrentUser dependency --------------------------------------------------------------------


@pytest.mark.parametrize(
    ("headers", "detail"),
    [
        ({}, "Not authenticated"),
        ({"Authorization": "Bearer not-a-token"}, "Invalid or expired token"),
        ({"Authorization": "Basic YWRhOnBhc3N3b3Jk"}, "Not authenticated"),
        ({"Authorization": "Bearer"}, "Not authenticated"),
    ],
)
def test_protected_endpoint_rejects_bad_credentials(
    api: TestClient, headers: dict[str, str], detail: str
) -> None:
    response = api.get("/api/v1/users/me", headers=headers)

    assert response.status_code == 401
    assert response.json() == {"detail": detail}
    assert response.headers["www-authenticate"] == "Bearer"


def test_token_stops_working_when_user_is_deleted(api: TestClient, db: Session) -> None:
    token = register(api)["access_token"]
    db.execute(delete(User))

    assert me(api, token).status_code == 401


def test_token_stops_working_when_user_is_disabled(api: TestClient, db: Session) -> None:
    token = register(api)["access_token"]
    db.query(User).update({User.is_active: False})

    assert me(api, token).status_code == 401


def test_token_for_unknown_user_rejected(api: TestClient) -> None:
    token = create_access_token(uuid.uuid4(), get_settings()).token
    assert me(api, token).status_code == 401
