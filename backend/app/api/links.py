import io
from datetime import UTC, datetime

from fastapi import APIRouter, Body, Depends, HTTPException, Query, status
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_db, require_admin
from app.models.link import MonitoredLink
from app.models.router import Router
from app.models.user import User
from app.schemas.links import LinkCreate, LinkImportRequest, LinkImportResult, LinkResponse
from app.services.audit import add_audit_log
from app.services.settings import bump_collector_generation

router = APIRouter(prefix="/api/links", tags=["links"])


def get_or_create_router(db: Session, router_ip: str, router_name: str) -> Router:
    r = db.query(Router).filter(Router.router_ip == router_ip).one_or_none()
    if r:
        r.router_name = router_name
        return r
    r = Router(router_ip=router_ip, router_name=router_name, enabled=True)
    db.add(r)
    db.flush()
    return r


def _make_link(db: Session, payload: LinkCreate, current_user: User) -> MonitoredLink:
    r = get_or_create_router(db, payload.router_ip, payload.router_name)
    link = MonitoredLink(
        router_id=r.id,
        router_ip_snapshot=r.router_ip,
        router_name_snapshot=r.router_name,
        protocol=payload.protocol,
        ifindex=payload.ifindex,
        vlan=payload.vlan,
        tag=payload.tag,
        description=payload.description,
        color_hex=payload.color_hex,
        sampling_rate_in=payload.sampling_rate_in,
        sampling_rate_out=payload.sampling_rate_out,
        enabled=payload.enabled,
        changed_by_user_id=current_user.id,
        change_reason=payload.change_reason,
    )
    db.add(link)
    return link


@router.get("", response_model=list[LinkResponse])
def list_links(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=200),
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    offset = (page - 1) * page_size
    links = db.query(MonitoredLink).order_by(MonitoredLink.created_at.desc()).offset(offset).limit(page_size).all()
    return [LinkResponse.from_model(item) for item in links]


@router.get("/export")
def export_links(_: User = Depends(require_admin), db: Session = Depends(get_db)):
    active = db.query(MonitoredLink).filter(MonitoredLink.valid_to.is_(None), MonitoredLink.enabled.is_(True)).order_by(MonitoredLink.tag).all()
    lines = []
    for lnk in active:
        ifindex_vlan = f"{lnk.ifindex}/{lnk.vlan}" if lnk.vlan is not None else str(lnk.ifindex)
        sr = f"{lnk.sampling_rate_in}/{lnk.sampling_rate_out}" if lnk.sampling_rate_in != lnk.sampling_rate_out else str(lnk.sampling_rate_in)
        lines.append(f"{lnk.router_ip_snapshot}\t{ifindex_vlan}\t{lnk.tag}\t{lnk.description}\t{lnk.color_hex}\t{sr}\n")
    content = "".join(lines)
    return StreamingResponse(
        io.StringIO(content),
        media_type="text/plain",
        headers={"Content-Disposition": "attachment; filename=knownlinks"},
    )


@router.post("/import", response_model=LinkImportResult, status_code=status.HTTP_201_CREATED)
def import_links(payload: LinkImportRequest = Body(...), current_user: User = Depends(require_admin), db: Session = Depends(get_db)):
    router_names: dict[str, str] = payload.router_names or {}
    errors: list[dict] = []
    parsed: list[LinkCreate] = []

    for line_no, raw in enumerate(payload.text.splitlines(), start=1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split("\t")
        if len(parts) < 6:
            errors.append({"line": line_no, "reason": "expected 6 tab-separated fields", "raw": raw})
            continue
        router_ip, ifindex_vlan, tag, description, color_hex, samplingrate = parts[:6]
        if "/" in ifindex_vlan:
            idx_str, vlan_str = ifindex_vlan.split("/", 1)
            try:
                ifindex, vlan = int(idx_str), int(vlan_str)
            except ValueError:
                errors.append({"line": line_no, "reason": "invalid ifindex/vlan", "field": "ifindex_vlan", "raw": raw})
                continue
        else:
            try:
                ifindex = int(ifindex_vlan)
            except ValueError:
                errors.append({"line": line_no, "reason": "invalid ifindex", "field": "ifindex", "raw": raw})
                continue
            vlan = None
        if "/" in samplingrate:
            sr_in_str, sr_out_str = samplingrate.split("/", 1)
            try:
                sr_in, sr_out = int(sr_in_str), int(sr_out_str)
            except ValueError:
                errors.append({"line": line_no, "reason": "invalid samplingrate", "field": "samplingrate", "raw": raw})
                continue
        else:
            try:
                sr_in = sr_out = int(samplingrate)
            except ValueError:
                errors.append({"line": line_no, "reason": "invalid samplingrate", "field": "samplingrate", "raw": raw})
                continue
        router_name = router_names.get(router_ip, router_ip)
        parsed.append(
            LinkCreate(
                router_ip=router_ip,
                router_name=router_name,
                ifindex=ifindex,
                vlan=vlan,
                tag=tag,
                description=description,
                color_hex=color_hex,
                sampling_rate_in=sr_in,
                sampling_rate_out=sr_out,
                change_reason="import",
            )
        )

    if errors:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail={"errors": errors})

    routers_created = 0
    routers_reused = 0
    versions_created = 0

    for lc in parsed:
        existing_tag = db.query(MonitoredLink).filter(MonitoredLink.tag == lc.tag, MonitoredLink.valid_to.is_(None)).one_or_none()
        if existing_tag:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"active tag '{lc.tag}' already exists — import aborted",
            )
        r_exists = db.query(Router).filter(Router.router_ip == lc.router_ip).one_or_none()
        if r_exists:
            routers_reused += 1
        else:
            routers_created += 1
        lnk = _make_link(db, lc, current_user)
        db.flush()
        add_audit_log(db, current_user.id, "monitored_link", lnk.id, "import", after_data=LinkResponse.from_model(lnk).model_dump())
        versions_created += 1

    bump_collector_generation(db, current_user.id, "link import")
    db.commit()

    return LinkImportResult(
        lines_read=len(parsed),
        links_imported=versions_created,
        routers_created=routers_created,
        routers_reused=routers_reused,
    )


@router.get("/{link_id}", response_model=LinkResponse)
def get_link(link_id: int, _: User = Depends(get_current_user), db: Session = Depends(get_db)):
    link = db.get(MonitoredLink, link_id)
    if link is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="link not found")
    return LinkResponse.from_model(link)


@router.post("", response_model=LinkResponse, status_code=status.HTTP_201_CREATED)
def create_link(payload: LinkCreate, current_user: User = Depends(require_admin), db: Session = Depends(get_db)):
    if db.query(MonitoredLink).filter(MonitoredLink.tag == payload.tag, MonitoredLink.valid_to.is_(None)).one_or_none():
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="active tag already exists")
    link = _make_link(db, payload, current_user)
    db.flush()
    bump_collector_generation(db, current_user.id, "link create")
    add_audit_log(db, current_user.id, "monitored_link", link.id, "create", after_data=LinkResponse.from_model(link).model_dump())
    db.commit()
    db.refresh(link)
    return LinkResponse.from_model(link)


@router.delete("/{link_id}", status_code=status.HTTP_204_NO_CONTENT)
def disable_link(link_id: int, current_user: User = Depends(require_admin), db: Session = Depends(get_db)):
    link = db.get(MonitoredLink, link_id)
    if link is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="link not found")
    if link.valid_to is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="link already closed")
    link.valid_to = datetime.now(UTC)
    link.enabled = False
    bump_collector_generation(db, current_user.id, "link disable")
    add_audit_log(db, current_user.id, "monitored_link", link.id, "disable", before_data=LinkResponse.from_model(link).model_dump())
    db.commit()


@router.post("/{link_id}/versions", response_model=LinkResponse, status_code=status.HTTP_201_CREATED)
def create_link_version(link_id: int, payload: LinkCreate, current_user: User = Depends(require_admin), db: Session = Depends(get_db)):
    current = db.get(MonitoredLink, link_id)
    if current is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="link not found")
    if current.valid_to is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="link version already closed")
    current.valid_to = datetime.now(UTC)
    next_link = _make_link(db, payload, current_user)
    db.flush()
    current.replaced_by_id = next_link.id
    bump_collector_generation(db, current_user.id, "link version")
    add_audit_log(
        db,
        current_user.id,
        "monitored_link",
        next_link.id,
        "version",
        before_data=LinkResponse.from_model(current).model_dump(),
        after_data=LinkResponse.from_model(next_link).model_dump(),
    )
    db.commit()
    db.refresh(next_link)
    return LinkResponse.from_model(next_link)
