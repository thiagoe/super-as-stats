from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.deps import get_db, require_admin
from app.core.security import hash_password
from app.models.user import User
from app.models.user_session import UserSession
from app.schemas.users import UserCreate, UserResetPassword, UserResponse, UserUpdate
from app.services.audit import add_audit_log

router = APIRouter(prefix="/api/users", tags=["users"])


def count_active_admins(db: Session) -> int:
    return db.query(User).filter(User.role == "admin", User.is_active.is_(True)).count()


def enforce_last_admin_guard(db: Session, target: User, next_role: str | None = None, next_active: bool | None = None):
    role = next_role if next_role is not None else target.role
    active = next_active if next_active is not None else target.is_active
    if target.role == "admin" and count_active_admins(db) == 1 and (role != "admin" or not active):
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="cannot remove the last active admin")


@router.get("", response_model=list[UserResponse])
def list_users(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=200),
    _: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    offset = (page - 1) * page_size
    return [UserResponse.from_model(item) for item in db.query(User).order_by(User.created_at.desc()).offset(offset).limit(page_size).all()]


@router.post("", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
def create_user(payload: UserCreate, current_user: User = Depends(require_admin), db: Session = Depends(get_db)):
    if db.query(User).filter(User.username == payload.username).one_or_none():
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="username already exists")
    if db.query(User).filter(User.email == payload.email).one_or_none():
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="email already exists")
    user = User(
        name=payload.name,
        username=payload.username,
        email=payload.email,
        password_hash=hash_password(payload.password),
        role=payload.role,
        is_active=payload.is_active,
    )
    db.add(user)
    db.flush()
    add_audit_log(db, current_user.id, "user", user.id, "create", after_data={"username": user.username, "role": user.role})
    db.commit()
    db.refresh(user)
    return UserResponse.from_model(user)


@router.patch("/{user_id}", response_model=UserResponse)
def update_user(user_id: int, payload: UserUpdate, current_user: User = Depends(require_admin), db: Session = Depends(get_db)):
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="user not found")
    enforce_last_admin_guard(db, user, payload.role, payload.is_active)
    before = UserResponse.from_model(user).model_dump()
    for field in ("name", "username", "email", "role", "is_active"):
        value = getattr(payload, field)
        if value is not None:
            setattr(user, field, value)
    if payload.is_active is False:
        # Deactivated users lose every open session immediately
        db.query(UserSession).filter(UserSession.user_id == user.id).delete()
    add_audit_log(db, current_user.id, "user", user.id, "update", before_data=before, after_data=UserResponse.from_model(user).model_dump())
    db.commit()
    db.refresh(user)
    return UserResponse.from_model(user)


@router.delete("/{user_id}")
def delete_user(user_id: int, current_user: User = Depends(require_admin), db: Session = Depends(get_db)):
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="user not found")
    enforce_last_admin_guard(db, user, next_active=False)
    before = UserResponse.from_model(user).model_dump()
    db.delete(user)
    add_audit_log(db, current_user.id, "user", user.id, "delete", before_data=before)
    db.commit()
    return {"status": "deleted"}


@router.post("/{user_id}/reset-password")
def reset_password(user_id: int, payload: UserResetPassword, current_user: User = Depends(require_admin), db: Session = Depends(get_db)):
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="user not found")
    user.password_hash = hash_password(payload.password)
    user.refresh_token_hash = None
    user.refresh_token_expires_at = None
    db.query(UserSession).filter(UserSession.user_id == user.id).delete()
    add_audit_log(db, current_user.id, "user", user.id, "reset_password")
    db.commit()
    return {"status": "password_reset"}
