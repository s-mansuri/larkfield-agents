"""One place for time (reference AFTER for lesson 5.8, task 2).

The plan the migration should arrive at: every 'now' is timezone-aware UTC, inbound timestamps are
parsed to aware datetimes, and the one outbound format other systems depend on (Z suffix) is
produced here rather than by isoformat(), which would emit '+00:00'.
"""

from datetime import datetime, timezone


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def parse_iso_utc(value: str) -> datetime:
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise ValueError(f"timestamp without an offset: {value!r}")
    return parsed.astimezone(timezone.utc)


def to_iso_z(value: datetime) -> str:
    return value.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
