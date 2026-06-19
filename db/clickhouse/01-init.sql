CREATE TABLE IF NOT EXISTS as_stats.traffic_5m
(
    bucket_start        DateTime('UTC'),
    monitored_link_id   Int32,
    asn                 Int32,
    asn_origin          Nullable(Int32),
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
SETTINGS index_granularity = 8192;

CREATE TABLE IF NOT EXISTS as_stats.traffic_peer_5m
(
    bucket_start        DateTime('UTC'),
    monitored_link_id   Int32,
    asn                 Int32,
    asn_origin          Nullable(Int32),
    peer_asn            Int32,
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
SETTINGS index_granularity = 8192;
