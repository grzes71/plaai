from datetime import UTC, datetime

from fastapi import APIRouter, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.api.deps import CurrentUser, DbSession, get_login_rate_limiter, get_session_signer
from app.core.config import get_settings
from app.core.errors import AppError, ErrorCode
from app.core.security import SESSION_COOKIE, verify_password
from app.models.user import User

router = APIRouter(prefix="/auth", tags=["auth"])


class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=256)


class UserOut(BaseModel):
    username: str


def _client_key(request: Request) -> str:
    # Behind Caddy the real client address arrives in X-Forwarded-For.
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


@router.post("/login", response_model=UserOut)
def login(body: LoginRequest, request: Request, response: Response, db: DbSession) -> UserOut:
    limiter = get_login_rate_limiter()
    key = _client_key(request)
    if limiter.is_blocked(key):
        raise AppError(
            429, ErrorCode.TOO_MANY_REQUESTS, "Zbyt wiele prób logowania. Spróbuj później."
        )
    user = db.execute(select(User).where(User.username == body.username)).scalar_one_or_none()
    if user is None or not verify_password(user.password_hash, body.password):
        limiter.record_failure(key)
        raise AppError(401, ErrorCode.UNAUTHORIZED, "Niepoprawna nazwa użytkownika lub hasło")
    limiter.reset(key)
    user.last_login_at = datetime.now(UTC)
    db.commit()
    settings = get_settings()
    response.set_cookie(
        SESSION_COOKIE,
        get_session_signer().sign(str(user.id)),
        max_age=settings.session_max_age_seconds,
        httponly=True,
        secure=settings.is_production,
        samesite="strict",
        path="/",
    )
    return UserOut(username=user.username)


@router.post("/logout", status_code=204)
def logout(response: Response) -> Response:
    response.delete_cookie(SESSION_COOKIE, path="/")
    response.status_code = 204
    return response


@router.get("/me", response_model=UserOut)
def me(user: CurrentUser) -> UserOut:
    return UserOut(username=user.username)
