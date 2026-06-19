"""Job: sync TimescaleDB retention policies from system_setting values."""
from __future__ import annotations

import logging
from datetime import UTC, datetime

from sqlalchemy import text

from app.db.base import SessionLocal
from app.models.maintenance import JobRun, MaintenanceJob
from app.services.settings import get_setting_value

LOGGER = logging.getLogger("as_stats.jobs.retention_sync")


def run_retention_sync() -> None:
    db = SessionLocal()
    started_at = datetime.now(UTC)
    job_run = None
    try:
        job = db.query(MaintenanceJob).filter(MaintenanceJob.job_name == "retention_sync").one_or_none()
        if not job:
            job = MaintenanceJob(
                job_name="retention_sync",
                job_type="periodic",
                schedule_kind="interval",
                schedule_value="3600",
                enabled=True,
            )
            db.add(job)
            db.flush()

        job.last_started_at = started_at
        job_run = JobRun(maintenance_job_id=job.id, started_at=started_at, status="running")
        db.add(job_run)
        db.commit()
        db.refresh(job_run)

        history_days = int(get_setting_value(db, "history_retention_days", 90))
        peer_days = int(get_setting_value(db, "peer_history_retention_days", 30))

        history_days = max(7, min(365, history_days))
        peer_days = max(7, min(history_days, peer_days))

        # Retention is managed via ClickHouse TTL (set at table creation).
        # This job only logs the configured values for observability.
        LOGGER.info(
            "retention_sync: traffic_5m=%sd traffic_peer_5m=%sd (enforced by ClickHouse TTL)",
            history_days, peer_days,
        )

        finished_at = datetime.now(UTC)
        job_run.finished_at = finished_at
        job_run.status = "success"
        job_run.rows_processed = 0
        job_run.run_meta = {"traffic_5m_days": history_days, "traffic_peer_5m_days": peer_days}
        job.last_finished_at = finished_at
        db.commit()

    except Exception as exc:
        LOGGER.exception("retention_sync failed: %s", exc)
        if job_run:
            try:
                job_run.finished_at = datetime.now(UTC)
                job_run.status = "failed"
                job_run.error_message = str(exc)[:1024]
                db.commit()
            except Exception:  # noqa: BLE001
                pass
    finally:
        db.close()
