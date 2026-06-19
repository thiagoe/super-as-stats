import urllib.request
import urllib.error
import json as _json

from fastapi import APIRouter
from sqlalchemy import text

from app.db.base import SessionLocal

router = APIRouter(tags=["health"])


@router.get("/health")
def health():
    try:
        db = SessionLocal()
        db.execute(text("select 1"))
        db.close()
        db_ok = True
    except Exception:  # noqa: BLE001
        db_ok = False

    if not db_ok:
        return {"status": "degraded", "db": "unavailable"}
    return {"status": "ok", "db": "ok"}


@router.get("/ready")
def ready():
    try:
        db = SessionLocal()
        # Check schema via alembic_version if present, else fall back to table existence check
        try:
            version = db.execute(text("select version_num from alembic_version limit 1")).scalar_one_or_none()
            schema_ready = version is not None
        except Exception:  # noqa: BLE001
            db.rollback()
            # No alembic yet — verify schema via key table existence
            count = db.execute(
                text("select count(*) from information_schema.tables where table_schema='public' and table_name='traffic_5m'")
            ).scalar()
            schema_ready = count > 0
        db.close()
    except Exception:  # noqa: BLE001
        schema_ready = False

    if not schema_ready:
        from fastapi import HTTPException, status
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="schema not ready")

    return {"status": "ready"}


@router.get("/health/gaps")
def health_gaps():
    from app.jobs.bucket_gap_detector import get_last_gap_summary
    summary = get_last_gap_summary()
    if not summary:
        return {"status": "no_data", "detail": "gap detector has not run yet"}
    return summary


@router.get("/health/collector")
def health_collector():
    from app.core.config import get_settings
    base = get_settings().collector_health_url.rstrip("/")
    result: dict = {"reachable": False, "health": None, "metrics": None}
    try:
        with urllib.request.urlopen(f"{base}/health", timeout=3) as resp:
            result["health"] = _json.loads(resp.read())
            result["reachable"] = True
    except Exception as exc:  # noqa: BLE001
        result["error"] = str(exc)
    if result["reachable"]:
        try:
            with urllib.request.urlopen(f"{base}/metrics", timeout=3) as resp:
                result["metrics"] = _json.loads(resp.read())
        except Exception:  # noqa: BLE001
            pass
    return result
