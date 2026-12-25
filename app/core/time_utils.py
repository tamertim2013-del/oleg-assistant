from __future__ import annotations

from datetime import datetime, timezone, tzinfo


def parse_stored_datetime(value: str) -> datetime:
    """Parse a stored ISO timestamp. Naive legacy values are treated as UTC.

    Oleg stores timestamps in UTC. Treating legacy naive values as UTC keeps
    older database entries consistent with the current storage contract.
    """
    normalized = value.strip().replace("Z", "+00:00")
    parsed = datetime.fromisoformat(normalized)
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed


def format_local_datetime(value: str, target_tz: tzinfo | None = None) -> str:
    """Format an ISO timestamp in the computer's local timezone.

    target_tz is injectable for deterministic tests; UI callers should omit it
    so Windows' configured timezone is used automatically.
    """
    try:
        parsed = parse_stored_datetime(value)
    except (TypeError, ValueError, AttributeError):
        return value or "—"
    local = parsed.astimezone(target_tz) if target_tz is not None else parsed.astimezone()
    return local.strftime("%d.%m.%Y %H:%M")
