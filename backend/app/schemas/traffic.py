from datetime import datetime

from pydantic import BaseModel, ConfigDict


class TrafficLinkOption(BaseModel):
    id: int
    tag: str
    description: str
    color_hex: str
    router_name: str
    router_ip: str
    protocol: str
    ifindex: int
    vlan: int | None


class TopASLinkBucket(BaseModel):
    bucket_start: datetime
    bytes_v4_in: int
    bytes_v4_out: int
    bytes_v6_in: int
    bytes_v6_out: int


class TopASLinkSeries(BaseModel):
    monitored_link_id: int
    tag: str
    color_hex: str
    buckets: list[TopASLinkBucket]


class TopASItem(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    asn: int
    as_name: str | None = None
    country_code: str | None = None
    total_bytes: int
    bytes_v4_in: int
    bytes_v4_out: int
    bytes_v6_in: int
    bytes_v6_out: int
    packets_v4_in: int
    packets_v4_out: int
    packets_v6_in: int
    packets_v6_out: int
    flows_v4_in: int
    flows_v4_out: int
    flows_v6_in: int
    flows_v6_out: int
    link_series: list[TopASLinkSeries] = []


class TopASResponse(BaseModel):
    from_ts: datetime
    to_ts: datetime
    limit: int
    link_ids: list[int]
    items: list[TopASItem]
    bucket_seconds: int = 300


class ASHistoryPoint(BaseModel):
    bucket_start: datetime
    bytes_v4_in: int
    bytes_v4_out: int
    bytes_v6_in: int
    bytes_v6_out: int
    packets_v4_in: int
    packets_v4_out: int
    packets_v6_in: int
    packets_v6_out: int
    flows_v4_in: int
    flows_v4_out: int
    flows_v6_in: int
    flows_v6_out: int


class ASHistoryLinkSeries(BaseModel):
    monitored_link_id: int
    tag: str
    color_hex: str
    buckets: list[TopASLinkBucket]


class ASHistoryResponse(BaseModel):
    asn: int
    as_name: str | None = None
    country_code: str | None = None
    from_ts: datetime
    to_ts: datetime
    link_ids: list[int]
    points: list[ASHistoryPoint]
    link_series: list[ASHistoryLinkSeries] = []
    bucket_seconds: int = 300


class LinkUsageSeriesPoint(BaseModel):
    bucket_start: datetime
    total_bytes: int
    bytes_v4_in: int
    bytes_v4_out: int
    bytes_v6_in: int
    bytes_v6_out: int


class LinkUsageASItem(BaseModel):
    asn: int
    as_name: str | None = None
    total_bytes: int
    series: list[LinkUsageSeriesPoint]


class LinkUsageLinkItem(BaseModel):
    monitored_link_id: int
    tag: str
    description: str
    color_hex: str
    items: list[LinkUsageASItem]


class LinkUsageResponse(BaseModel):
    from_ts: datetime
    to_ts: datetime
    limit: int
    link_ids: list[int]
    links: list[LinkUsageLinkItem]
    bucket_seconds: int = 300


