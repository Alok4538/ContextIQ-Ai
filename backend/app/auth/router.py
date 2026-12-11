"""Registration and login.

Login returns 401 with one message for an unknown email and for a wrong password.
Registration does reveal that an email is taken (409): a sign-up form can't avoid that
without email verification, which is out of scope. Brute-force protection (rate
limiting) is added in Phase 15.
"""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status

from app.auth.schemas import AuthResponse, LoginRequest, RegisterRequest
from app.auth.service import InactiveUserError, InvalidCredentialsError, authenticate, issue_token
from app.core.config import Settings, get_settings
from app.database.session import DbSession
from app.users.service import EmailAlreadyRegisteredError, create_user

router = APIRouter(prefix="/auth", tags=["auth"])

SettingsDep = Annotated[Settings, Depends(get_settings)]


@router.post(
    "/register",
    response_model=AuthResponse,
    status_code=status.HTTP_201_CREATED,
    responses={status.HTTP_409_CONFLICT: {"description": "Email already registered"}},
)
def register(body: RegisterRequest, db: DbSession, settings: SettingsDep) -> AuthResponse:
    try:
        user = create_user(db, email=body.email, password=body.password, full_name=body.full_name)
    except EmailAlreadyRegisteredError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists",
        ) from exc
    return issue_token(user, settings)


@router.post(
    "/login",
    response_model=AuthResponse,
    responses={
        status.HTTP_401_UNAUTHORIZED: {"description": "Incorrect email or password"},
        status.HTTP_403_FORBIDDEN: {"description": "Account is disabled"},
    },
)
def login(body: LoginRequest, db: DbSession, settings: SettingsDep) -> AuthResponse:
    try:
        user = authenticate(db, body.email, body.password)
    except InvalidCredentialsError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc
    except InactiveUserError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="Account is disabled"
        ) from exc
    return issue_token(user, settings)
