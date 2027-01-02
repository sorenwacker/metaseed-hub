"""Dates as every page shows them: ISO 8601, in UTC.

The pages formatted dates themselves and wrote them three ways
(``2027-01-02``, ``270102 13:48 UTC``, ``Jan 02, 13:48`` without a year).
The templates use the two filters registered from here; see
docs/developer/architecture.md.
"""

from __future__ import annotations

import datetime as dt


def _utc(when: dt.datetime) -> dt.datetime:
    """``when`` in UTC; a value without a time zone is taken to be UTC already."""
    if when.tzinfo is None:
        return when.replace(tzinfo=dt.UTC)
    return when.astimezone(dt.UTC)


def day(when: dt.datetime | dt.date) -> str:
    """The UTC day of ``when``, e.g. ``2027-01-02``.

    Args:
        when: A timestamp, or a date.

    Returns:
        The day in ISO 8601.
    """
    if isinstance(when, dt.datetime):
        when = _utc(when).date()
    return when.isoformat()


def moment(when: dt.datetime, until: dt.datetime | None = None) -> str:
    """``when`` to the minute in UTC, e.g. ``2027-01-02 13:48 UTC``.

    Args:
        when: A timestamp.
        until: The end of a span that starts at ``when``. On the same UTC day
            only its time is added (``2027-01-02 13:48–14:10 UTC``).

    Returns:
        The moment, or the span, in ISO 8601 with its time zone named.
    """
    start = _utc(when)
    text = f"{start:%Y-%m-%d %H:%M}"
    if until is None:
        return f"{text} UTC"
    end = _utc(until)
    if end.date() == start.date():
        return f"{text}–{end:%H:%M} UTC"
    return f"{text} UTC – {end:%Y-%m-%d %H:%M} UTC"
