"""The entity form's Save, Validate and Cancel sit beside "Overview", in view.

Reported on 261201: "there is no save button". The buttons stood at the end of
the form, below every field, so on a long entity they were off screen while
the fields were edited. They now sit at the right of the navigation row, which
stays at the top of the editor as it scrolls, and the Validate answer appears
under that row rather than at the foot of the form.
"""

from __future__ import annotations

import re
from pathlib import Path

FORM = Path("src/metaseed_hub/ui/templates/partials/entity_form.html")
CSS = Path("src/metaseed_hub/ui/static/css/hub.css")


def _nav_row(markup: str) -> str:
    start = markup.index('<div class="entity-form-nav">')
    return markup[start : markup.index("<form", start)]


def test_the_actions_share_the_row_with_overview() -> None:
    nav = _nav_row(FORM.read_text(encoding="utf-8"))

    assert "&larr; Overview" in nav
    assert 'class="entity-form-actions"' in nav
    for label in ("Cancel", "Validate", "Save Changes"):
        assert label in nav, label


def test_the_buttons_outside_the_form_still_reach_it() -> None:
    markup = FORM.read_text(encoding="utf-8")
    nav = _nav_row(markup)
    form_id = re.search(r'<form id="([^"]+)"', markup)
    assert form_id, "the form needs an id the buttons can name"

    assert f'form="{form_id.group(1)}"' in nav
    assert f'hx-include="#{form_id.group(1)}"' in nav
    assert '<div id="validation-result"' in markup.split("<form", 1)[0]


def test_the_row_stays_at_the_top_of_the_editor() -> None:
    css = CSS.read_text(encoding="utf-8")
    rule = re.search(r"\n\.entity-form-nav \{(.*?)\}", css, re.DOTALL)
    assert rule

    assert "position: sticky" in rule.group(1)
    assert "top: 0" in rule.group(1)
