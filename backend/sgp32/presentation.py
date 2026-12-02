"""Secret-safe serialization helpers for management API responses."""

from datetime import UTC, datetime
from typing import Any

from sgp32_common.security import scrub


def timestamp(value: float | None) -> str | None:
    return datetime.fromtimestamp(value, UTC).isoformat().replace("+00:00", "Z") if value else None


def row_dict(row: Any) -> dict[str, Any]:
    value = {column.key: getattr(row, column.key) for column in row.__table__.columns}
    for key in list(value):
        if key.endswith("_at") or key in {"last_seen", "next_poll", "deadline"}:
            value[key] = timestamp(value[key])
    for key in ("active_eid", "lease_token", "lease_until", "attempts"):
        value.pop(key, None)
    return dict(scrub(value, identifiers=False))
