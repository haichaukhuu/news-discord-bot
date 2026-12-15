"""Pure scheduling logic: is a user's digest due right now?"""

from __future__ import annotations

import re
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

# A digest still goes out if the bot was down at the set time, as long as it
# comes back within this window. After that, the day is skipped.
CATCH_UP_WINDOW = timedelta(hours=2)

_TIME_RE = re.compile(r"^([01]?\d|2[0-3])[:h.]([0-5]\d)$")


def parse_time(value: str) -> str:
    """Normalise '7:30', '07h30' or '7.30' to 'HH:MM'. Raises ValueError."""
    m = _TIME_RE.match(value.strip().lower())
    if not m:
        raise ValueError("Use 24-hour time like 07:30")
    return f"{int(m.group(1)):02d}:{m.group(2)}"


def validate_timezone(name: str) -> str:
    try:
        ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError):
        raise ValueError(f"Unknown timezone {name!r}; use an IANA name like Asia/Ho_Chi_Minh") from None
    return name


def local_date(now_utc: datetime, tz: str) -> str:
    return now_utc.astimezone(ZoneInfo(tz)).date().isoformat()


def is_due(now_utc: datetime, digest_time: str, tz: str, last_sent_date: str | None) -> bool:
    local = now_utc.astimezone(ZoneInfo(tz))
    hh, mm = map(int, digest_time.split(":"))
    target = datetime.combine(local.date(), time(hh, mm), tzinfo=local.tzinfo)
    if last_sent_date == local.date().isoformat():
        return False
    return target <= local < target + CATCH_UP_WINDOW
