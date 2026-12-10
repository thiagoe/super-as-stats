"""Job: refresh bgp_next_hop_peer from PeeringDB IX LAN participant addresses.

The routers export the BGP next-hop (fields 18/63) but not the adjacent AS (field 128).
On IX links the next-hop is the participant's LAN address, which PeeringDB maps to an ASN.
Rows with source='manual' are never touched. The collector is told to reload when the map changes.
"""
from __future__ import annotations

import ipaddress
import json
import logging
import urllib.request
from datetime import UTC, datetime

from sqlalchemy import text

from app.db.base import SessionLocal
from app.services.settings import bump_collector_generation

LOGGER = logging.getLogger("as_stats.jobs.peeringdb_sync")

_URL = "https://www.peeringdb.com/api/netixlan?fields=asn,ipaddr4,ipaddr6,name"
_TIMEOUT = 120


def _fetch() -> dict[str, tuple[int, str | None]]:
    req = urllib.request.Request(_URL, headers={"User-Agent": "as-stats-peer-sync"})
    with urllib.request.urlopen(req, timeout=_TIMEOUT) as resp:
        rows = json.load(resp)["data"]
    mapping: dict[str, tuple[int, str | None]] = {}
    for row in rows:
        asn = row.get("asn")
        if not asn:
            continue
        for key in ("ipaddr4", "ipaddr6"):
            raw = row.get(key)
            if not raw:
                continue
            try:
                ip = ipaddress.ip_address(raw).compressed  # same normalisation the collector applies
            except ValueError:
                continue
            mapping[ip] = (int(asn), (row.get("name") or "")[:255] or None)
    return mapping


def run_peeringdb_sync() -> None:
    mapping = _fetch()
    if len(mapping) < 1000:  # guard against a truncated/empty answer wiping the table
        LOGGER.warning("peeringdb returned only %d addresses, keeping current map", len(mapping))
        return

    db = SessionLocal()
    try:
        current = {
            r[0]: (int(r[1]), r[2])
            for r in db.execute(text("SELECT next_hop, peer_asn, source FROM bgp_next_hop_peer")).all()
        }
        manual = {ip for ip, (_, src) in current.items() if src == "manual"}
        now = datetime.now(UTC)

        upserts = [
            {"ip": ip, "asn": asn, "name": name, "now": now}
            for ip, (asn, name) in mapping.items()
            if ip not in manual and (ip not in current or current[ip][0] != asn)
        ]
        stale = [ip for ip, (_, src) in current.items() if src == "peeringdb" and ip not in mapping]

        if upserts:
            db.execute(
                text(
                    """
                    INSERT INTO bgp_next_hop_peer (next_hop, peer_asn, source, ix_name, updated_at)
                    VALUES (:ip, :asn, 'peeringdb', :name, :now)
                    ON CONFLICT (next_hop) DO UPDATE
                    SET peer_asn = EXCLUDED.peer_asn, ix_name = EXCLUDED.ix_name, updated_at = EXCLUDED.updated_at
                    WHERE bgp_next_hop_peer.source = 'peeringdb'
                    """
                ),
                upserts,
            )
        if stale:
            db.execute(text("DELETE FROM bgp_next_hop_peer WHERE source = 'peeringdb' AND next_hop = ANY(:ips)"), {"ips": stale})
        if upserts or stale:
            bump_collector_generation(db, None, "peeringdb next-hop map")
        db.commit()
        LOGGER.info("peeringdb sync: %d addresses, %d upserted, %d removed", len(mapping), len(upserts), len(stale))
    finally:
        db.close()
