from datetime import datetime

from sqlalchemy import DateTime, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class Room(Base):
    __tablename__ = "rooms"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(16), unique=True, index=True)
    title: Mapped[str] = mapped_column(String(255))
    room_type: Mapped[str] = mapped_column(String(16))  # practice | exam
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
