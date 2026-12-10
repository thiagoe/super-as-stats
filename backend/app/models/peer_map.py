from datetime import UTC, datetime

from sqlalchemy import BigInteger, DateTime, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class BgpNextHopPeer(Base):
    """Maps a BGP next-hop IP (e.g. an IX participant address) to the adjacent peer ASN.

    source = 'peeringdb' rows are refreshed by the peeringdb_sync job; 'manual' rows are never overwritten.
    """

    __tablename__ = "bgp_next_hop_peer"

    next_hop: Mapped[str] = mapped_column(String(64), primary_key=True)
    peer_asn: Mapped[int] = mapped_column(BigInteger)
    source: Mapped[str] = mapped_column(String(16), default="peeringdb")
    ix_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(UTC))
