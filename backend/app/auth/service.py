"""Login and token issuing."""

from sqlalchemy.orm import Session

from app.auth.schemas import AuthResponse
from app.core.config import Settings
from app.core.security import burn_password_check, create_access_token, verify_password
from app.users.models import User
from app.users.schemas import UserRead
from app.users.service import get_user_by_email


class InvalidCredentialsError(Exception):
    """Wrong email or password. Deliberately doesn't say which."""


class InactiveUserError(Exception):
    pass


def authenticate(db: Session, email: str, password: str) -> User:
    user = get_user_by_email(db, email)
    if user is None:
        burn_password_check(password)  # same timing as a wrong password
        raise InvalidCredentialsError

    valid, new_hash = verify_password(password, user.password_hash)
    if not valid:
        raise InvalidCredentialsError
    if new_hash is not None:  # hashing parameters changed since this hash was made
        user.password_hash = new_hash
        db.commit()
    # Checked only after the password: an attacker can't probe which accounts are disabled.
    if not user.is_active:
        raise InactiveUserError
    return user


def issue_token(user: User, settings: Settings) -> AuthResponse:
    token = create_access_token(user.id, settings)
    return AuthResponse(
        access_token=token.token,
        expires_in=token.expires_in,
        user=UserRead.model_validate(user),
    )
