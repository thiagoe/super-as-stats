from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_db, require_admin
from app.models.link import MonitoredLink
from app.models.router import Router
from app.models.user import User
from app.services.audit import add_audit_log

router = APIRouter(prefix="/api/routers", tags=["routers"])


class RouterResponse(BaseModel):
    id: int
    router_ip: str
    router_name: str
    enabled: bool

    @classmethod
    def from_model(cls, model: Router) -> "RouterResponse":
        return cls(id=model.id, router_ip=model.router_ip, router_name=model.router_name, enabled=model.enabled)


class RouterPatch(BaseModel):
    router_name: str | None = None
    enabled: bool | None = None


@router.get("", response_model=list[RouterResponse])
def list_routers(_: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return [RouterResponse.from_model(r) for r in db.query(Router).order_by(Router.router_name).all()]


@router.get("/{router_id}", response_model=RouterResponse)
def get_router(router_id: int, _: User = Depends(get_current_user), db: Session = Depends(get_db)):
    r = db.get(Router, router_id)
    if r is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="router not found")
    return RouterResponse.from_model(r)


@router.patch("/{router_id}", response_model=RouterResponse)
def patch_router(router_id: int, payload: RouterPatch, current_user: User = Depends(require_admin), db: Session = Depends(get_db)):
    r = db.get(Router, router_id)
    if r is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="router not found")
    before = RouterResponse.from_model(r).model_dump()
    if payload.router_name is not None:
        r.router_name = payload.router_name
    if payload.enabled is not None:
        r.enabled = payload.enabled
    add_audit_log(db, current_user.id, "router", r.id, "update", before_data=before, after_data=RouterResponse.from_model(r).model_dump())
    db.commit()
    db.refresh(r)
    return RouterResponse.from_model(r)


class RouterUsage(RouterResponse):
    link_versions: int
    active_links: int


@router.get("/usage/all", response_model=list[RouterUsage])
def list_router_usage(_: User = Depends(require_admin), db: Session = Depends(get_db)):
    """Routers with how many link versions (any state) and active links reference them."""
    rows = db.execute(
        text(
            """
            SELECT r.id, count(l.id) AS versions, count(l.id) FILTER (WHERE l.valid_to IS NULL) AS active
            FROM router r LEFT JOIN monitored_link l ON l.router_id = r.id
            GROUP BY r.id
            """
        )
    ).all()
    usage = {row[0]: (row[1], row[2]) for row in rows}
    return [
        RouterUsage(**RouterResponse.from_model(r).model_dump(), link_versions=usage.get(r.id, (0, 0))[0], active_links=usage.get(r.id, (0, 0))[1])
        for r in db.query(Router).order_by(Router.router_name).all()
    ]


@router.delete("/{router_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_router(router_id: int, current_user: User = Depends(require_admin), db: Session = Depends(get_db)):
    """Delete a router that no link version references (use link purge first otherwise)."""
    r = db.get(Router, router_id)
    if r is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="router not found")
    in_use = db.query(MonitoredLink.id).filter(MonitoredLink.router_id == router_id).count()
    if in_use:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"router is referenced by {in_use} link version(s); delete those links first",
        )
    add_audit_log(db, current_user.id, "router", r.id, "delete", before_data=RouterResponse.from_model(r).model_dump())
    db.delete(r)
    db.commit()
