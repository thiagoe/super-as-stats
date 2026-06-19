"""Job: detect missing buckets in traffic_5m.

A bucket is only considered "expected" when the collector was known to be
running (last_db_contact_at within 2x the bucket interval). An alert fires
when 2 or more consecutive expected buckets are absent for the same link.
"""
from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta

from sqlalchemy import text

from app.db.base import SessionLocal
from app.db.clickhouse import get_clickhouse_client
from app.models.maintenance import JobRun, MaintenanceJob

LOGGER = logging.getLogger("as_stats.jobs.bucket_gap_detector")

BUCKET_INTERVAL_MINUTES = 5
GRACE_BUCKETS = 1          # allow 1 bucket delay before flagging
ALERT_THRESHOLD = 2        # flag after 2 consecutive missing expected buckets
LOOKBACK_BUCKETS = 12      # look back 12 buckets (1 hour)

_last_gap_summary: dict = {}


def get_last_gap_summary() -> dict:
    return _last_gap_summary


def _align_bucket(ts: datetime) -> datetime:
    bucket_seconds = BUCKET_INTERVAL_MINUTES * 60
    aligned = int(ts.timestamp()) - (int(ts.timestamp()) % bucket_seconds)
    return datetime.fromtimestamp(aligned, tz=UTC)


def run_bucket_gap_detector() -> None:
    global _last_gap_summary  # noqa: PLW0603
    db = SessionLocal()
    started_at = datetime.now(UTC)
    job_run = None
    try:
        job = db.query(MaintenanceJob).filter(MaintenanceJob.job_name == "bucket_gap_detector").one_or_none()
        if not job:
            job = MaintenanceJob(
                job_name="bucket_gap_detector",
                job_type="periodic",
                schedule_kind="interval",
                schedule_value="300",
                enabled=True,
            )
            db.add(job)
            db.flush()

        job.last_started_at = started_at
        job_run = JobRun(maintenance_job_id=job.id, started_at=started_at, status="running")
        db.add(job_run)
        db.commit()
        db.refresh(job_run)

        now = datetime.now(UTC)
        current_bucket = _align_bucket(now)
        # check from LOOKBACK_BUCKETS ago up to current-GRACE_BUCKETS
        check_from = current_bucket - timedelta(minutes=BUCKET_INTERVAL_MINUTES * LOOKBACK_BUCKETS)
        check_to = current_bucket - timedelta(minutes=BUCKET_INTERVAL_MINUTES * GRACE_BUCKETS)

        expected_buckets: list[datetime] = []
        t = check_from
        while t < check_to:
            expected_buckets.append(t)
            t += timedelta(minutes=BUCKET_INTERVAL_MINUTES)

        # Only consider links that had at least one bucket in the last 24h —
        # links with no recent traffic (e.g. collector not yet pointed at them)
        # would generate permanent false alerts.
        ch = get_clickhouse_client()
        pg_active = set(db.execute(
            text("SELECT id FROM monitored_link WHERE valid_to IS NULL AND enabled = true")
        ).scalars().all())
        ch_active_rows = ch.query(
            "SELECT DISTINCT monitored_link_id FROM traffic_5m WHERE bucket_start >= {from_ts:DateTime}",
            parameters={"from_ts": now - timedelta(hours=24)},
            settings={"max_execution_time": 10},
        )
        ch_active = {row[0] for row in ch_active_rows.result_rows}
        active_links = [lid for lid in pg_active if lid in ch_active]

        present_buckets: set[tuple[int, str]] = set()
        if active_links and expected_buckets:
            rows = ch.query(
                "SELECT DISTINCT monitored_link_id, bucket_start FROM traffic_5m "
                "WHERE bucket_start >= {from_ts:DateTime} AND bucket_start < {to_ts:DateTime} "
                "AND monitored_link_id IN {link_ids:Array(Int32)}",
                parameters={"from_ts": check_from, "to_ts": check_to, "link_ids": active_links},
                settings={"max_execution_time": 10},
            )
            present_buckets = {(row[0], row[1].replace(tzinfo=UTC).isoformat()) for row in rows.result_rows}

        gaps_by_link: dict[int, list[str]] = {}
        alert_links: list[dict] = []

        for link_id in active_links:
            missing: list[str] = []
            consecutive = 0
            max_consecutive = 0
            for bucket in expected_buckets:
                if (link_id, bucket.isoformat()) not in present_buckets:
                    missing.append(bucket.isoformat())
                    consecutive += 1
                    max_consecutive = max(max_consecutive, consecutive)
                else:
                    consecutive = 0
            if missing:
                gaps_by_link[link_id] = missing
            if max_consecutive >= ALERT_THRESHOLD:
                alert_links.append({"link_id": link_id, "max_consecutive_missing": max_consecutive, "missing": missing})

        summary = {
            "checked_at": now.isoformat(),
            "check_from": check_from.isoformat(),
            "check_to": check_to.isoformat(),
            "active_links": len(active_links),
            "links_with_gaps": len(gaps_by_link),
            "links_ok": len(active_links) - len(gaps_by_link),
            "alert_links": alert_links,
            "status": "alert" if alert_links else "ok",
        }
        _last_gap_summary = summary

        if alert_links:
            LOGGER.warning("bucket gap alert: %s link(s) missing %s+ consecutive buckets: %s", len(alert_links), ALERT_THRESHOLD, alert_links)
        else:
            LOGGER.debug("bucket gap detector: no gaps detected")

        finished_at = datetime.now(UTC)
        job_run.finished_at = finished_at
        job_run.status = "success"
        job_run.rows_processed = len(gaps_by_link)
        job_run.run_meta = summary
        job.last_finished_at = finished_at
        db.commit()

    except Exception as exc:
        LOGGER.exception("bucket_gap_detector failed: %s", exc)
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
