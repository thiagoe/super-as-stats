import secrets
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Cookie, Depends, HTTPException, Request, Response, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_db, get_refresh_cookie
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    token_digest,
    verify_password,
)
from app.models.user import User
from app.models.user_session import UserSession
from app.schemas.auth import LoginRequest, MeResponse, TokenResponse

router = APIRouter(prefix="/api/auth", tags=["auth"])

# A just-rotated refresh token is still accepted for this long, so two tabs that
# refresh at the same moment (sharing one cookie) don't log each other out.
ROTATION_GRACE = timedelta(seconds=60)


def _unauthorized(detail: str = "invalid refresh token") -> HTTPException:
    return HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=detail)


def _set_refresh_cookie(response: Response, token: str) -> None:
    from app.core.config import get_settings
    settings = get_settings()
    response.set_cookie(
        "refresh_token", token,
        httponly=True,
        samesite="lax",
        secure=settings.secure_cookies,
    )


def _open_session(db: Session, user: User, request: Request) -> str:
    """Create a new session row for this login and return its refresh token."""
    now = datetime.now(UTC)
    # Housekeeping: drop this user's expired sessions
    db.query(UserSession).filter(UserSession.user_id == user.id, UserSession.expires_at < now).delete()
    sid = secrets.token_hex(16)
    token, expires_at = create_refresh_token(user.username, sid)
    db.add(UserSession(
        id=sid,
        user_id=user.id,
        token_hash=token_digest(token),
        expires_at=expires_at,
        user_agent=(request.headers.get("user-agent") or "")[:255] or None,
    ))
    return token


@router.post("/login", response_model=TokenResponse)
def login(payload: LoginRequest, request: Request, response: Response, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.username == payload.username).one_or_none()
    if user is None or not user.is_active or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="invalid credentials")
    refresh_token = _open_session(db, user, request)
    db.commit()
    _set_refresh_cookie(response, refresh_token)
    return TokenResponse(access_token=create_access_token(user.username, user.role))


@router.post("/refresh", response_model=TokenResponse)
def refresh(
    request: Request,
    response: Response,
    refresh_token: str = Depends(get_refresh_cookie),
    db: Session = Depends(get_db),
):
    try:
        payload = decode_token(refresh_token)
    except Exception as exc:  # noqa: BLE001
        raise _unauthorized() from exc
    if payload.get("kind") != "refresh":
        raise _unauthorized()

    now = datetime.now(UTC)
    sid = payload.get("sid")

    if sid is None:
        # Legacy cookie (issued before per-session tokens): validate against the
        # single hash on the user row once, then move it to a real session.
        user = db.query(User).filter(User.username == payload["sub"]).one_or_none()
        if (user is None or not user.is_active or not user.refresh_token_hash
                or not verify_password(refresh_token, user.refresh_token_hash)):
            raise _unauthorized()
        user.refresh_token_hash = None
        user.refresh_token_expires_at = None
        next_token = _open_session(db, user, request)
        db.commit()
        _set_refresh_cookie(response, next_token)
        return TokenResponse(access_token=create_access_token(user.username, user.role))

    session = db.get(UserSession, sid)
    if session is None or session.expires_at < now:
        raise _unauthorized()
    user = db.get(User, session.user_id)
    if user is None or not user.is_active or user.username != payload["sub"]:
        raise _unauthorized()

    digest = token_digest(refresh_token)
    current = secrets.compare_digest(digest, session.token_hash)
    in_grace = (
        session.prev_token_hash is not None
        and session.rotated_at is not None
        and now - session.rotated_at <= ROTATION_GRACE
        and secrets.compare_digest(digest, session.prev_token_hash)
    )
    if not (current or in_grace):
        raise _unauthorized()

    next_token, expires_at = create_refresh_token(user.username, sid)
    if current:
        session.prev_token_hash = session.token_hash
        session.rotated_at = now
    session.token_hash = token_digest(next_token)
    session.expires_at = expires_at
    session.last_used_at = now
    db.commit()
    _set_refresh_cookie(response, next_token)
    return TokenResponse(access_token=create_access_token(user.username, user.role))


@router.post("/logout")
def logout(
    response: Response,
    current_user: User = Depends(get_current_user),
    refresh_token: str | None = Cookie(default=None),
    db: Session = Depends(get_db),
):
    """Ends only this browser's session; other logins of the same user stay valid."""
    if refresh_token:
        try:
            sid = decode_token(refresh_token).get("sid")
        except Exception:  # noqa: BLE001
            sid = None
        if sid:
            db.query(UserSession).filter(UserSession.id == sid, UserSession.user_id == current_user.id).delete()
    current_user.refresh_token_hash = None
    current_user.refresh_token_expires_at = None
    db.commit()
    response.delete_cookie("refresh_token")
    return {"status": "logged_out"}


@router.get("/me", response_model=MeResponse)
def me(current_user: User = Depends(get_current_user)):
    return MeResponse(
        id=current_user.id,
        username=current_user.username,
        email=current_user.email,
        role=current_user.role,
        is_active=current_user.is_active,
    )
