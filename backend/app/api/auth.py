from datetime import UTC

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_db, get_refresh_cookie
from app.core.security import create_access_token, create_refresh_token, decode_token, hash_password, verify_password
from app.models.user import User
from app.schemas.auth import LoginRequest, MeResponse, TokenResponse

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post("/login", response_model=TokenResponse)
def login(payload: LoginRequest, response: Response, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.username == payload.username).one_or_none()
    if user is None or not user.is_active or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="invalid credentials")
    access_token = create_access_token(user.username, user.role)
    refresh_token, expires_at = create_refresh_token(user.username)
    user.refresh_token_hash = hash_password(refresh_token)
    user.refresh_token_expires_at = expires_at
    db.commit()
    _set_refresh_cookie(response, refresh_token)
    return TokenResponse(access_token=access_token)


def _set_refresh_cookie(response: Response, token: str) -> None:
    from app.core.config import get_settings
    settings = get_settings()
    response.set_cookie(
        "refresh_token", token,
        httponly=True,
        samesite="lax",
        secure=settings.secure_cookies,
    )


@router.post("/refresh", response_model=TokenResponse)
def refresh(response: Response, refresh_token: str = Depends(get_refresh_cookie), db: Session = Depends(get_db)):
    try:
        payload = decode_token(refresh_token)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="invalid refresh token") from exc
    user = db.query(User).filter(User.username == payload["sub"]).one_or_none()
    if user is None or not user.refresh_token_hash or not verify_password(refresh_token, user.refresh_token_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="invalid refresh token")
    access_token = create_access_token(user.username, user.role)
    next_refresh_token, expires_at = create_refresh_token(user.username)
    user.refresh_token_hash = hash_password(next_refresh_token)
    user.refresh_token_expires_at = expires_at
    db.commit()
    _set_refresh_cookie(response, next_refresh_token)
    return TokenResponse(access_token=access_token)


@router.post("/logout")
def logout(response: Response, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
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
