"""Business clock. Rules use this instead of the wall clock."""

from datetime import UTC, datetime

from resolvedesk.config import get_settings


def now() -> datetime:
    value = get_settings().sim_now
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value


def wall_now() -> datetime:
    """Audit timestamps. Policy decisions keep using now()."""

    return datetime.now(UTC)
