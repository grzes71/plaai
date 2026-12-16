import uuid
from functools import lru_cache
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import AppError, ErrorCode
from app.core.security import SESSION_COOKIE, LoginRateLimiter, SessionSigner
from app.db.session import get_db
from app.models.user import User

DbSession = Annotated[Session, Depends(get_db)]


@lru_cache
def get_session_signer() -> SessionSigner:
    settings = get_settings()
    return SessionSigner(settings.session_secret, settings.session_max_age_seconds)


@lru_cache
def get_login_rate_limiter() -> LoginRateLimiter:
    settings = get_settings()
    return LoginRateLimiter(settings.login_max_attempts, settings.login_window_seconds)


def get_current_user(request: Request, db: DbSession) -> User:
    token = request.cookies.get(SESSION_COOKIE)
    user_id = get_session_signer().unsign(token) if token else None
    user = None
    if user_id:
        try:
            user = db.get(User, uuid.UUID(user_id))
        except ValueError:
            user = None
    if user is None:
        raise AppError(401, ErrorCode.UNAUTHORIZED, "Wymagane zalogowanie")
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]
