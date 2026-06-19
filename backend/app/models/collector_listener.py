from datetime import UTC, datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.mixins import TimestampMixin


class CollectorListener(TimestampMixin, Base):
    __tablename__ = "collector_listener"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(255), unique=True)


class CollectorListenerVersion(Base):
    __tablename__ = "collector_listener_version"

    id: Mapped[int] = mapped_column(primary_key=True)
    collector_listener_id: Mapped[int] = mapped_column(ForeignKey("collector_listener.id", ondelete="RESTRICT"), index=True)
    listener: Mapped["CollectorListener"] = relationship("CollectorListener", foreign_keys=[collector_listener_id])
    protocol: Mapped[str] = mapped_column(String(32))
    bind_host: Mapped[str] = mapped_column(String(64), default="0.0.0.0")
    port: Mapped[int] = mapped_column(Integer)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    valid_from: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(UTC))
    valid_to: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    changed_by_user_id: Mapped[int | None] = mapped_column(ForeignKey("user_account.id"), nullable=True)
    change_reason: Mapped[str | None] = mapped_column(String(255), nullable=True)
