from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_db, require_admin
from app.models.setting import SystemSettingHistory
from app.models.user import User
from app.schemas.settings import SettingsHistoryItem, SettingsResponse, SettingsUpdate
from app.services.audit import add_audit_log
from app.services.settings import bump_collector_generation, get_setting_value, set_setting_value

router = APIRouter(prefix="/api/settings", tags=["settings"])


def _load_settings(db: Session) -> SettingsResponse:
    return SettingsResponse(
        history_retention_days=int(get_setting_value(db, "history_retention_days", 90)),
        collector_config_generation=int(get_setting_value(db, "collector_config_generation", 1)),
    )


@router.get("", response_model=SettingsResponse)
def get_settings(db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    return _load_settings(db)


@router.patch("", response_model=SettingsResponse)
def patch_settings(payload: SettingsUpdate, db: Session = Depends(get_db), current_user: User = Depends(require_admin)):
    current = _load_settings(db)
    retention = payload.history_retention_days if payload.history_retention_days is not None else current.history_retention_days

    if not (7 <= retention <= 365):
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="history_retention_days must be between 7 and 365")

    changes: dict[str, object] = {}
    if payload.history_retention_days is not None:
        set_setting_value(db, "history_retention_days", "integer", payload.history_retention_days, current_user.id, "settings update")
        changes["history_retention_days"] = payload.history_retention_days
    if changes:
        bump_collector_generation(db, current_user.id, "settings update")
        add_audit_log(db, current_user.id, "system_setting", "global", "update", after_data=changes)
    db.commit()
    return _load_settings(db)


@router.get("/history", response_model=list[SettingsHistoryItem])
def get_settings_history(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=200),
    _: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    offset = (page - 1) * page_size
    rows = (
        db.query(SystemSettingHistory)
        .order_by(SystemSettingHistory.changed_at.desc())
        .offset(offset)
        .limit(page_size)
        .all()
    )
    return [
        SettingsHistoryItem(
            id=r.id,
            key=r.key,
            value_type=r.value_type,
            value=r.value_json.get("value"),
            changed_at=r.changed_at.isoformat(),
            changed_by_user_id=r.changed_by_user_id,
            change_reason=r.change_reason,
        )
        for r in rows
    ]
