"""The `CurrentUser` dependency: every protected endpoint declares it.

All failures return 401 with `WWW-Authenticate: Bearer` and one generic message, so a
caller learns nothing about why a token was rejected. The reason is logged at DEBUG.
"""

import logging
from typing import Annotated

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.config import Settings, get_settings
from app.core.security import InvalidTokenError, decode_access_token
from app.database.session import DbSession
from app.users.models import User
from app.users.service import get_user

logger = logging.getLogger(__name__)

# auto_error=False: we raise our own 401 (the default would vary by FastAPI version).
bearer_scheme = HTTPBearer(auto_error=False, description="Access token from /auth/login")


def unauthorized(detail: str = "Not authenticated") -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail=detail,
        headers={"WWW-Authenticate": "Bearer"},
    )


def get_current_user(
    db: DbSession,
    settings: Annotated[Settings, Depends(get_settings)],
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
) -> User:
    if credentials is None:
        raise unauthorized()
    try:
        user_id = decode_access_token(credentials.credentials, settings)
    except InvalidTokenError as exc:
        logger.debug("rejected access token: %s", exc)
        raise unauthorized("Invalid or expired token") from exc

    user = get_user(db, user_id)
    # A deleted or disabled account loses access immediately, even with an unexpired token.
    if user is None or not user.is_active:
        raise unauthorized("Invalid or expired token")
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]
