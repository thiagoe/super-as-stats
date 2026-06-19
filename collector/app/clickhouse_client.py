from __future__ import annotations

import threading

import clickhouse_connect

from app.config import get_settings

_local = threading.local()

TRAFFIC_5M_COLUMNS = [
    "bucket_start", "monitored_link_id", "asn", "asn_origin",
    "bytes_v4_in", "bytes_v4_out", "bytes_v6_in", "bytes_v6_out",
    "packets_v4_in", "packets_v4_out", "packets_v6_in", "packets_v6_out",
    "flows_v4_in", "flows_v4_out", "flows_v6_in", "flows_v6_out",
    "created_at",
]

TRAFFIC_PEER_5M_COLUMNS = [
    "bucket_start", "monitored_link_id", "asn", "asn_origin", "peer_asn",
    "bytes_v4_in", "bytes_v4_out", "bytes_v6_in", "bytes_v6_out",
    "packets_v4_in", "packets_v4_out", "packets_v6_in", "packets_v6_out",
    "flows_v4_in", "flows_v4_out", "flows_v6_in", "flows_v6_out",
    "created_at",
]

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


def insert_traffic_5m(rows: list[list]) -> None:
    get_clickhouse_client().insert("traffic_5m", data=rows, column_names=TRAFFIC_5M_COLUMNS)


def insert_traffic_peer_5m(rows: list[list]) -> None:
    get_clickhouse_client().insert("traffic_peer_5m", data=rows, column_names=TRAFFIC_PEER_5M_COLUMNS)
