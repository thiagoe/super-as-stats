#!/usr/bin/env python3
from __future__ import annotations

import argparse
import ipaddress
import socket
import struct
import time
from pathlib import Path


DEST_HOST = "127.0.0.1"
DEST_PORT = 9000
SOURCE_ID = 1
TEMPLATE_ID = 256


def build_header(count: int, sequence_number: int) -> bytes:
    version = 9
    sys_uptime = 1
    unix_secs = int(time.time())
    return struct.pack("!HHIIII", version, count, sys_uptime, unix_secs, sequence_number, SOURCE_ID)


def build_template_packet() -> bytes:
    fields = [
        (1, 4),   # IN_BYTES
        (2, 4),   # IN_PKTS
        (10, 2),  # INPUT_SNMP
        (14, 2),  # OUTPUT_SNMP
        (16, 2),  # SRC_AS
        (17, 2),  # DST_AS
        (8, 4),   # IPV4_SRC_ADDR
        (12, 4),  # IPV4_DST_ADDR
    ]
    template_record = struct.pack("!HH", TEMPLATE_ID, len(fields)) + b"".join(
        struct.pack("!HH", field_type, field_length) for field_type, field_length in fields
    )
    flowset_length = 4 + len(template_record)
    template_flowset = struct.pack("!HH", 0, flowset_length) + template_record
    return build_header(count=1, sequence_number=1) + template_flowset


def build_data_packet() -> bytes:
    record = struct.pack(
        "!IIHHHH4s4s",
        123456,  # IN_BYTES
        321,     # IN_PKTS
        10,      # INPUT_SNMP
        20,      # OUTPUT_SNMP
        15169,   # SRC_AS
        0,       # DST_AS
        ipaddress.IPv4Address("203.0.113.10").packed,
        ipaddress.IPv4Address("198.51.100.20").packed,
    )
    data_flowset = struct.pack("!HH", TEMPLATE_ID, 4 + len(record)) + record
    return build_header(count=1, sequence_number=2) + data_flowset


def dump_packets(directory: Path) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "netflow_v9_template.bin").write_bytes(build_template_packet())
    (directory / "netflow_v9_data.bin").write_bytes(build_data_packet())
    print(f"wrote packets to {directory}")


def send_packets() -> None:
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.sendto(build_template_packet(), (DEST_HOST, DEST_PORT))
        time.sleep(0.25)
        sock.sendto(build_data_packet(), (DEST_HOST, DEST_PORT))
    finally:
        sock.close()
    print("sent NetFlow v9 template + data packet to", f"{DEST_HOST}:{DEST_PORT}")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dump-dir", type=Path, default=None)
    args = parser.parse_args()
    if args.dump_dir is not None:
        dump_packets(args.dump_dir)
        return
    send_packets()


if __name__ == "__main__":
    main()
