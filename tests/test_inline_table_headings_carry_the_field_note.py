"""A column heading in an inline table says what a valid value is, on hover.

The exported Excel heading carries a note built from the field's specification
(metaseed #305); the editor's inline tables showed the bare name, so a person
typing into ``SUBJECT ID*`` had no description and no format. The note comes
from the one builder metaseed has, so the two cannot drift.
"""

from __future__ import annotations

from pathlib import Path

from metaseed import MetaseedClient
from metaseed.session.state import AppState
from metaseed.specs.heading_note import heading_note
from metaseed.specs.loader import SpecLoader
from metaseed.specs.schema import applies_to_entity

from metaseed_hub.ui.helpers.tables import build_inline_tables

TEMPLATE = (
    Path(__file__).resolve().parents[1] / "src/metaseed_hub/ui/templates/partials/inline_table.html"
)


def _state() -> tuple[AppState, str]:
    client = MetaseedClient("miappe", "1.2")
    inv = client.create_entity("Investigation", {"unique_id": "INV-1", "title": "T"})
    client.create_entity(
        "Study",
        {"unique_id": "STU-1", "investigation_id": "INV-1", "title": "S"},
        parent_id=inv.id,
        skip_validation=True,
    )
    state = AppState()
    state.profile, state.version, state.facade = "miappe", "1.2", client.facade
    state.invalidate_cache()
    return state, inv.id


def test_each_column_carries_the_note_the_exported_heading_carries() -> None:
    state, inv_id = _state()

    notes = build_inline_tables(state, inv_id, [{"name": "studies", "item_type": "Study"}])[
        "studies"
    ]["column_notes"]

    spec = SpecLoader().load_profile("1.2", "miappe")
    field = next(f for f in spec.entities["Study"].fields if f.name == "unique_id")
    rules = [r for r in spec.validation_rules if applies_to_entity(r.applies_to, "Study")]
    assert notes["unique_id"] == heading_note("unique_id", field, rules)
    assert "required" in notes["unique_id"].lower()


def test_the_rendered_heading_shows_the_note_on_hover() -> None:
    """Rendered, not grepped: the template once named ``column_notes`` in its
    ``title`` but never read it from the table data, so no heading had one.

    The note is ``data-note``, drawn by hub.js on hover: a native ``title``
    tooltip is delayed, and not shown at all in an unfocused window."""
    from html import unescape

    from jinja2 import Environment, FileSystemLoader

    from metaseed_hub.ui.app import TEMPLATES_DIR
    from metaseed_hub.ui.helpers.text import humanize_field_name

    state, inv_id = _state()
    tables = build_inline_tables(state, inv_id, [{"name": "studies", "item_type": "Study"}])
    env = Environment(loader=FileSystemLoader(str(TEMPLATES_DIR)), autoescape=True)
    env.filters["humanize"] = humanize_field_name
    html = env.get_template("partials/inline_table.html").render(
        field={"name": "studies", "item_type": "Study"},
        inline_tables=tables,
        dataset_id="d",
        node_id=inv_id,
    )

    note = tables["studies"]["column_notes"]["unique_id"]
    assert f'data-note="{note}"' in unescape(html)


def test_the_page_draws_the_note_with_metaseeds_script() -> None:
    """One hover box for both applications, not a copy in hub.js.

    The copy read a note by position and lost the field's type once metaseed
    listed the type before the description.
    """
    base = (TEMPLATE.parents[1] / "base.html").read_text(encoding="utf-8")
    script = (TEMPLATE.parents[2] / "static" / "js" / "hub.js").read_text(encoding="utf-8")
    assert "/static/js/field-notes.js" in base
    assert "note-tooltip" not in script
