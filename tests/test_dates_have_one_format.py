"""Every date a page shows is ISO 8601, written by the ``day`` and ``moment`` filters.

The pages wrote dates three ways: ``2027-01-02``, ``270102 13:48 UTC`` and
``Jan 02, 13:48`` without a year. See docs/developer/architecture.md.
"""

from __future__ import annotations

import datetime as dt

from metaseed_hub.ui.app import TEMPLATES_DIR
from tests.conftest import app_templates

TEMPLATES = TEMPLATES_DIR


def test_no_template_formats_a_date_itself() -> None:
    found = [
        f"{path.relative_to(TEMPLATES)}:{number}"
        for path in sorted(TEMPLATES.rglob("*.html"))
        for number, line in enumerate(path.read_text().splitlines(), 1)
        if "strftime(" in line
    ]

    assert found == []


def test_a_day_and_a_moment_are_iso_8601_in_utc() -> None:
    templates = app_templates()
    when = dt.datetime(2027, 1, 2, 0, 48, tzinfo=dt.timezone(dt.timedelta(hours=1)))

    # A day is the UTC day: 00:48 at UTC+1 is still 1 January in UTC.
    assert templates.env.filters["day"](when) == "2027-01-01"
    assert templates.env.filters["moment"](when) == "2027-01-01 23:48 UTC"
    later = dt.datetime(2027, 1, 1, 23, 59, tzinfo=dt.UTC)
    assert templates.env.filters["moment"](when, until=later) == "2027-01-01 23:48–23:59 UTC"
