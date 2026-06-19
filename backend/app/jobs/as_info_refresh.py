"""Job: refresh as_info_cache from static asinfo.txt and optionally RIPEstat."""
from __future__ import annotations

import logging
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import UTC, datetime, timedelta
from pathlib import Path

from app.db.base import SessionLocal
from app.models.as_info import AsInfoCache
from app.models.maintenance import JobRun, MaintenanceJob

LOGGER = logging.getLogger("as_stats.jobs.as_info_refresh")

ASINFO_TXT_PATH = "/app/asinfo.txt"
RIPESTAT_URL = "https://stat.ripe.net/data/as-overview/data.json?resource=AS{asn}"
STATIC_TTL_DAYS = 30
RIPESTAT_TTL_HOURS = 24
RIPESTAT_TIMEOUT_SECONDS = 5
RIPESTAT_MAX_WORKERS = 20


def _bootstrap_from_file(db, job_id: int) -> int:
    path = Path(ASINFO_TXT_PATH)
    if not path.exists():
        return 0

    count = 0
    now = datetime.now(UTC)
    expires = now + timedelta(days=STATIC_TTL_DAYS)

    for line in path.read_text(encoding="utf-8", errors="ignore").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split("\t")
        if len(parts) < 2:
            continue
        try:
            asn = int(parts[0].strip())
        except ValueError:
            continue
        # Format: ASN\thandle\tname,CC\tCC
        raw_name = parts[2].strip() if len(parts) > 2 else parts[1].strip()
        as_name = raw_name.rsplit(",", 1)[0].strip() if "," in raw_name else raw_name
        country_code = parts[3].strip() if len(parts) > 3 else None

        existing = db.get(AsInfoCache, asn)
        if existing:
            continue

        db.add(AsInfoCache(
            asn=asn,
            as_name=as_name,
            country_code=country_code,
            source="asinfo_txt",
            source_updated_at=now,
            expires_at=expires,
        ))
        count += 1
        if count % 1000 == 0:
            db.flush()

    db.flush()
    return count


def _fetch_ripestat(asn: int) -> dict | None:
    url = RIPESTAT_URL.format(asn=asn)
    try:
        with urllib.request.urlopen(url, timeout=RIPESTAT_TIMEOUT_SECONDS) as resp:  # noqa: S310
            import json
            data = json.loads(resp.read())
            resource = data.get("data", {})
            holder = resource.get("holder", "")
            announced = resource.get("announced", False)
            if not announced:
                return None
            return {"as_name": holder, "source": "ripestat"}
    except Exception as exc:  # noqa: BLE001
        LOGGER.debug("ripestat fetch failed for AS%s: %s", asn, exc)
        return None


def _fetch_ripestat_many(asns: list[int]) -> dict[int, dict | None]:
    """Fetch RIPEstat for multiple ASNs concurrently."""
    results: dict[int, dict | None] = {}
    with ThreadPoolExecutor(max_workers=RIPESTAT_MAX_WORKERS) as executor:
        future_to_asn = {executor.submit(_fetch_ripestat, asn): asn for asn in asns}
        for future in as_completed(future_to_asn):
            results[future_to_asn[future]] = future.result()
    return results


def run_as_info_refresh() -> None:
    db = SessionLocal()
    started_at = datetime.now(UTC)
    job_run = None
    try:
        job = db.query(MaintenanceJob).filter(MaintenanceJob.job_name == "as_info_cache_refresh").one_or_none()
        if not job:
            job = MaintenanceJob(
                job_name="as_info_cache_refresh",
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

        bootstrapped = _bootstrap_from_file(db, job_run.id)
        db.commit()

        # Seed cache for ASNs seen in ClickHouse traffic but not yet in as_info_cache
        from app.db.clickhouse import get_clickhouse_client
        from sqlalchemy import text as _text
        ch = get_clickhouse_client()
        cached_asns = set(db.execute(_text("SELECT asn FROM as_info_cache")).scalars().all())
        ch_result = ch.query(
            "SELECT DISTINCT asn FROM traffic_5m LIMIT 10000",
            settings={"max_execution_time": 10},
        )
        unknown_asns = [row[0] for row in ch_result.result_rows if row[0] not in cached_asns][:500]
        seeded = 0
        if unknown_asns:
            now = datetime.now(UTC)
            infos = _fetch_ripestat_many(list(unknown_asns))
            for unknown_asn, info in infos.items():
                expires = now + timedelta(hours=RIPESTAT_TTL_HOURS if info else 1)
                db.add(AsInfoCache(
                    asn=unknown_asn,
                    as_name=info["as_name"] if info else None,
                    source=info["source"] if info else "ripestat_miss",
                    source_updated_at=now,
                    expires_at=expires,
                ))
                seeded += 1
            db.flush()
            LOGGER.info("as_info_refresh seeded %s unknown ASNs", seeded)

        now = datetime.now(UTC)
        stale = db.query(AsInfoCache).filter(AsInfoCache.expires_at < now).limit(2000).all()
        refreshed = 0
        if stale:
            stale_infos = _fetch_ripestat_many([entry.asn for entry in stale])
            for entry in stale:
                info = stale_infos.get(entry.asn)
                if info:
                    entry.as_name = info["as_name"]
                    entry.source = info["source"]
                    entry.source_updated_at = now
                    entry.expires_at = now + timedelta(hours=RIPESTAT_TTL_HOURS)
                    entry.updated_at = now
                    refreshed += 1
                else:
                    # extend stale-if-error by 1 hour to avoid visual holes
                    entry.expires_at = now + timedelta(hours=1)
                    entry.updated_at = now
            db.flush()

        finished_at = datetime.now(UTC)
        job_run.finished_at = finished_at
        job_run.status = "success"
        job_run.rows_processed = bootstrapped + seeded + refreshed
        job_run.run_meta = {"bootstrapped": bootstrapped, "seeded": seeded, "refreshed": refreshed}
        job.last_finished_at = finished_at
        db.commit()
        LOGGER.info("as_info_refresh done bootstrapped=%s refreshed=%s", bootstrapped, refreshed)

    except Exception as exc:
        LOGGER.exception("as_info_refresh failed: %s", exc)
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
