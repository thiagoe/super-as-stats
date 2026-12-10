from __future__ import annotations

import json
import logging
import queue
import signal
import socket
import threading
import time
from datetime import UTC, datetime
from http.server import BaseHTTPRequestHandler, HTTPServer

import netflow
from netflow.ipfix import IPFIXTemplateNotRecognized
from netflow.utils import UnknownExportVersion
from netflow.v9 import V9TemplateNotRecognized
from sqlalchemy import text

from app.clickhouse_client import insert_traffic_5m, insert_traffic_peer_5m, setup_clickhouse_tables
from app.config import get_settings
from app.db import SessionLocal
from app.models import BucketCounters, BucketPeerCounters, ConfigSnapshot, LinkConfig, ListenerConfig, ListenerWorker, PacketEnvelope, PendingFlushBucket, PendingFlushPeerBucket
from app.state import CollectorState, load_state, mark_contact, mark_reload, persist_state

LOGGER = logging.getLogger("as_stats.collector")


def align_bucket_start(moment: datetime, bucket_interval_minutes: int) -> datetime:
    bucket_seconds = bucket_interval_minutes * 60
    timestamp = int(moment.timestamp())
    aligned = timestamp - (timestamp % bucket_seconds)
    return datetime.fromtimestamp(aligned, tz=UTC)


class CollectorRuntime:
    def __init__(self) -> None:
        self.settings = get_settings()
        self.state = load_state(self.settings.collector_state_file)
        self.packet_queue: queue.Queue[PacketEnvelope] = queue.Queue(maxsize=self.settings.queue_maxsize)
        self.shutdown = threading.Event()
        self.active_snapshot = ConfigSnapshot(generation=0, listeners=[], links=[])
        self.listener_workers: dict[int, ListenerWorker] = {}
        self.link_index: dict[tuple[str, int, int | None], int] = {}
        self.link_configs_by_id: dict[int, LinkConfig] = {}
        self.bucket_lock = threading.Lock()
        self.bucket_traffic: dict[tuple[datetime, int, int], BucketCounters] = {}
        self.bucket_peer_traffic: dict[tuple[datetime, int, int, int], BucketPeerCounters] = {}
        self.peer_collection_enabled: bool = False
        self.next_hop_peer: dict[str, int] = {}  # BGP next-hop IP -> adjacent AS (bgp_next_hop_peer)
        self.templates: dict[str, dict[str, dict]] = {}  # keyed by router_ip
        # metrics
        self._packets_received: int = 0
        self._packets_dropped: int = 0
        self._parse_errors: int = 0
        self._unsupported_version: int = 0
        self._flush_count: int = 0
        self._last_flush_rows: int = 0
        self._last_flush_at: datetime | None = None
        self._last_bucket_persisted: datetime | None = None
        self._metrics_lock = threading.Lock()

    def handle_shutdown_signal(self, signum, _frame) -> None:  # noqa: ANN001
        LOGGER.info("shutdown signal received signum=%s", signum)
        self.shutdown.set()

    def wait_for_initial_snapshot(self) -> None:
        while not self.shutdown.is_set():
            try:
                self.load_snapshot(force=True)
                return
            except Exception as exc:  # noqa: BLE001
                LOGGER.warning("initial config load unavailable, retrying in 5s: %s", exc)
                time.sleep(5)

    def load_snapshot(self, force: bool = False) -> ConfigSnapshot:
        db = SessionLocal()
        try:
            generation = db.execute(
                text("select value_json->>'value' from system_setting where key = 'collector_config_generation'")
            ).scalar_one_or_none()
            generation_value = int(generation or 0)
            self.state = mark_contact(self.state)
            must_reload = force or generation_value != self.state.last_generation_seen
            if not must_reload:
                persist_state(self.settings.collector_state_file, self.state)
                return self.active_snapshot

            listener_rows = db.execute(
                text(
                    """
                    select clv.id, clv.protocol, clv.bind_host, clv.port
                    from collector_listener_version clv
                    where clv.valid_to is null and clv.enabled = true
                    order by clv.id asc
                    """
                )
            ).all()
            link_rows = db.execute(
                text(
                    """
                    select ml.id, ml.router_ip_snapshot, ml.ifindex, ml.vlan, ml.protocol, ml.sampling_rate_in, ml.sampling_rate_out, ml.peer_asn
                    from monitored_link ml
                    where ml.valid_to is null and ml.enabled = true and ml.protocol is not null
                    order by ml.id asc
                    """
                )
            ).all()
            snapshot = ConfigSnapshot(
                generation=generation_value,
                listeners=[
                    ListenerConfig(listener_id=row[0], protocol=row[1], bind_host=row[2], port=row[3]) for row in listener_rows
                ],
                links=[
                    LinkConfig(
                        link_id=row[0],
                        router_ip=row[1],
                        ifindex=row[2],
                        vlan=row[3],
                        protocol=row[4],
                        sampling_rate_in=row[5],
                        sampling_rate_out=row[6],
                        peer_asn=int(row[7]) if row[7] else None,
                    )
                    for row in link_rows
                ],
            )
            peer_enabled_raw = db.execute(
                text("select value_json->>'value' from system_setting where key = 'peer_collection_enabled'")
            ).scalar_one_or_none()
            self.peer_collection_enabled = str(peer_enabled_raw).lower() in ("true", "1") if peer_enabled_raw else False
            if db.execute(text("select to_regclass('bgp_next_hop_peer')")).scalar_one_or_none():
                self.next_hop_peer = {
                    row[0]: int(row[1]) for row in db.execute(text("select next_hop, peer_asn from bgp_next_hop_peer")).all()
                }

            self.active_snapshot = snapshot
            self.rebuild_link_index(snapshot)
            self.reconcile_listener_workers(snapshot)
            self.state = mark_reload(self.state, generation_value)
            persist_state(self.settings.collector_state_file, self.state)
            LOGGER.info(
                "collector config reload completed generation=%s links=%s listeners=%s peer_collection=%s next_hop_peers=%s",
                generation_value,
                len(snapshot.links),
                len(snapshot.listeners),
                self.peer_collection_enabled,
                len(self.next_hop_peer),
            )
            return snapshot
        finally:
            db.close()

    def rebuild_link_index(self, snapshot: ConfigSnapshot) -> None:
        next_index: dict[tuple[str, int, int | None], int] = {}
        next_link_configs: dict[int, LinkConfig] = {}
        for link in snapshot.links:
            next_index[(link.router_ip, link.ifindex, link.vlan)] = link.link_id
            next_link_configs[link.link_id] = link
        self.link_index = next_index
        self.link_configs_by_id = next_link_configs

    def reconcile_listener_workers(self, snapshot: ConfigSnapshot) -> None:
        desired = {listener.listener_id: listener for listener in snapshot.listeners}
        current_ids = set(self.listener_workers.keys())
        desired_ids = set(desired.keys())

        for listener_id in current_ids - desired_ids:
            self.stop_listener_worker(listener_id)

        for listener_id, listener in desired.items():
            worker = self.listener_workers.get(listener_id)
            if worker and self._listener_matches(worker.config, listener):
                continue
            if worker:
                self.stop_listener_worker(listener_id)
            self.start_listener_worker(listener)

    def _listener_matches(self, current: ListenerConfig, desired: ListenerConfig) -> bool:
        return (
            current.protocol == desired.protocol
            and current.bind_host == desired.bind_host
            and current.port == desired.port
        )

    def start_listener_worker(self, listener: ListenerConfig) -> None:
        stop_event = threading.Event()
        thread = threading.Thread(target=self.listener_loop, args=(listener, stop_event), daemon=True)
        thread.start()
        self.listener_workers[listener.listener_id] = ListenerWorker(config=listener, stop_event=stop_event, thread=thread)

    def stop_listener_worker(self, listener_id: int) -> None:
        worker = self.listener_workers.pop(listener_id, None)
        if not worker:
            return
        worker.stop_event.set()
        worker.thread.join(timeout=2)

    def listener_loop(self, listener: ListenerConfig, stop_event: threading.Event) -> None:
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            sock.bind((listener.bind_host, listener.port))
        except OSError as exc:
            LOGGER.exception("failed to bind listener protocol=%s bind=%s port=%s error=%s", listener.protocol, listener.bind_host, listener.port, exc)
            sock.close()
            return

        sock.settimeout(1.0)
        LOGGER.info("listening protocol=%s bind=%s port=%s", listener.protocol, listener.bind_host, listener.port)
        while not self.shutdown.is_set() and not stop_event.is_set():
            try:
                payload, source = sock.recvfrom(65535)
            except socket.timeout:
                continue
            except OSError:
                break
            with self._metrics_lock:
                self._packets_received += 1
            try:
                self.packet_queue.put_nowait(
                    PacketEnvelope(
                        payload=payload,
                        source_ip=source[0],
                        listener_id=listener.listener_id,
                        listener_protocol=listener.protocol,
                    )
                )
            except queue.Full:
                with self._metrics_lock:
                    self._packets_dropped += 1
                LOGGER.warning("packet queue full; dropping packet")
        sock.close()

    def parser_loop(self) -> None:
        while not self.shutdown.is_set():
            try:
                envelope = self.packet_queue.get(timeout=1.0)
            except queue.Empty:
                continue
            try:
                self.process_packet(envelope)
            except Exception as exc:  # noqa: BLE001
                LOGGER.exception("failed to process packet from %s: %s", envelope.source_ip, exc)
            finally:
                self.packet_queue.task_done()

    def process_packet(self, envelope: PacketEnvelope) -> None:
        router_templates = self.templates.setdefault(envelope.source_ip, {"netflow": {}, "ipfix": {}})
        prev_tmpl_count = len(router_templates.get("netflow", {}))
        try:
            try:
                packet = netflow.parse_packet(envelope.payload, router_templates)
            except ValueError:
                packet = netflow.parse_packet(envelope.payload.hex(), router_templates)
            new_tmpl_count = len(router_templates.get("netflow", {}))
            if new_tmpl_count > prev_tmpl_count:
                LOGGER.info("router %s learned templates: %s", envelope.source_ip, list(router_templates.get("netflow", {}).keys()))
        except (V9TemplateNotRecognized, IPFIXTemplateNotRecognized):
            LOGGER.warning("packet from %s skipped due to missing template", envelope.source_ip)
            with self._metrics_lock:
                self._parse_errors += 1
            return
        except UnknownExportVersion as exc:
            LOGGER.warning("unsupported export version from %s: %s", envelope.source_ip, exc)
            with self._metrics_lock:
                self._unsupported_version += 1
            return

        version = getattr(getattr(packet, "header", None), "version", None)
        if envelope.listener_protocol == "netflow_v9" and version != 9:
            LOGGER.warning("listener %s received non-v9 packet version=%s from %s", envelope.listener_id, version, envelope.source_ip)
            return
        if envelope.listener_protocol == "ipfix" and version != 10:
            LOGGER.warning("listener %s received non-ipfix packet version=%s from %s", envelope.listener_id, version, envelope.source_ip)
            return

        for flow in getattr(packet, "_flows", []):
            record = flow.data
            self.process_record(envelope.source_ip, record, envelope.listener_protocol)

    def process_record(self, router_ip: str, record: dict, protocol: str) -> None:
        normalized = self.normalize_record(record, protocol)
        if not normalized:
            return

        src_as = normalized["src_as"]
        dst_as = normalized["dst_as"]
        if src_as == 0 and dst_as == 0:
            return

        if self.peer_collection_enabled:
            self.process_peer(router_ip, normalized, protocol, src_as, dst_as)

        if src_as == 0:
            self.aggregate_flow(
                router_ip=router_ip,
                ifindex=normalized["egress_if"],
                vlan=normalized["vlan_out"],
                protocol=protocol,
                asn=dst_as,
                direction="out",
                ip_version=normalized["ip_version"],
                bytes_count=normalized["bytes"],
                packets_count=normalized["packets"],
                asn_origin=normalized["asn_origin"],
            )
            return

        if dst_as == 0:
            self.aggregate_flow(
                router_ip=router_ip,
                ifindex=normalized["ingress_if"],
                vlan=normalized["vlan_in"],
                protocol=protocol,
                asn=src_as,
                direction="in",
                ip_version=normalized["ip_version"],
                bytes_count=normalized["bytes"],
                packets_count=normalized["packets"],
                asn_origin=normalized["asn_origin"],
            )
            return

        self.aggregate_flow(
            router_ip=router_ip,
            ifindex=normalized["ingress_if"],
            vlan=normalized["vlan_in"],
            protocol=protocol,
            asn=src_as,
            direction="in",
            ip_version=normalized["ip_version"],
            bytes_count=normalized["bytes"],
            packets_count=normalized["packets"],
            asn_origin=normalized["asn_origin"],
        )
        self.aggregate_flow(
            router_ip=router_ip,
            ifindex=normalized["egress_if"],
            vlan=normalized["vlan_out"],
            protocol=protocol,
            asn=dst_as,
            direction="out",
            ip_version=normalized["ip_version"],
            bytes_count=normalized["bytes"],
            packets_count=normalized["packets"],
            asn_origin=normalized["asn_origin"],
        )

    def link_peer_asn(self, router_ip: str, ifindex: int | None, vlan: int | None) -> int | None:
        if ifindex is None:
            return None
        link_id = self.link_index.get((router_ip, ifindex, vlan))
        if link_id is None and vlan is not None:
            link_id = self.link_index.get((router_ip, ifindex, None))
        link = self.link_configs_by_id.get(link_id) if link_id is not None else None
        return link.peer_asn if link else None

    def process_peer(self, router_ip: str, normalized: dict, protocol: str, src_as: int, dst_as: int) -> None:
        """Peer AS per direction, best source first:
        in : exported adjacent-previous AS -> link's fixed peer_asn
        out: exported adjacent-next AS -> BGP next-hop map (IX participants) -> link's fixed peer_asn
        """
        common = dict(
            protocol=protocol,
            ip_version=normalized["ip_version"],
            bytes_count=normalized["bytes"],
            packets_count=normalized["packets"],
            asn_origin=normalized["asn_origin"],
        )
        if src_as:
            peer_in = normalized["peer_in"] or self.link_peer_asn(router_ip, normalized["ingress_if"], normalized["vlan_in"])
            if peer_in:
                self.aggregate_peer_flow(
                    router_ip=router_ip, ifindex=normalized["ingress_if"], vlan=normalized["vlan_in"],
                    asn=src_as, peer_asn=peer_in, direction="in", **common,
                )
        if dst_as:
            peer_out = (
                normalized["peer_out"]
                or self.next_hop_peer.get(normalized["next_hop"] or "")
                or self.link_peer_asn(router_ip, normalized["egress_if"], normalized["vlan_out"])
            )
            if peer_out:
                self.aggregate_peer_flow(
                    router_ip=router_ip, ifindex=normalized["egress_if"], vlan=normalized["vlan_out"],
                    asn=dst_as, peer_asn=peer_out, direction="out", **common,
                )

    def normalize_record(self, record: dict, protocol: str) -> dict | None:
        if protocol == "netflow_v9":
            bytes_count = int(record.get("IN_BYTES") or record.get("OUT_BYTES") or 0)
            packets_count = int(record.get("IN_PKTS") or record.get("OUT_PKTS") or 0)
            ingress_if = record.get("INPUT_SNMP")
            egress_if = record.get("OUTPUT_SNMP")
            src_as = int(record.get("SRC_AS") or 0)
            dst_as = int(record.get("DST_AS") or 0)
            peer_out = int(record.get("BGP_ADJ_NEXT_AS") or 0) or None
            peer_in = int(record.get("BGP_ADJ_PREV_AS") or 0) or None
            # library spells field 63 "BPG_IPV6_NEXT_HOP"
            next_hop = record.get("BGP_IPV4_NEXT_HOP") or record.get("BPG_IPV6_NEXT_HOP") or record.get("BGP_IPV6_NEXT_HOP")
            vlan_in = record.get("SRC_VLAN")
            vlan_out = record.get("DST_VLAN")
            _ip_proto_ver = record.get("IP_PROTOCOL_VERSION")
            if _ip_proto_ver is not None:
                ip_version = int(_ip_proto_ver)
            else:
                ip_version = 6 if ("IPV6_SRC_ADDR" in record or "IPV6_DST_ADDR" in record) else 4
            asn_origin = int(record.get("SRC_AS") or 0) or None
        elif protocol == "ipfix":
            bytes_count = int(record.get("octetDeltaCount") or 0)
            packets_count = int(record.get("packetDeltaCount") or 0)
            ingress_if = record.get("ingressInterface")
            egress_if = record.get("egressInterface")
            src_as = int(record.get("bgpSourceAsNumber") or 0)
            dst_as = int(record.get("bgpDestinationAsNumber") or 0)
            peer_out = int(record.get("bgpNextAdjacentAsNumber") or 0) or None
            peer_in = int(record.get("bgpPrevAdjacentAsNumber") or 0) or None
            next_hop = record.get("bgpNextHopIPv4Address") or record.get("bgpNextHopIPv6Address")
            vlan_in = None
            vlan_out = None
            ip_version = int(record.get("ipVersion") or 0)
            if ip_version == 0:
                ip_version = 6 if ("sourceIPv6Address" in record or "destinationIPv6Address" in record) else 4
            asn_origin = int(record.get("bgpSourceAsNumber") or 0) or None
        else:
            return None

        if ingress_if is None and egress_if is None:
            return None

        return {
            "bytes": bytes_count,
            "packets": packets_count,
            "ingress_if": int(ingress_if) if ingress_if is not None else None,
            "egress_if": int(egress_if) if egress_if is not None else None,
            "src_as": src_as,
            "dst_as": dst_as,
            "peer_in": peer_in,
            "peer_out": peer_out,
            "next_hop": str(next_hop) if next_hop not in (None, "0.0.0.0", "::") else None,
            "vlan_in": int(vlan_in) if vlan_in is not None else None,
            "vlan_out": int(vlan_out) if vlan_out is not None else None,
            "ip_version": ip_version,
            "asn_origin": asn_origin,
        }

    def aggregate_flow(
        self,
        router_ip: str,
        ifindex: int | None,
        vlan: int | None,
        protocol: str,
        asn: int,
        direction: str,
        ip_version: int,
        bytes_count: int,
        packets_count: int,
        asn_origin: int | None,
    ) -> None:
        if ifindex is None or asn == 0:
            return

        link_id = self.link_index.get((router_ip, ifindex, vlan))
        if link_id is None and vlan is not None:
            link_id = self.link_index.get((router_ip, ifindex, None))
        if link_id is None:
            return

        link = self.link_configs_by_id.get(link_id)
        if not link or link.protocol != protocol:
            return

        sampling_rate = link.sampling_rate_in if direction == "in" else link.sampling_rate_out
        normalized_bytes = bytes_count * max(sampling_rate, 1)
        normalized_packets = packets_count * max(sampling_rate, 1)
        bucket_start = align_bucket_start(datetime.now(UTC), self.settings.bucket_interval_minutes)
        bucket_key = (bucket_start, link_id, asn)

        with self.bucket_lock:
            counters = self.bucket_traffic.setdefault(bucket_key, BucketCounters(asn_origin=asn_origin))
            if counters.asn_origin is None:
                counters.asn_origin = asn_origin
            if ip_version == 6:
                if direction == "in":
                    counters.bytes_v6_in += normalized_bytes
                    counters.packets_v6_in += normalized_packets
                    counters.flows_v6_in += 1
                else:
                    counters.bytes_v6_out += normalized_bytes
                    counters.packets_v6_out += normalized_packets
                    counters.flows_v6_out += 1
            else:
                if direction == "in":
                    counters.bytes_v4_in += normalized_bytes
                    counters.packets_v4_in += normalized_packets
                    counters.flows_v4_in += 1
                else:
                    counters.bytes_v4_out += normalized_bytes
                    counters.packets_v4_out += normalized_packets
                    counters.flows_v4_out += 1

    def aggregate_peer_flow(
        self,
        router_ip: str,
        ifindex: int | None,
        vlan: int | None,
        protocol: str,
        asn: int,
        peer_asn: int,
        direction: str,
        ip_version: int,
        bytes_count: int,
        packets_count: int,
        asn_origin: int | None,
    ) -> None:
        if ifindex is None or asn == 0 or peer_asn == 0:
            return

        link_id = self.link_index.get((router_ip, ifindex, vlan))
        if link_id is None and vlan is not None:
            link_id = self.link_index.get((router_ip, ifindex, None))
        if link_id is None:
            return

        link = self.link_configs_by_id.get(link_id)
        if not link or link.protocol != protocol:
            return

        sampling_rate = link.sampling_rate_in if direction == "in" else link.sampling_rate_out
        normalized_bytes = bytes_count * max(sampling_rate, 1)
        normalized_packets = packets_count * max(sampling_rate, 1)
        bucket_start = align_bucket_start(datetime.now(UTC), self.settings.bucket_interval_minutes)
        peer_key = (bucket_start, link_id, asn, peer_asn)

        with self.bucket_lock:
            counters = self.bucket_peer_traffic.setdefault(peer_key, BucketPeerCounters(asn_origin=asn_origin))
            if counters.asn_origin is None:
                counters.asn_origin = asn_origin
            if ip_version == 6:
                if direction == "in":
                    counters.bytes_v6_in += normalized_bytes
                    counters.packets_v6_in += normalized_packets
                    counters.flows_v6_in += 1
                else:
                    counters.bytes_v6_out += normalized_bytes
                    counters.packets_v6_out += normalized_packets
                    counters.flows_v6_out += 1
            else:
                if direction == "in":
                    counters.bytes_v4_in += normalized_bytes
                    counters.packets_v4_in += normalized_packets
                    counters.flows_v4_in += 1
                else:
                    counters.bytes_v4_out += normalized_bytes
                    counters.packets_v4_out += normalized_packets
                    counters.flows_v4_out += 1

    def flush_loop(self) -> None:
        while not self.shutdown.is_set():
            self.flush_closed_buckets()
            time.sleep(1.0)

    def flush_closed_buckets(self, force: bool = False) -> None:
        current_bucket = align_bucket_start(datetime.now(UTC), self.settings.bucket_interval_minutes)
        with self.bucket_lock:
            flush_keys = [key for key in self.bucket_traffic if force or key[0] < current_bucket]
            rows = [
                PendingFlushBucket(
                    bucket_start=key[0],
                    monitored_link_id=key[1],
                    asn=key[2],
                    counters=self.bucket_traffic.pop(key),
                )
                for key in flush_keys
            ]
            peer_flush_keys = [key for key in self.bucket_peer_traffic if force or key[0] < current_bucket]
            peer_rows = [
                PendingFlushPeerBucket(
                    bucket_start=key[0],
                    monitored_link_id=key[1],
                    asn=key[2],
                    peer_asn=key[3],
                    counters=self.bucket_peer_traffic.pop(key),
                )
                for key in peer_flush_keys
            ]

        if rows:
            try:
                self.persist_closed_buckets(rows)
            except Exception:
                with self.bucket_lock:
                    for row in rows:
                        self.bucket_traffic[(row.bucket_start, row.monitored_link_id, row.asn)] = row.counters
                raise

        if peer_rows:
            try:
                self.persist_closed_peer_buckets(peer_rows)
            except Exception:
                with self.bucket_lock:
                    for row in peer_rows:
                        self.bucket_peer_traffic[(row.bucket_start, row.monitored_link_id, row.asn, row.peer_asn)] = row.counters
                raise

    def persist_closed_buckets(self, rows: list[PendingFlushBucket]) -> None:
        created_at = datetime.now(UTC)
        data = [
            [
                row.bucket_start,
                row.monitored_link_id,
                row.asn,
                row.counters.asn_origin,
                row.counters.bytes_v4_in,
                row.counters.bytes_v4_out,
                row.counters.bytes_v6_in,
                row.counters.bytes_v6_out,
                row.counters.packets_v4_in,
                row.counters.packets_v4_out,
                row.counters.packets_v6_in,
                row.counters.packets_v6_out,
                row.counters.flows_v4_in,
                row.counters.flows_v4_out,
                row.counters.flows_v6_in,
                row.counters.flows_v6_out,
                created_at,
            ]
            for row in rows
        ]

        for offset in range(0, len(data), self.settings.flush_batch_size):
            insert_traffic_5m(data[offset:offset + self.settings.flush_batch_size])

        with self._metrics_lock:
            self._flush_count += 1
            self._last_flush_rows = len(data)
            self._last_flush_at = datetime.now(UTC)
            if rows:
                self._last_bucket_persisted = max(row.bucket_start for row in rows)

        LOGGER.info("flushed %s traffic_5m rows to clickhouse", len(data))

    def persist_closed_peer_buckets(self, rows: list[PendingFlushPeerBucket]) -> None:
        created_at = datetime.now(UTC)
        data = [
            [
                row.bucket_start,
                row.monitored_link_id,
                row.asn,
                row.counters.asn_origin,
                row.peer_asn,
                row.counters.bytes_v4_in,
                row.counters.bytes_v4_out,
                row.counters.bytes_v6_in,
                row.counters.bytes_v6_out,
                row.counters.packets_v4_in,
                row.counters.packets_v4_out,
                row.counters.packets_v6_in,
                row.counters.packets_v6_out,
                row.counters.flows_v4_in,
                row.counters.flows_v4_out,
                row.counters.flows_v6_in,
                row.counters.flows_v6_out,
                created_at,
            ]
            for row in rows
        ]

        for offset in range(0, len(data), self.settings.flush_batch_size):
            insert_traffic_peer_5m(data[offset:offset + self.settings.flush_batch_size])

        LOGGER.info("flushed %s traffic_peer_5m rows to clickhouse", len(data))

    def get_metrics(self) -> dict:
        with self._metrics_lock:
            return {
                "status": "ok",
                "packets_received": self._packets_received,
                "packets_dropped": self._packets_dropped,
                "parse_errors": self._parse_errors,
                "unsupported_version": self._unsupported_version,
                "queue_size": self.packet_queue.qsize(),
                "queue_maxsize": self.settings.queue_maxsize,
                "flush_count": self._flush_count,
                "last_flush_rows": self._last_flush_rows,
                "last_flush_at": self._last_flush_at.isoformat() if self._last_flush_at else None,
                "last_bucket_persisted": self._last_bucket_persisted.isoformat() if self._last_bucket_persisted else None,
                "active_listeners": len(self.listener_workers),
                "active_links": len(self.link_index),
                "config_generation": self.active_snapshot.generation,
                "peer_collection_enabled": self.peer_collection_enabled,
                "last_db_contact_at": self.state.last_db_contact_at,
                "last_reload_completed_at": self.state.last_reload_completed_at,
            }

    def start_health_server(self) -> None:
        runtime = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self) -> None:  # noqa: N802
                if self.path in ("/health", "/metrics"):
                    body = json.dumps(runtime.get_metrics()).encode()
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.end_headers()
                    self.wfile.write(body)
                else:
                    self.send_response(404)
                    self.end_headers()

            def log_message(self, _fmt: str, *_args: object) -> None:  # suppress access log
                return

        server = HTTPServer(("0.0.0.0", self.settings.health_port), Handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        LOGGER.info("collector health server listening on port %s", self.settings.health_port)

    def config_poll_loop(self) -> None:
        force_reload = self.state.last_generation_seen == 0
        while not self.shutdown.is_set():
            try:
                self.load_snapshot(force=force_reload)
                force_reload = False
            except Exception as exc:  # noqa: BLE001
                LOGGER.exception("config reload failed: %s", exc)
                force_reload = True
            time.sleep(self.settings.config_poll_interval_seconds)

    def run(self) -> None:
        logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
        signal.signal(signal.SIGTERM, self.handle_shutdown_signal)
        signal.signal(signal.SIGINT, self.handle_shutdown_signal)
        setup_clickhouse_tables()
        self.start_health_server()
        self.wait_for_initial_snapshot()
        parser_thread = threading.Thread(target=self.parser_loop, daemon=True)
        parser_thread.start()
        poll_thread = threading.Thread(target=self.config_poll_loop, daemon=True)
        poll_thread.start()
        flush_thread = threading.Thread(target=self.flush_loop, daemon=True)
        flush_thread.start()
        try:
            while not self.shutdown.is_set():
                time.sleep(1.0)
        finally:
            self.shutdown.set()
            for listener_id in list(self.listener_workers.keys()):
                self.stop_listener_worker(listener_id)
            self.flush_closed_buckets(force=True)
            parser_thread.join(timeout=self.settings.graceful_shutdown_timeout_seconds)
            poll_thread.join(timeout=self.settings.graceful_shutdown_timeout_seconds)
            flush_thread.join(timeout=self.settings.graceful_shutdown_timeout_seconds)
