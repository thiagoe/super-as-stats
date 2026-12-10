from __future__ import annotations

import logging
import threading

import clickhouse_connect

from app.core.config import get_settings

LOGGER = logging.getLogger("as_stats.clickhouse")

_local = threading.local()

_TRAFFIC_5M_DDL = """\
CREATE TABLE IF NOT EXISTS traffic_5m
(
    bucket_start        DateTime('UTC'),
    monitored_link_id   Int32,
    asn                 UInt32,
    asn_origin          Nullable(UInt32),
    bytes_v4_in         Int64,
    bytes_v4_out        Int64,
    bytes_v6_in         Int64,
    bytes_v6_out        Int64,
    packets_v4_in       Int64,
    packets_v4_out      Int64,
    packets_v6_in       Int64,
    packets_v6_out      Int64,
    flows_v4_in         Int64,
    flows_v4_out        Int64,
    flows_v6_in         Int64,
    flows_v6_out        Int64,
    created_at          DateTime('UTC')
) ENGINE = ReplacingMergeTree(created_at)
PARTITION BY toYYYYMM(bucket_start)
ORDER BY (bucket_start, monitored_link_id, asn)
TTL bucket_start + INTERVAL 90 DAY
SETTINGS index_granularity = 8192\
"""

_TRAFFIC_PEER_5M_DDL = """\
CREATE TABLE IF NOT EXISTS traffic_peer_5m
(
    bucket_start        DateTime('UTC'),
    monitored_link_id   Int32,
    asn                 UInt32,
    asn_origin          Nullable(UInt32),
    peer_asn            UInt32,
    bytes_v4_in         Int64,
    bytes_v4_out        Int64,
    bytes_v6_in         Int64,
    bytes_v6_out        Int64,
    packets_v4_in       Int64,
    packets_v4_out      Int64,
    packets_v6_in       Int64,
    packets_v6_out      Int64,
    flows_v4_in         Int64,
    flows_v4_out        Int64,
    flows_v6_in         Int64,
    flows_v6_out        Int64,
    created_at          DateTime('UTC')
) ENGINE = ReplacingMergeTree(created_at)
PARTITION BY toYYYYMM(bucket_start)
ORDER BY (bucket_start, monitored_link_id, asn, peer_asn)
TTL bucket_start + INTERVAL 30 DAY
SETTINGS index_granularity = 8192\
"""


_TRAFFIC_COLUMNS = """\
    bucket_start        DateTime('UTC'),
    monitored_link_id   Int32,
    asn                 UInt32,
    asn_origin          Nullable(UInt32),
    bytes_v4_in         Int64,
    bytes_v4_out        Int64,
    bytes_v6_in         Int64,
    bytes_v6_out        Int64,
    packets_v4_in       Int64,
    packets_v4_out      Int64,
    packets_v6_in       Int64,
    packets_v6_out      Int64,
    flows_v4_in         Int64,
    flows_v4_out        Int64,
    flows_v6_in         Int64,
    flows_v6_out        Int64,
    created_at          DateTime('UTC')\
"""

# Rollups of traffic_5m with identical columns, filled by jobs/traffic_rollup.py.
# Rebuilt idempotently from traffic_5m FINAL (ReplacingMergeTree: latest created_at wins).
_TRAFFIC_1H_DDL = f"""\
CREATE TABLE IF NOT EXISTS traffic_1h
(
{_TRAFFIC_COLUMNS}
) ENGINE = ReplacingMergeTree(created_at)
PARTITION BY toYYYYMM(bucket_start)
ORDER BY (bucket_start, monitored_link_id, asn)
TTL bucket_start + INTERVAL 180 DAY
SETTINGS index_granularity = 8192\
"""

_TRAFFIC_1D_DDL = f"""\
CREATE TABLE IF NOT EXISTS traffic_1d
(
{_TRAFFIC_COLUMNS}
) ENGINE = ReplacingMergeTree(created_at)
PARTITION BY toYear(bucket_start)
ORDER BY (bucket_start, monitored_link_id, asn)
TTL bucket_start + INTERVAL 1825 DAY
SETTINGS index_granularity = 8192\
"""

TRAFFIC_TABLES = ("traffic_5m", "traffic_1h", "traffic_1d", "traffic_peer_5m")


def get_clickhouse_client() -> clickhouse_connect.driver.httpclient.HttpClient:
    if not hasattr(_local, "client"):
        s = get_settings()
        _local.client = clickhouse_connect.get_client(
            host=s.clickhouse_host,
            port=s.clickhouse_port,
            database=s.clickhouse_database,
            username=s.clickhouse_user,
            password=s.clickhouse_password,
        )
    return _local.client


def setup_clickhouse_tables() -> None:
    client = get_clickhouse_client()
    client.command(_TRAFFIC_5M_DDL)
    client.command(_TRAFFIC_PEER_5M_DDL)
    client.command(_TRAFFIC_1H_DDL)
    client.command(_TRAFFIC_1D_DDL)
    LOGGER.info("clickhouse tables ready")
