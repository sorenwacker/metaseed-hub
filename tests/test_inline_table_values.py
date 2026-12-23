"""What an editable cell holds is what gets saved, so it must be the real value.

The hub's table builder truncated long strings for display — `val[:47] +
"..."` — and the inline-table template rendered that same row value into an
editable `<input hx-trigger="change, blur">`. Focusing a long cell and tabbing
away persisted the truncated `…`-suffixed string over the stored one: reading
a dataset corrupted it.

Truncation is now the template's problem (CSS `text-overflow` on the cell),
never the value's: the row carries the full string. The rows are metaseed's
(``metaseed.web.tables.stored_rows``), which keeps every value whole.
"""

from __future__ import annotations

from typing import Any

import pytest
from jinja2 import Environment, FileSystemLoader
from metaseed import MetaseedClient
from metaseed.session.state import AppState
from starlette.requests import Request

from metaseed_hub.ui.app import TEMPLATES_DIR
from metaseed_hub.ui.helpers.tables import record_tables
from metaseed_hub.ui.helpers.text import humanize_field_name
from metaseed_hub.ui.render import init_templates
from metaseed_hub.ui.routes import table as table_routes
from tests.conftest import app_templates
from tests.stylesheets import hub_css

ROW_TEMPLATE = TEMPLATES_DIR / "partials" / "record_table_row.html"


def _study(**values: Any) -> tuple[AppState, str]:
    """A MIAPPE 1.2 Investigation with one Study, which holds one ObservedVariable."""
    client = MetaseedClient("miappe", "1.2")
    inv = client.create_entity(
        "Investigation",
        {"unique_id": "INV-1", "title": "T", "associated_publications": ["doi:first"]},
    )
    study = client.create_entity(
        "Study",
        {"unique_id": "STU-1", "investigation_id": "INV-1", "title": "S", **values},
        parent_id=inv.id,
        skip_validation=True,
    )
    client.create_entity(
        "ObservedVariable",
        {"unique_id": "VAR-1", "name": "height", "trait_accession_number": "TO:0000207"},
        parent_id=study.id,
        skip_validation=True,
    )
    state = AppState()
    state.profile, state.version, state.facade = "miappe", "1.2", client.facade
    state.invalidate_cache()
    return state, inv.id


def _rendered(state: AppState, node_id: str, field_name: str) -> str:
    env = Environment(loader=FileSystemLoader(str(TEMPLATES_DIR)), autoescape=True)
    env.filters["humanize"] = humanize_field_name
    return env.get_template("partials/record_table.html").render(
        field={"name": field_name},
        inline_tables=record_tables(state, node_id, [field_name]),
        dataset_id="d",
        node_id=node_id,
    )


async def _saves(*args: Any, **kwargs: Any) -> None:
    """Stand-in for the database save; the tests read the in-memory state."""


async def _added_row(
    state: AppState, node_id: str, field_name: str, monkeypatch: pytest.MonkeyPatch
) -> str:
    init_templates(app_templates())
    monkeypatch.setattr(table_routes, "save_dataset_state", _saves)
    response = await table_routes.add_table_row(
        request=Request({"type": "http", "method": "POST", "path": "/", "headers": []}),
        dataset_id="d-1",
        parent_node_id=node_id,
        field_name=field_name,
        dataset_state=(object(), state),
        user=None,
        session=None,
    )
    return response.body.decode()


def test_a_long_value_reaches_the_row_uncut() -> None:
    long_value = "x" * 80
    state, inv_id = _study(title=long_value)

    row = record_tables(state, inv_id, ["studies"])["studies"]["rows"][0]

    assert row["title"] == long_value


def test_the_template_truncates_visually_not_the_value() -> None:
    """The stylesheet owns the ellipsis; the input owns the truth."""
    css = hub_css()

    assert 'class="cell-display cell-clip' in ROW_TEMPLATE.read_text()
    clip = css[css.index(".cell-clip {") :]
    assert "text-overflow: ellipsis" in clip[: clip.index("}")]


class TestPrimitiveDeleteRerenders:
    """Rows are positional: after a delete, every later row's `_idx` pointed at
    the wrong item, so the next edit overwrote a survivor and an edit past the
    new end was silently dropped. The route now returns the whole re-rendered
    table and the button swaps it in."""

    def test_the_route_returns_the_table_not_a_bare_200(self) -> None:
        import inspect

        source = inspect.getsource(table_routes.delete_primitive_list_item)

        assert "_inline_table_fragment(" in source

    def test_the_button_swaps_the_whole_table(self) -> None:
        marker = 'hx-delete="/hub/datasets/{{ dataset_id }}/table/{{ node_id }}/primitive/'
        button = ROW_TEMPLATE.read_text().split(marker)[1].split("</button>")[0]

        assert 'hx-target="#inline-table-' in button
        assert 'hx-swap="outerHTML"' in button
        assert 'hx-swap="delete"' not in button

    @pytest.mark.asyncio
    async def test_a_freshly_added_row_swaps_the_whole_table_too(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """The row ``add_table_row`` returned was written in Python, a second copy
        of the button the template gate could not see. It kept
        ``hx-swap="delete"``, so deleting a row added in the current page
        session removed only that row and left every later row's index stale."""
        state, inv_id = _study()

        html = await _added_row(state, inv_id, "associated_publications", monkeypatch)

        button = html.split("hx-delete=")[1].split("</button>")[0]
        assert 'hx-target="#inline-table-associated_publications"' in button
        assert 'hx-swap="outerHTML"' in button


def test_an_ontology_column_carries_its_lookup_in_the_table() -> None:
    """An ontology field in a table cell gets the form's ontology lookup, not a
    plain text box."""
    state, inv_id = _study()
    study_id = next(n.id for n in state.nodes_by_id.values() if n.entity_type == "Study")

    html = _rendered(state, study_id, "observed_variables")

    cell = html.split('data-col="trait_accession_number">')[1].split("</td>")[0]
    assert 'data-lookup-type="ontology"' in cell
    assert 'data-ontologies="to,co_321"' in cell


@pytest.mark.asyncio
async def test_a_new_row_ontology_cell_is_wired_for_lookup(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The "+ Add Row" builder produced plain inputs; an ontology cell in a new
    row carries the ontology lookup attributes too."""
    state, _ = _study()
    study_id = next(n.id for n in state.nodes_by_id.values() if n.entity_type == "Study")

    html = await _added_row(state, study_id, "observed_variables", monkeypatch)

    cell = html.split('data-col="trait_accession_number">')[1].split("</td>")[0]
    assert 'data-lookup-type="ontology"' in cell
    assert "lookup-input" in cell
    assert 'data-ontologies="to,co_321"' in cell
