"""A refusal of an htmx request is a notification, not a bare error element.

metaseed's notifications.js swaps a 4xx HTML answer where the request would
have put its answer unless it is a notification, which goes to the container.
The comment and version routes answered with ``<div class='error'>``, so a
refused reply replaced the whole comment list with one line. A refusal goes
through ``metaseed_hub.ui.render.refusal``; see docs/developer/architecture.md.
"""

from __future__ import annotations

import re
from pathlib import Path

UI = Path(__file__).resolve().parents[1] / "src" / "metaseed_hub" / "ui"

#: An HTMLResponse whose body is a bare error element and whose status is 4xx.
_BARE_REFUSAL = re.compile(
    r"HTMLResponse\(\s*f?[\"']<div class=[\"']error[\"']>[^)]*?status_code=4\d\d",
    re.DOTALL,
)


def test_no_route_refuses_with_a_bare_error_element() -> None:
    found = [
        f"{path.relative_to(UI)}:{source[: match.start()].count(chr(10)) + 1}"
        for path in sorted(UI.rglob("*.py"))
        for source in [path.read_text()]
        for match in _BARE_REFUSAL.finditer(source)
    ]

    assert found == []
