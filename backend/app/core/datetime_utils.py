from datetime import datetime, timezone
from zoneinfo import ZoneInfo

JST = ZoneInfo("Asia/Tokyo")


def utc_now_naive() -> datetime:
    """Return current UTC time as a naive datetime for NaiveDatetime DB columns."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


def to_aware_utc(dt: datetime) -> datetime:
    """Normalize naive (assumed UTC) or aware datetime into Aware UTC."""
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def to_utc_naive(dt: datetime) -> datetime:
    """Normalize aware or naive datetime into UTC naive datetime."""
    if dt.tzinfo is None:
        return dt
    return dt.astimezone(timezone.utc).replace(tzinfo=None)


def to_jst_datetime(dt: datetime) -> datetime:
    """Convert naive (assumed UTC) or aware datetime into Asia/Tokyo (+09:00)."""
    return to_aware_utc(dt).astimezone(JST)
