#!/usr/bin/env python3
from __future__ import annotations

import subprocess
import sys


QUERY = (
    "SELECT bucket_start, monitored_link_id, asn, "
    "bytes_v4_in, bytes_v4_out, bytes_v6_in, bytes_v6_out, "
    "packets_v4_in, packets_v4_out, flows_v4_in, flows_v4_out "
    "FROM as_stats.traffic_5m "
    "ORDER BY bucket_start DESC, monitored_link_id ASC, asn ASC "
    "LIMIT 20"
)


def main() -> int:
    cmd = [
        "docker",
        "compose",
        "exec",
        "-T",
        "clickhouse",
        "clickhouse-client",
        "--user", "default",
        "--password", "as_stats_ch",
        "--query", QUERY,
    ]
    return subprocess.call(cmd)


if __name__ == "__main__":
    raise SystemExit(main())
