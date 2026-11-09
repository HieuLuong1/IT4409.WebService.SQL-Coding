"""Read legacy room text only. New writes use ordinary description/note, never SQL envelopes."""

import json


def unpack(value, kind):
    value = value or ""
    try:
        payload = json.loads(value)
    except (ValueError, TypeError):
        return value, {}
    if (
        isinstance(payload, dict)
        and payload.get("_queryx") == kind
        and isinstance(payload.get("text"), str)
        and isinstance(payload.get("data"), dict)
    ):
        return payload["text"], payload["data"]
    return value, {}
