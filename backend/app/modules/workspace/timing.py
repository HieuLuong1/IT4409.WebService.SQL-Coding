"""Giữ TIMESTAMP hiện có theo timezone DB, trao đổi API bằng thời gian có offset."""

from datetime import datetime, timedelta

from sqlalchemy import text


def now(db):
    return db.execute(
        text("SELECT clock_timestamp() AT TIME ZONE current_setting('TimeZone')")
    ).scalar_one()


def room_status(room, current):
    end = room["end_time"]
    return "closed" if end is not None and current >= end else room["status"]


def deadline(room, attempt):
    end = room["end_time"]
    if room["duration"]:
        personal = attempt["start_at"] + timedelta(minutes=room["duration"])
        end = min(end, personal) if end else personal
    return end


def state(room, attempt, current):
    end = deadline(room, attempt)
    status = attempt["status"] or "in_progress"
    return "expired" if status == "in_progress" and end and current >= end else status


def serialize_dates(db, value):
    timezone = db.execute(text("SELECT clock_timestamp()")).scalar_one().tzinfo

    def convert(item):
        if isinstance(item, datetime) and item.tzinfo is None:
            return item.replace(tzinfo=timezone)
        if isinstance(item, dict):
            return {key: convert(child) for key, child in item.items()}
        if isinstance(item, list):
            return [convert(child) for child in item]
        return item

    return convert(value)
