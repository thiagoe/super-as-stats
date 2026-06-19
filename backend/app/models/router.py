from sqlalchemy import Boolean, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.models.mixins import TimestampMixin


class Router(TimestampMixin, Base):
    __tablename__ = "router"

    id: Mapped[int] = mapped_column(primary_key=True)
    router_ip: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    router_name: Mapped[str] = mapped_column(String(255))
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
