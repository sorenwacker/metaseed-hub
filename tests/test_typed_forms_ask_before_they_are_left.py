"""A dataset form with typed values asks before it is left (#410).

The warning is metaseed's ``static/js/unsaved-form.js`` (metaseed #845), not a
copy: base.html loads it on every page, and the entity form carries the
``data-unsaved-warning`` marker the script watches. The browser behaviour is
``tests/test_selenium_dataset_editing.py::test_leaving_a_typed_form_asks_first``.
"""

from __future__ import annotations

import re

from metaseed.ui_assets import STATIC_DIR as METASEED_STATIC_DIR

from metaseed_hub.ui.app import TEMPLATES_DIR

SCRIPT = "unsaved-form.js"


def test_metaseed_ships_the_script() -> None:
    assert (METASEED_STATIC_DIR / "js" / SCRIPT).is_file()


def test_base_loads_metaseeds_script() -> None:
    text = (TEMPLATES_DIR / "base.html").read_text(encoding="utf-8")

    assert re.search(rf'<script src="(?:/hub)?/static/js/{re.escape(SCRIPT)}', text)


def test_the_entity_form_is_watched() -> None:
    text = (TEMPLATES_DIR / "partials" / "entity_form.html").read_text(encoding="utf-8")
    form = text[text.index('<form id="entity-edit-form"') :]
    form = form[: form.index(">")]

    assert "data-unsaved-warning" in form


def test_the_hub_has_no_copy_of_the_script() -> None:
    hub_static = TEMPLATES_DIR.parent / "static"

    assert not list(hub_static.rglob(SCRIPT))
