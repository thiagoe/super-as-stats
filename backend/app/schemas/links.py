import re

from pydantic import BaseModel, field_validator


class LinkCreate(BaseModel):
    router_ip: str
    router_name: str
    protocol: str = "netflow_v9"
    ifindex: int
    vlan: int | None = None
    tag: str
    description: str
    color_hex: str
    sampling_rate_in: int = 1
    sampling_rate_out: int = 1
    enabled: bool = True
    change_reason: str | None = None

    @field_validator("color_hex")
    @classmethod
    def strip_hash(cls, v: str) -> str:
        v = v.lstrip("#")
        if not re.fullmatch(r"[0-9a-fA-F]{6}", v):
            raise ValueError("color_hex must be a 6-digit hex value")
        return v.upper()

    @field_validator("tag")
    @classmethod
    def validate_tag(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("tag is required")
        if len(v) > 12:
            raise ValueError("tag max length is 12")
        if not re.fullmatch(r"[A-Za-z0-9_\-]+", v):
            raise ValueError("tag must match [A-Za-z0-9_-]+")
        return v


class LinkImportRequest(BaseModel):
    text: str
    router_names: dict[str, str] | None = None


class LinkImportResult(BaseModel):
    lines_read: int
    links_imported: int
    routers_created: int
    routers_reused: int


class LinkResponse(BaseModel):
    id: int
    router_id: int
    router_ip_snapshot: str
    router_name_snapshot: str
    protocol: str
    ifindex: int
    vlan: int | None
    tag: str
    description: str
    color_hex: str
    sampling_rate_in: int
    sampling_rate_out: int
    enabled: bool
    valid_to: str | None = None

    @classmethod
    def from_model(cls, model):
        return cls(
            id=model.id,
            router_id=model.router_id,
            router_ip_snapshot=model.router_ip_snapshot,
            router_name_snapshot=model.router_name_snapshot,
            protocol=model.protocol,
            ifindex=model.ifindex,
            vlan=model.vlan,
            tag=model.tag,
            description=model.description,
            color_hex=model.color_hex,
            sampling_rate_in=model.sampling_rate_in,
            sampling_rate_out=model.sampling_rate_out,
            enabled=model.enabled,
            valid_to=model.valid_to.isoformat() if model.valid_to else None,
        )
