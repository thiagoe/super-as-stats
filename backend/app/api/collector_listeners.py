from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.deps import get_db, require_admin
from app.models.collector_listener import CollectorListener, CollectorListenerVersion
from app.models.user import User
from app.schemas.listeners import ListenerCreate, ListenerResponse
from app.services.audit import add_audit_log
from app.services.settings import bump_collector_generation

router = APIRouter(prefix="/api/collector/listeners", tags=["collector-listeners"])


@router.get("", response_model=list[ListenerResponse])
def list_listener_versions(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=200),
    _: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    offset = (page - 1) * page_size
    versions = db.query(CollectorListenerVersion).order_by(CollectorListenerVersion.id.desc()).offset(offset).limit(page_size).all()
    return [ListenerResponse.from_model(item) for item in versions]


@router.get("/{listener_id}/versions", response_model=list[ListenerResponse])
def list_versions_for_listener(
    listener_id: int,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=200),
    _: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    listener = db.get(CollectorListener, listener_id)
    if listener is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="listener not found")
    offset = (page - 1) * page_size
    versions = (
        db.query(CollectorListenerVersion)
        .filter(CollectorListenerVersion.collector_listener_id == listener_id)
        .order_by(CollectorListenerVersion.id.desc())
        .offset(offset)
        .limit(page_size)
        .all()
    )
    return [ListenerResponse.from_model(v) for v in versions]


@router.post("", response_model=ListenerResponse, status_code=status.HTTP_201_CREATED)
def create_listener(payload: ListenerCreate, current_user: User = Depends(require_admin), db: Session = Depends(get_db)):
    listener = CollectorListener(name=payload.name)
    db.add(listener)
    db.flush()
    version = CollectorListenerVersion(
        collector_listener_id=listener.id,
        protocol=payload.protocol,
        bind_host=payload.bind_host,
        port=payload.port,
        enabled=payload.enabled,
        changed_by_user_id=current_user.id,
        change_reason=payload.change_reason,
    )
    db.add(version)
    db.flush()
    bump_collector_generation(db, current_user.id, "listener create")
    add_audit_log(db, current_user.id, "collector_listener_version", version.id, "create", after_data=ListenerResponse.from_model(version).model_dump())
    db.commit()
    db.refresh(version)
    return ListenerResponse.from_model(version)


@router.delete("/{listener_id}", status_code=status.HTTP_204_NO_CONTENT)
def disable_listener(listener_id: int, current_user: User = Depends(require_admin), db: Session = Depends(get_db)):
    listener = db.get(CollectorListener, listener_id)
    if listener is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="listener not found")
    current = (
        db.query(CollectorListenerVersion)
        .filter(CollectorListenerVersion.collector_listener_id == listener_id, CollectorListenerVersion.valid_to.is_(None))
        .order_by(CollectorListenerVersion.id.desc())
        .first()
    )
    if current is None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="no active version to disable")
    current.valid_to = datetime.now(UTC)
    current.enabled = False
    bump_collector_generation(db, current_user.id, "listener disable")
    add_audit_log(db, current_user.id, "collector_listener_version", current.id, "disable", before_data=ListenerResponse.from_model(current).model_dump())
    db.commit()


@router.post("/{listener_id}/versions", response_model=ListenerResponse, status_code=status.HTTP_201_CREATED)
def create_listener_version(listener_id: int, payload: ListenerCreate, current_user: User = Depends(require_admin), db: Session = Depends(get_db)):
    listener = db.get(CollectorListener, listener_id)
    if listener is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="listener not found")
    current = (
        db.query(CollectorListenerVersion)
        .filter(CollectorListenerVersion.collector_listener_id == listener_id, CollectorListenerVersion.valid_to.is_(None))
        .order_by(CollectorListenerVersion.id.desc())
        .first()
    )
    if current:
        current.valid_to = datetime.now(UTC)
    version = CollectorListenerVersion(
        collector_listener_id=listener.id,
        protocol=payload.protocol,
        bind_host=payload.bind_host,
        port=payload.port,
        enabled=payload.enabled,
        changed_by_user_id=current_user.id,
        change_reason=payload.change_reason,
    )
    db.add(version)
    db.flush()
    bump_collector_generation(db, current_user.id, "listener version")
    add_audit_log(
        db,
        current_user.id,
        "collector_listener_version",
        version.id,
        "version",
        before_data=ListenerResponse.from_model(current).model_dump() if current else None,
        after_data=ListenerResponse.from_model(version).model_dump(),
    )
    db.commit()
    db.refresh(version)
    return ListenerResponse.from_model(version)
