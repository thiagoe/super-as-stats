from datetime import UTC, datetime

from sqlalchemy import BigInteger, Boolean, DateTime, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class MonitoredLink(Base):
    __tablename__ = "monitored_link"

    id: Mapped[int] = mapped_column(primary_key=True)
    router_id: Mapped[int] = mapped_column(ForeignKey("router.id", ondelete="RESTRICT"), index=True)
    router_ip_snapshot: Mapped[str] = mapped_column(String(64))
    router_name_snapshot: Mapped[str] = mapped_column(String(255))
    protocol: Mapped[str] = mapped_column(String(32), default="netflow_v9")
    ifindex: Mapped[int] = mapped_column(Integer)
    vlan: Mapped[int | None] = mapped_column(Integer, nullable=True)
    tag: Mapped[str] = mapped_column(String(64), index=True)
    description: Mapped[str] = mapped_column(String(255))
    color_hex: Mapped[str] = mapped_column(String(16))
    sampling_rate_in: Mapped[int] = mapped_column(Integer, default=1)
    sampling_rate_out: Mapped[int] = mapped_column(Integer, default=1)
    # fixed adjacent AS for single-neighbour (transit) links; used when the flow carries no peer info
    peer_asn: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    valid_from: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(UTC))
    valid_to: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    replaced_by_id: Mapped[int | None] = mapped_column(ForeignKey("monitored_link.id"), nullable=True)
    changed_by_user_id: Mapped[int | None] = mapped_column(ForeignKey("user_account.id"), nullable=True)
    change_reason: Mapped[str | None] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(UTC))
