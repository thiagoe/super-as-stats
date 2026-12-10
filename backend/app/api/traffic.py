from __future__ import annotations

import csv
import io
from collections import defaultdict
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_db
from app.db.clickhouse import get_clickhouse_client
from app.models.as_info import AsInfoCache
from app.models.link import MonitoredLink
from app.models.user import User
from app.schemas.traffic import (
    ASHistoryLinkSeries,
    ASHistoryPoint,
    ASHistoryResponse,
    LinkUsageASItem,
    LinkUsageLinkItem,
    LinkUsageResponse,
    LinkUsageSeriesPoint,
    TopASItem,
    TopASLinkBucket,
    TopASLinkSeries,
    TopASResponse,
    TrafficLinkOption,
)

router = APIRouter(prefix="/api/traffic", tags=["traffic"])

_QUERY_TIMEOUT = 15  # seconds


def parse_range(
    from_ts: str | None,
    to_ts: str | None,
) -> tuple[datetime, datetime]:
    to_value = datetime.now(UTC) if to_ts is None else datetime.fromisoformat(to_ts.replace("Z", "+00:00"))
    from_value = to_value - timedelta(hours=24) if from_ts is None else datetime.fromisoformat(from_ts.replace("Z", "+00:00"))
    if from_value >= to_value:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="from must be earlier than to")
    return from_value.astimezone(UTC), to_value.astimezone(UTC)


def _bucket_expr(from_dt: datetime, to_dt: datetime) -> tuple[str, int, str]:
    """Return (clickhouse_time_expression, bucket_seconds, source_table).

    Short ranges read traffic_5m; longer ranges read the hourly/daily rollups
    (jobs/traffic_rollup.py), which hold the same columns and keep longer history.
    Time expressions mirror the legacy rrdtool RRA granularities.
    """
    hours = (to_dt - from_dt).total_seconds() / 3600
    if hours <= 24:
        return "toStartOfFiveMinutes(bucket_start)", 300, "traffic_5m"
    if hours <= 168:   # 7 days → 30-min buckets
        return "toStartOfInterval(bucket_start, toIntervalMinute(30))", 1800, "traffic_5m"
    if hours <= 720:   # 30 days → 2-hour buckets
        return "toStartOfInterval(bucket_start, toIntervalHour(2))", 7200, "traffic_1h"
    if hours <= 2160:  # 90 days → 6-hour buckets
        return "toStartOfInterval(bucket_start, toIntervalHour(6))", 21600, "traffic_1h"
    return "toStartOfDay(bucket_start)", 86400, "traffic_1d"


def resolve_link_ids(db: Session, link_ids: list[int] | None) -> list[int]:
    if link_ids:
        rows = (
            db.query(MonitoredLink.id)
            .filter(MonitoredLink.id.in_(link_ids), MonitoredLink.valid_to.is_(None), MonitoredLink.enabled.is_(True))
            .order_by(MonitoredLink.id.asc())
            .all()
        )
    else:
        rows = (
            db.query(MonitoredLink.id)
            .filter(MonitoredLink.valid_to.is_(None), MonitoredLink.enabled.is_(True))
            .order_by(MonitoredLink.id.asc())
            .all()
        )
    return [row[0] for row in rows]


def _fetch_as_names(db: Session, asns: list[int]) -> dict[int, tuple[str | None, str | None]]:
    """Return {asn: (as_name, country_code)} from PostgreSQL as_info_cache."""
    if not asns:
        return {}
    rows = db.query(AsInfoCache).filter(AsInfoCache.asn.in_(asns)).all()
    return {r.asn: (r.as_name, r.country_code) for r in rows}


@router.get("/links", response_model=list[TrafficLinkOption])
def list_traffic_links(_: User = Depends(get_current_user), db: Session = Depends(get_db)):
    links = (
        db.query(MonitoredLink)
        .filter(MonitoredLink.valid_to.is_(None), MonitoredLink.enabled.is_(True))
        .order_by(MonitoredLink.tag.asc())
        .all()
    )
    return [
        TrafficLinkOption(
            id=item.id,
            tag=item.tag,
            description=item.description,
            color_hex=item.color_hex,
            router_name=item.router_name_snapshot,
            router_ip=item.router_ip_snapshot,
            protocol=item.protocol,
            ifindex=item.ifindex,
            vlan=item.vlan,
        )
        for item in links
    ]


@router.get("/top-as", response_model=TopASResponse, response_model_exclude_none=False)
def top_as(
    from_ts: str | None = Query(default=None, alias="from"),
    to_ts: str | None = Query(default=None, alias="to"),
    link_ids: list[int] | None = Query(default=None),
    limit: int = Query(default=20, ge=1, le=100),
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    from_value, to_value = parse_range(from_ts, to_ts)
    selected_link_ids = resolve_link_ids(db, link_ids)
    if not selected_link_ids:
        return TopASResponse(from_ts=from_value, to_ts=to_value, limit=limit, link_ids=[], items=[])

    bucket_expr, bucket_secs, table = _bucket_expr(from_value, to_value)
    ch = get_clickhouse_client()

    top_rows = ch.query(
        f"""
        SELECT
            asn,
            bytes_v4_in + bytes_v4_out + bytes_v6_in + bytes_v6_out AS total_bytes,
            bytes_v4_in,
            bytes_v4_out,
            bytes_v6_in,
            bytes_v6_out,
            packets_v4_in,
            packets_v4_out,
            packets_v6_in,
            packets_v6_out,
            flows_v4_in,
            flows_v4_out,
            flows_v6_in,
            flows_v6_out
        FROM (
            SELECT
                asn,
                sum(bytes_v4_in)      AS bytes_v4_in,
                sum(bytes_v4_out)     AS bytes_v4_out,
                sum(bytes_v6_in)      AS bytes_v6_in,
                sum(bytes_v6_out)     AS bytes_v6_out,
                sum(packets_v4_in)    AS packets_v4_in,
                sum(packets_v4_out)   AS packets_v4_out,
                sum(packets_v6_in)    AS packets_v6_in,
                sum(packets_v6_out)   AS packets_v6_out,
                sum(flows_v4_in)      AS flows_v4_in,
                sum(flows_v4_out)     AS flows_v4_out,
                sum(flows_v6_in)      AS flows_v6_in,
                sum(flows_v6_out)     AS flows_v6_out
            FROM {table} FINAL
            WHERE bucket_start >= {{from_ts:DateTime}}
              AND bucket_start < {{to_ts:DateTime}}
              AND monitored_link_id IN {{link_ids:Array(Int32)}}
            GROUP BY asn
        )
        ORDER BY total_bytes DESC
        LIMIT {{limit:UInt32}}
        """,
        parameters={"from_ts": from_value, "to_ts": to_value, "link_ids": selected_link_ids, "limit": limit},
        settings={"max_execution_time": _QUERY_TIMEOUT},
    )

    top_data = list(top_rows.named_results())
    top_asns = [row["asn"] for row in top_data]
    if not top_asns:
        return TopASResponse(from_ts=from_value, to_ts=to_value, limit=limit, link_ids=selected_link_ids, items=[], bucket_seconds=300)

    as_info = _fetch_as_names(db, top_asns)

    series_rows = ch.query(
        f"""
        SELECT
            asn,
            monitored_link_id,
            {bucket_expr}         AS bkt,
            sum(bytes_v4_in)      AS bytes_v4_in,
            sum(bytes_v4_out)     AS bytes_v4_out,
            sum(bytes_v6_in)      AS bytes_v6_in,
            sum(bytes_v6_out)     AS bytes_v6_out
        FROM {table} FINAL
        WHERE bucket_start >= {{from_ts:DateTime}}
          AND bucket_start < {{to_ts:DateTime}}
          AND monitored_link_id IN {{link_ids:Array(Int32)}}
          AND asn IN {{asns:Array(Int32)}}
        GROUP BY asn, monitored_link_id, bkt
        ORDER BY asn, monitored_link_id, bkt
        """,
        parameters={"from_ts": from_value, "to_ts": to_value, "link_ids": selected_link_ids, "asns": top_asns},
        settings={"max_execution_time": _QUERY_TIMEOUT},
    )

    link_meta = {
        item.id: item
        for item in db.query(MonitoredLink).filter(MonitoredLink.id.in_(selected_link_ids)).all()
    }

    series_map: dict[tuple[int, int], list[TopASLinkBucket]] = defaultdict(list)
    for sr in series_rows.named_results():
        series_map[(sr["asn"], sr["monitored_link_id"])].append(
            TopASLinkBucket(
                bucket_start=sr["bkt"],
                bytes_v4_in=sr["bytes_v4_in"],
                bytes_v4_out=sr["bytes_v4_out"],
                bytes_v6_in=sr["bytes_v6_in"],
                bytes_v6_out=sr["bytes_v6_out"],
            )
        )

    items: list[TopASItem] = []
    for row in top_data:
        asn = row["asn"]
        as_name, country_code = as_info.get(asn, (None, None))
        link_series: list[TopASLinkSeries] = []
        for link_id in selected_link_ids:
            buckets = series_map.get((asn, link_id), [])
            if not buckets:
                continue
            meta = link_meta.get(link_id)
            if not meta:
                continue
            link_series.append(
                TopASLinkSeries(
                    monitored_link_id=link_id,
                    tag=meta.tag,
                    color_hex=meta.color_hex,
                    buckets=buckets,
                )
            )
        items.append(TopASItem(**{**dict(row), "as_name": as_name, "country_code": country_code, "link_series": link_series}))

    return TopASResponse(
        from_ts=from_value,
        to_ts=to_value,
        limit=limit,
        link_ids=selected_link_ids,
        items=items,
        bucket_seconds=bucket_secs,
    )


@router.get("/as-history", response_model=ASHistoryResponse)
def as_history(
    asn: int = Query(..., ge=1),
    from_ts: str | None = Query(default=None, alias="from"),
    to_ts: str | None = Query(default=None, alias="to"),
    link_ids: list[int] | None = Query(default=None),
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    from_value, to_value = parse_range(from_ts, to_ts)
    selected_link_ids = resolve_link_ids(db, link_ids)
    if not selected_link_ids:
        return ASHistoryResponse(asn=asn, from_ts=from_value, to_ts=to_value, link_ids=[], points=[])

    bucket_expr, bucket_secs, table = _bucket_expr(from_value, to_value)
    ch = get_clickhouse_client()
    as_info = _fetch_as_names(db, [asn])
    as_name, country_code = as_info.get(asn, (None, None))

    agg_rows = ch.query(
        f"""
        SELECT
            {bucket_expr}         AS bkt,
            sum(bytes_v4_in)      AS bytes_v4_in,
            sum(bytes_v4_out)     AS bytes_v4_out,
            sum(bytes_v6_in)      AS bytes_v6_in,
            sum(bytes_v6_out)     AS bytes_v6_out,
            sum(packets_v4_in)    AS packets_v4_in,
            sum(packets_v4_out)   AS packets_v4_out,
            sum(packets_v6_in)    AS packets_v6_in,
            sum(packets_v6_out)   AS packets_v6_out,
            sum(flows_v4_in)      AS flows_v4_in,
            sum(flows_v4_out)     AS flows_v4_out,
            sum(flows_v6_in)      AS flows_v6_in,
            sum(flows_v6_out)     AS flows_v6_out
        FROM {table} FINAL
        WHERE bucket_start >= {{from_ts:DateTime}}
          AND bucket_start < {{to_ts:DateTime}}
          AND monitored_link_id IN {{link_ids:Array(Int32)}}
          AND asn = {{asn:Int32}}
        GROUP BY bkt
        ORDER BY bkt ASC
        """,
        parameters={"from_ts": from_value, "to_ts": to_value, "link_ids": selected_link_ids, "asn": asn},
        settings={"max_execution_time": _QUERY_TIMEOUT},
    )

    link_rows = ch.query(
        f"""
        SELECT
            monitored_link_id,
            {bucket_expr}         AS bkt,
            sum(bytes_v4_in)      AS bytes_v4_in,
            sum(bytes_v4_out)     AS bytes_v4_out,
            sum(bytes_v6_in)      AS bytes_v6_in,
            sum(bytes_v6_out)     AS bytes_v6_out
        FROM {table} FINAL
        WHERE bucket_start >= {{from_ts:DateTime}}
          AND bucket_start < {{to_ts:DateTime}}
          AND monitored_link_id IN {{link_ids:Array(Int32)}}
          AND asn = {{asn:Int32}}
        GROUP BY monitored_link_id, bkt
        ORDER BY monitored_link_id, bkt ASC
        """,
        parameters={"from_ts": from_value, "to_ts": to_value, "link_ids": selected_link_ids, "asn": asn},
        settings={"max_execution_time": _QUERY_TIMEOUT},
    )

    link_meta = {
        item.id: item
        for item in db.query(MonitoredLink).filter(MonitoredLink.id.in_(selected_link_ids)).all()
    }
    link_buckets: dict[int, list[TopASLinkBucket]] = defaultdict(list)
    for lr in link_rows.named_results():
        link_buckets[lr["monitored_link_id"]].append(
            TopASLinkBucket(
                bucket_start=lr["bkt"],
                bytes_v4_in=lr["bytes_v4_in"],
                bytes_v4_out=lr["bytes_v4_out"],
                bytes_v6_in=lr["bytes_v6_in"],
                bytes_v6_out=lr["bytes_v6_out"],
            )
        )
    link_series = [
        ASHistoryLinkSeries(
            monitored_link_id=link_id,
            tag=link_meta[link_id].tag,
            color_hex=link_meta[link_id].color_hex,
            buckets=link_buckets[link_id],
        )
        for link_id in selected_link_ids
        if link_id in link_meta and link_buckets[link_id]
    ]

    points = []
    for row in agg_rows.named_results():
        row["bucket_start"] = row.pop("bkt")
        points.append(ASHistoryPoint(**row))

    return ASHistoryResponse(
        asn=asn,
        as_name=as_name,
        country_code=country_code,
        from_ts=from_value,
        to_ts=to_value,
        link_ids=selected_link_ids,
        points=points,
        link_series=link_series,
        bucket_seconds=bucket_secs,
    )


@router.get("/link-usage", response_model=LinkUsageResponse)
def link_usage(
    from_ts: str | None = Query(default=None, alias="from"),
    to_ts: str | None = Query(default=None, alias="to"),
    link_ids: list[int] | None = Query(default=None),
    limit: int = Query(default=10, ge=1, le=50),
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    from_value, to_value = parse_range(from_ts, to_ts)
    selected_link_ids = resolve_link_ids(db, link_ids)
    if not selected_link_ids:
        return LinkUsageResponse(from_ts=from_value, to_ts=to_value, limit=limit, link_ids=[], links=[])

    bucket_expr, bucket_secs, table = _bucket_expr(from_value, to_value)
    ch = get_clickhouse_client()

    top_rows = ch.query(
        f"""
        SELECT monitored_link_id, asn, total_bytes
        FROM (
            SELECT
                monitored_link_id,
                asn,
                sum(bytes_v4_in + bytes_v4_out + bytes_v6_in + bytes_v6_out) AS total_bytes,
                row_number() OVER (
                    PARTITION BY monitored_link_id
                    ORDER BY sum(bytes_v4_in + bytes_v4_out + bytes_v6_in + bytes_v6_out) DESC, asn ASC
                ) AS rn
            FROM {table} FINAL
            WHERE bucket_start >= {{from_ts:DateTime}}
              AND bucket_start < {{to_ts:DateTime}}
              AND monitored_link_id IN {{link_ids:Array(Int32)}}
            GROUP BY monitored_link_id, asn
        )
        WHERE rn <= {{limit:UInt32}}
        ORDER BY monitored_link_id ASC, total_bytes DESC, asn ASC
        """,
        parameters={"from_ts": from_value, "to_ts": to_value, "link_ids": selected_link_ids, "limit": limit},
        settings={"max_execution_time": _QUERY_TIMEOUT},
    )

    top_asns_by_link: dict[int, set[int]] = defaultdict(set)
    top_bytes_map: dict[tuple[int, int], int] = {}
    all_asns: set[int] = set()
    for row in top_rows.named_results():
        top_asns_by_link[row["monitored_link_id"]].add(row["asn"])
        top_bytes_map[(row["monitored_link_id"], row["asn"])] = row["total_bytes"]
        all_asns.add(row["asn"])

    as_info = _fetch_as_names(db, list(all_asns))
    top_asns_all = list(all_asns)

    detail_rows = ch.query(
        f"""
        SELECT
            monitored_link_id,
            asn,
            {bucket_expr}         AS bkt,
            sum(bytes_v4_in)      AS bytes_v4_in,
            sum(bytes_v4_out)     AS bytes_v4_out,
            sum(bytes_v6_in)      AS bytes_v6_in,
            sum(bytes_v6_out)     AS bytes_v6_out
        FROM {table} FINAL
        WHERE bucket_start >= {{from_ts:DateTime}}
          AND bucket_start < {{to_ts:DateTime}}
          AND monitored_link_id IN {{link_ids:Array(Int32)}}
          AND asn IN {{top_asns:Array(Int32)}}
        GROUP BY monitored_link_id, asn, bkt
        ORDER BY monitored_link_id ASC, asn ASC, bkt ASC
        """,
        parameters={"from_ts": from_value, "to_ts": to_value, "link_ids": selected_link_ids, "top_asns": top_asns_all},
        settings={"max_execution_time": _QUERY_TIMEOUT},
    )

    link_meta = {
        item.id: item
        for item in db.query(MonitoredLink).filter(MonitoredLink.id.in_(selected_link_ids)).all()
    }

    series_map: dict[tuple[int, int], list[LinkUsageSeriesPoint]] = defaultdict(list)
    for row in detail_rows.named_results():
        link_id = row["monitored_link_id"]
        asn = row["asn"]
        if asn not in top_asns_by_link.get(link_id, set()):
            continue
        total_bytes = row["bytes_v4_in"] + row["bytes_v4_out"] + row["bytes_v6_in"] + row["bytes_v6_out"]
        series_map[(link_id, asn)].append(
            LinkUsageSeriesPoint(
                bucket_start=row["bkt"],
                total_bytes=total_bytes,
                bytes_v4_in=row["bytes_v4_in"],
                bytes_v4_out=row["bytes_v4_out"],
                bytes_v6_in=row["bytes_v6_in"],
                bytes_v6_out=row["bytes_v6_out"],
            )
        )

    response_links: list[LinkUsageLinkItem] = []
    for link_id in selected_link_ids:
        meta = link_meta.get(link_id)
        if not meta:
            continue
        items = []
        for asn in sorted(top_asns_by_link.get(link_id, set()), key=lambda v: (-top_bytes_map[(link_id, v)], v)):
            as_name, _ = as_info.get(asn, (None, None))
            items.append(
                LinkUsageASItem(
                    asn=asn,
                    as_name=as_name,
                    total_bytes=top_bytes_map[(link_id, asn)],
                    series=series_map.get((link_id, asn), []),
                )
            )
        response_links.append(
            LinkUsageLinkItem(
                monitored_link_id=link_id,
                tag=meta.tag,
                description=meta.description,
                color_hex=meta.color_hex,
                items=items,
            )
        )

    return LinkUsageResponse(
        from_ts=from_value,
        to_ts=to_value,
        limit=limit,
        link_ids=selected_link_ids,
        links=response_links,
        bucket_seconds=bucket_secs,
    )


@router.get("/export")
def export_traffic(
    from_ts: str | None = Query(default=None, alias="from"),
    to_ts: str | None = Query(default=None, alias="to"),
    link_ids: list[int] | None = Query(default=None),
    asn: int | None = Query(default=None),
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    from_value, to_value = parse_range(from_ts, to_ts)
    selected_link_ids = resolve_link_ids(db, link_ids)
    ch = get_clickhouse_client()

    where_parts = [
        "bucket_start >= {from_ts:DateTime}",
        "bucket_start < {to_ts:DateTime}",
    ]
    params: dict = {"from_ts": from_value, "to_ts": to_value}
    if selected_link_ids:
        where_parts.append("monitored_link_id IN {link_ids:Array(Int32)}")
        params["link_ids"] = selected_link_ids
    if asn is not None:
        where_parts.append("asn = {asn:Int32}")
        params["asn"] = asn

    rows = ch.query(
        f"""
        SELECT
            bucket_start, monitored_link_id, asn,
            bytes_v4_in, bytes_v4_out, bytes_v6_in, bytes_v6_out,
            packets_v4_in, packets_v4_out, packets_v6_in, packets_v6_out,
            flows_v4_in, flows_v4_out, flows_v6_in, flows_v6_out
        FROM traffic_5m FINAL
        WHERE {' AND '.join(where_parts)}
        ORDER BY bucket_start ASC, monitored_link_id ASC, asn ASC
        LIMIT 100000
        """,
        parameters=params,
        settings={"max_execution_time": _QUERY_TIMEOUT},
    )

    # Enrich with link tags and AS names from PostgreSQL
    row_list = list(rows.named_results())
    link_ids_seen = {r["monitored_link_id"] for r in row_list}
    asns_seen = {r["asn"] for r in row_list}
    link_tags = {
        item.id: item.tag
        for item in db.query(MonitoredLink).filter(MonitoredLink.id.in_(link_ids_seen)).all()
    }
    as_names = _fetch_as_names(db, list(asns_seen))

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow([
        "bucket_start", "monitored_link_id", "link_tag", "asn", "as_name", "country_code",
        "bytes_v4_in", "bytes_v4_out", "bytes_v6_in", "bytes_v6_out",
        "packets_v4_in", "packets_v4_out", "packets_v6_in", "packets_v6_out",
        "flows_v4_in", "flows_v4_out", "flows_v6_in", "flows_v6_out",
    ])
    for row in row_list:
        a_name, country = as_names.get(row["asn"], (None, None))
        writer.writerow([
            row["bucket_start"].isoformat(),
            row["monitored_link_id"],
            link_tags.get(row["monitored_link_id"], ""),
            row["asn"],
            a_name or "",
            country or "",
            row["bytes_v4_in"], row["bytes_v4_out"], row["bytes_v6_in"], row["bytes_v6_out"],
            row["packets_v4_in"], row["packets_v4_out"], row["packets_v6_in"], row["packets_v6_out"],
            row["flows_v4_in"], row["flows_v4_out"], row["flows_v6_in"], row["flows_v6_out"],
        ])

    output.seek(0)
    filename = f"traffic_{from_value.strftime('%Y%m%d')}_{to_value.strftime('%Y%m%d')}.csv"
    return StreamingResponse(
        iter([output.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
