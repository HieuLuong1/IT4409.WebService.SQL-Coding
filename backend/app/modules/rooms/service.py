import secrets

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.rooms.models import Room
from app.modules.rooms.schemas import RoomCreate

_CODE_ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"  # bỏ ký tự dễ nhầm 0/O, 1/I


def list_rooms(db: Session) -> list[Room]:
    return list(db.scalars(select(Room).order_by(Room.created_at.desc())))


def create_room(db: Session, data: RoomCreate) -> Room:
    room = Room(**data.model_dump(), code="".join(secrets.choice(_CODE_ALPHABET) for _ in range(8)))
    db.add(room)
    db.commit()
    db.refresh(room)
    return room
