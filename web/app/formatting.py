"""Dates, durations and time zones shown on the pages (in the visitor's language and time zone)."""

from datetime import datetime
from zoneinfo import ZoneInfo, available_timezones

from flask import has_request_context, request

from app.i18n import format_date, format_datetime, format_number, month_abbr


def get_month_abbr(month: int, lang: str | None = None) -> str:
    """Return the short localized month name ('Oct', 'Okt', '10月')."""
    return month_abbr(month, lang) if 1 <= month <= 12 else ""


def ConvertSecondsToTime(seconds: int) -> str:
    """Format an integer number of seconds into hours, minutes and seconds, hours grouped like the visitor's language."""
    seconds = int(seconds or 0)
    hours = seconds // 3600
    minutes = (seconds % 3600) // 60
    secs = seconds % 60
    formatted_hours = format_number(hours)
    return f"{formatted_hours} h {minutes} min {secs} s"


# IANA zone names accepted in SQL "AT TIME ZONE '...'" clauses: a strict whitelist, so a crafted
# user_tz cookie can never reach a query (the value is interpolated in several GROUP BY expressions).
_SQL_TIMEZONES = frozenset(available_timezones())


def sql_timezone(tz_name: str | None) -> str:
    """Return tz_name if it is a known IANA time zone, otherwise the default "Europe/Paris"."""
    return tz_name if tz_name in _SQL_TIMEZONES else "Europe/Paris"


def get_user_timezone() -> str:
    """Return the user's timezone from cookie 'user_tz' or fallback to 'Europe/Paris'."""
    if has_request_context():
        tz = request.cookies.get("user_tz")
        if tz:
            try:
                ZoneInfo(tz)
                return tz
            except Exception:
                pass
    return "Europe/Paris"


def to_user_timezone(dt: datetime | None, tz_name: str | None = None) -> datetime | None:
    """Convert a UTC or naive datetime to the user's local timezone with automatic DST (summer/winter) handling."""
    if dt is None:
        return None
    if tz_name is None:
        tz_name = get_user_timezone()
    try:
        target_tz = ZoneInfo(tz_name)
    except Exception:
        target_tz = ZoneInfo("Europe/Paris")

    # If datetime is naive (typical for PostgreSQL TIMESTAMP WITHOUT TIME ZONE), treat as UTC
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=ZoneInfo("UTC"))

    return dt.astimezone(target_tz)


def ConvertSecondsToHours(seconds: int) -> str:
    """Convert an integer number of seconds into decimal hours with one decimal place."""
    seconds = int(seconds or 0)
    hours = round(seconds / 3600, 1)
    return f"{hours} h"


def format_date_heure_localized(dt: datetime | None, lang: str | None = None, tz_name: str | None = None) -> str:
    """Format a datetime object into a localized French or English date and time string in the user's timezone."""
    if dt is None:
        return " "
    return format_datetime(to_user_timezone(dt, tz_name), lang)


def format_date_localized(dt: datetime | None, lang: str | None = None, tz_name: str | None = None) -> str:
    """Format a datetime object into a localized French or English date string in the user's timezone."""
    if dt is None:
        return " "
    return format_date(to_user_timezone(dt, tz_name), lang)


def format_date_heure_fr(dt: datetime | None) -> str:
    """Format a datetime object into a French date and time string in the user's timezone."""
    return format_date_heure_localized(dt, lang="fr")


def format_date_fr(dt: datetime | None) -> str:
    """Format a datetime object into a French date string in the user's timezone."""
    return format_date_localized(dt, lang="fr")
