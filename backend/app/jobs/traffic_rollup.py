"""Job: maintain traffic_1h / traffic_1d rollups from traffic_5m.

Each run:
  1. backfills any whole day present in the source table but missing in the rollup
     (first run copies the full existing history, one day per INSERT);
  2. recomputes the recent window (hours/days that can still receive data).

Rollup rows are recomputed from the source with FINAL and re-inserted with a newer
created_at, so ReplacingMergeTree keeps only the latest computation: re-running is safe.
"""
from __future__ import annotations

import logging
from datetime import UTC, date, datetime, timedelta

from app.db.clickhouse import get_clickhouse_client

LOGGER = logging.getLogger("as_stats.jobs.traffic_rollup")

_SUM_COLUMNS = (
    "bytes_v4_in", "bytes_v4_out", "bytes_v6_in", "bytes_v6_out",
    "packets_v4_in", "packets_v4_out", "packets_v6_in", "packets_v6_out",
    "flows_v4_in", "flows_v4_out", "flows_v6_in", "flows_v6_out",
)

# (target, source, time function, recent window recomputed on every run)
_LEVELS = (
    ("traffic_1h", "traffic_5m", "toStartOfHour", timedelta(hours=3)),
    ("traffic_1d", "traffic_1h", "toStartOfDay", timedelta(days=2)),
)


def _rollup_range(target: str, source: str, time_fn: str, start: datetime, end: datetime) -> None:
    cols = ", ".join(_SUM_COLUMNS)
    # sums are left unaliased: an alias equal to a column name breaks the 24.8 analyzer
    sums = ", ".join(f"sum({c})" for c in _SUM_COLUMNS)
    get_clickhouse_client().command(
        f"""
        INSERT INTO {target} (bucket_start, monitored_link_id, asn, asn_origin, {cols}, created_at)
        SELECT {time_fn}(bucket_start) AS bkt, monitored_link_id, asn, any(asn_origin), {sums}, now()
        FROM {source} FINAL
        WHERE bucket_start >= {{start:DateTime('UTC')}} AND bucket_start < {{end:DateTime('UTC')}}
        GROUP BY bkt, monitored_link_id, asn
        """,
        parameters={"start": start, "end": end},
    )


def _missing_days(target: str, source: str) -> list[date]:
    ch = get_clickhouse_client()
    src = {r[0] for r in ch.query(f"SELECT DISTINCT toDate(bucket_start) FROM {source}").result_rows}
    dst = {r[0] for r in ch.query(f"SELECT DISTINCT toDate(bucket_start) FROM {target}").result_rows}
    return sorted(src - dst)


def run_traffic_rollup() -> None:
    now = datetime.now(UTC).replace(second=0, microsecond=0)
    for target, source, time_fn, window in _LEVELS:
        missing = _missing_days(target, source)
        if missing:
            LOGGER.info("%s: backfilling %d day(s) from %s (%s .. %s)", target, len(missing), source, missing[0], missing[-1])
        for day in missing:
            start = datetime(day.year, day.month, day.day, tzinfo=UTC)
            _rollup_range(target, source, time_fn, start, start + timedelta(days=1))

        if time_fn == "toStartOfHour":
            start = now.replace(minute=0) - window
        else:
            start = now.replace(hour=0, minute=0) - window
        _rollup_range(target, source, time_fn, start, now + timedelta(minutes=5))
    LOGGER.debug("traffic rollup complete")
