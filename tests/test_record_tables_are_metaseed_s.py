"""A record's tables under Related Entities are metaseed's; the hub passes the rows (#397).

The hub built those tables with builders of its own, which had drifted from
metaseed's (metaseed ADR 013): the column naming the parent was taken by the
name ``<parent type>_id`` instead of by what it references, a new row's
reference to its parent was guessed from the parent's ``unique_id``, ``id``,
``identifier`` or ``name``, and a new row's HTML was written in Python,
without the dropdown of allowed values every other row's cell had.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import pytest
from jinja2 import Environment, FileSystemLoader
from metaseed import MetaseedClient
from metaseed.session.state import AppState
from metaseed.web.tables import inline_table, stored_rows
from starlette.requests import Request

from metaseed_hub.ui.app import TEMPLATES_DIR
from metaseed_hub.ui.helpers.tables import record_tables
from metaseed_hub.ui.helpers.text import humanize_field_name
from metaseed_hub.ui.render import init_templates
from metaseed_hub.ui.routes import table as table_routes
from tests.conftest import app_templates

SRC = Path(__file__).resolve().parents[1] / "src" / "metaseed_hub"


def _state(client: MetaseedClient, profile: str, version: str) -> AppState:
    state = AppState()
    state.profile, state.version, state.facade = profile, version, client.facade
    state.invalidate_cache()
    return state


def _projects() -> tuple[AppState, str]:
    """A Project whose Samples name it in ``project_ref``, and whose kind has allowed values."""
    client = MetaseedClient.from_spec(
        {
            "version": "1.0",
            "name": "test-projects",
            "root_entity": "Project",
            "entities": {
                "Project": {
                    "fields": [
                        {"name": "code", "type": "string", "required": True, "example": "P1"},
                        {"name": "samples", "type": "list", "items": "Sample"},
                    ]
                },
                "Sample": {
                    "fields": [
                        {"name": "name", "type": "string", "example": "S1"},
                        {
                            "name": "project_ref",
                            "type": "string",
                            "example": "P1",
                            "reference": "Project.code",
                        },
                        {
                            "name": "kind",
                            "type": "string",
                            "example": "leaf",
                            "constraints": {"enum": ["leaf", "root"]},
                        },
                    ]
                },
            },
        }
    )
    project = client.create_entity("Project", {"code": "P1"})
    client.create_entity(
        "Sample", {"name": "S1", "project_ref": "P1"}, parent_id=project.id, skip_validation=True
    )
    return _state(client, "test-projects", "1.0"), project.id


def _table_html(state: AppState, node_id: str, field_name: str) -> str:
    env = Environment(loader=FileSystemLoader(str(TEMPLATES_DIR)), autoescape=True)
    env.filters["humanize"] = humanize_field_name
    return env.get_template("partials/record_table.html").render(
        field={"name": field_name},
        inline_tables=record_tables(state, node_id, [field_name]),
        dataset_id="d",
        node_id=node_id,
    )


def test_the_tables_are_metaseed_s_with_the_stored_rows() -> None:
    state, project_id = _projects()
    node = state.nodes_by_id[project_id]
    facade = state.get_or_create_facade()

    assert record_tables(state, project_id, ["samples"])["samples"] == inline_table(
        facade, "Project", "samples", stored_rows(node, "samples", "Sample")
    )


def test_the_column_naming_the_parent_is_greyed_whatever_its_name() -> None:
    state, project_id = _projects()

    html = _table_html(state, project_id, "samples")

    assert '<td class="readonly-cell" data-col="project_ref">' in html
    assert not re.search(r'name="project_ref"', html)


async def _saves(*args: Any, **kwargs: Any) -> None:
    """Stand-in for the database save; the tests read the in-memory state."""


async def _add_sample(state: AppState, project_id: str, monkeypatch: pytest.MonkeyPatch) -> str:
    init_templates(app_templates())
    monkeypatch.setattr(table_routes, "save_dataset_state", _saves)
    request = Request({"type": "http", "method": "POST", "path": "/", "headers": []})
    response = await table_routes.add_table_row(
        request=request,
        dataset_id="d-1",
        parent_node_id=project_id,
        field_name="samples",
        dataset_state=(object(), state),
        user=None,
        session=None,
    )
    return response.body.decode()


@pytest.mark.asyncio
async def test_a_new_row_offers_the_allowed_values_as_every_row_does(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    state, project_id = _projects()

    html = await _add_sample(state, project_id, monkeypatch)

    assert re.search(r'<select[^>]*name="kind"', html), "the new row's kind cell is a text box"


@pytest.mark.asyncio
async def test_a_new_row_names_its_parent_by_what_the_column_references(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    state, project_id = _projects()

    await _add_sample(state, project_id, monkeypatch)

    new = state.nodes_by_id[project_id].children[-1]
    assert new.instance.model_dump(exclude_none=True).get("project_ref") == "P1"


def _hub_sources() -> list[Path]:
    return sorted(SRC.rglob("*.py"))


def test_no_hub_module_writes_a_table_row_in_python() -> None:
    offenders = [
        str(path.relative_to(SRC)) for path in _hub_sources() if '<tr id="row-' in path.read_text()
    ]

    assert not offenders, f"render partials/record_table_row.html instead: {offenders}"


def test_no_hub_module_names_the_parent_column_itself() -> None:
    """The column naming the parent is metaseed's ``parent_id_fields``."""
    table_modules = [
        SRC / "ui" / "helpers" / "tables.py",
        SRC / "ui" / "routes" / "table.py",
        SRC / "ui" / "routes" / "table_rows.py",
        SRC / "ui" / "forms.py",
    ]
    markers = ('.lower()}_id"', 'endswith("_id")', "def parent_reference_field")
    offenders = [
        f"{path.relative_to(SRC)}:{number}"
        for path in table_modules
        if path.exists()
        for number, line in enumerate(path.read_text().splitlines(), 1)
        if any(marker in line for marker in markers)
    ]

    assert not offenders, "\n".join(offenders)


def test_the_table_template_reads_metaseed_s_context() -> None:
    """The keys of the hub's builders are gone with them."""
    template = (TEMPLATES_DIR / "partials" / "record_table.html").read_text()
    stale = [
        key
        for key in ("is_primitive_list", "inherited_columns", "ontology_fields", "is_single_entity")
        if key in template
    ]

    assert not stale, stale
