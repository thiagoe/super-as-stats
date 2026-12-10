from dataclasses import dataclass
from datetime import datetime
from threading import Event, Thread


@dataclass(slots=True)
class ListenerConfig:
    listener_id: int
    protocol: str
    bind_host: str
    port: int


@dataclass(slots=True)
class LinkConfig:
    link_id: int
    router_ip: str
    ifindex: int
    vlan: int | None
    protocol: str
    sampling_rate_in: int
    sampling_rate_out: int
    peer_asn: int | None = None


@dataclass(slots=True)
class ConfigSnapshot:
    generation: int
    listeners: list[ListenerConfig]
    links: list[LinkConfig]


@dataclass(slots=True)
class PacketEnvelope:
    payload: bytes
    source_ip: str
    listener_id: int
    listener_protocol: str


@dataclass(slots=True)
class ListenerWorker:
    config: ListenerConfig
    stop_event: Event
    thread: Thread


@dataclass(slots=True)
class BucketCounters:
    bytes_v4_in: int = 0
    bytes_v4_out: int = 0
    bytes_v6_in: int = 0
    bytes_v6_out: int = 0
    packets_v4_in: int = 0
    packets_v4_out: int = 0
    packets_v6_in: int = 0
    packets_v6_out: int = 0
    flows_v4_in: int = 0
    flows_v4_out: int = 0
    flows_v6_in: int = 0
    flows_v6_out: int = 0
    asn_origin: int | None = None


@dataclass(slots=True)
class BucketPeerCounters:
    bytes_v4_in: int = 0
    bytes_v4_out: int = 0
    bytes_v6_in: int = 0
    bytes_v6_out: int = 0
    packets_v4_in: int = 0
    packets_v4_out: int = 0
    packets_v6_in: int = 0
    packets_v6_out: int = 0
    flows_v4_in: int = 0
    flows_v4_out: int = 0
    flows_v6_in: int = 0
    flows_v6_out: int = 0
    asn_origin: int | None = None


@dataclass(slots=True)
class PendingFlushBucket:
    bucket_start: datetime
    monitored_link_id: int
    asn: int
    counters: BucketCounters


@dataclass(slots=True)
class PendingFlushPeerBucket:
    bucket_start: datetime
    monitored_link_id: int
    asn: int
    peer_asn: int
    counters: BucketPeerCounters
