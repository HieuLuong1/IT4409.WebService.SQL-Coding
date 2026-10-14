from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class RoomCreate(BaseModel):
    title: str = Field(min_length=3, max_length=255)
    room_type: Literal["practice", "exam"] = "practice"


class RoomRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    code: str
    title: str
    room_type: str
    created_at: datetime
