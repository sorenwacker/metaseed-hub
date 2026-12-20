"""Only allowed values restrict a field; suggested values are offered, never enforced (#400).

metaseed #776: a field's allowed values are ``constraints.enum``, which
``FieldSpec.allowed_values()`` returns and ``field_info`` reports as
``allowed_values``; its ``options`` are suggestions validation never checks. The
hub's table turned suggestions into a dropdown of the only choices, which showed a
stored value outside them as empty, and the form read ``constraints.enum`` itself,
offered no suggestions and dropped a stored value outside the enum on the next save.
"""

from __future__ import annotations

import re
from pathlib import Path

from metaseed import MetaseedClient
from metaseed.facade.core import ProfileFacade
from metaseed.session.state import AppState
from metaseed.specs.loader import SpecLoader

from metaseed_hub.ui.helpers.tables import build_entity_form_context, build_inline_tables
from tests.conftest import app_templates

SRC = Path(__file__).resolve().parents[1] / "src" / "metaseed_hub"
SUGGESTED = ["test-sequencer-a", "test-sequencer-b"]


def _state() -> tuple[AppState, str, str]:
    """An ENA 1.0 dataset whose ``instrument_model`` suggests values.

    The experiment's stored values lie outside both lists: an instrument the
    suggestions do not name, and a library layout the enum does not allow.
    """
    spec = SpecLoader().load_profile("1.0", "ena").model_copy(deep=True)
    field = next(f for f in spec.entities["Experiment"].fields if f.name == "instrument_model")
    field.options = list(SUGGESTED)
    client = MetaseedClient.from_facade(ProfileFacade("ena", "1.0", spec=spec))
    study = client.create_entity("Study", {"alias": "test-study"}, skip_validation=True)
    experiment = client.create_entity(
        "Experiment",
        {
            "alias": "test-exp",
            "instrument_model": "test-sequencer-c",
            "library_layout": "test-layout",
        },
        parent_id=study.id,
        skip_validation=True,
    )
    state = AppState()
    state.profile, state.version, state.facade = "ena", "1.0", client.facade
    state.invalidate_cache()
    return state, study.id, experiment.id


def _table_cells() -> dict[str, str]:
    state, study_id, _ = _state()
    field = {"name": "experiments", "item_type": "Experiment"}
    html = (
        app_templates()
        .get_template("partials/inline_table.html")
        .render(
            field=field,
            inline_tables=build_inline_tables(state, study_id, [field]),
            dataset_id="d",
            node_id=study_id,
        )
    )
    return dict(re.findall(r'<td class="editable-cell" data-col="([^"]+)">(.*?)</td>', html, re.S))


def _form_groups() -> dict[str, str]:
    state, study_id, experiment_id = _state()
    helper = state.facade.require_helper("Experiment")
    context = build_entity_form_context(state, helper, node_id=experiment_id, parent_id=study_id)
    html = (
        app_templates()
        .get_template("partials/entity_form.html")
        .render(entity_type="Experiment", node_id=experiment_id, dataset_id="d", **context)
    )
    groups = re.findall(
        r'<div class="form-group">(.*?)</small>|<div class="form-group">(.*?)</div>', html, re.S
    )
    by_field: dict[str, str] = {}
    for group in ("".join(g) for g in groups):
        name = re.search(r'name="([^"]+)"', group)
        if name:
            by_field[name.group(1)] = group
    return by_field


def _suggestions(markup: str) -> list[str]:
    listed = re.search(r'list="([^"]+)"', markup)
    assert listed, "the text box names no list of suggestions"
    datalist = re.search(
        rf'<datalist id="{re.escape(listed.group(1))}">(.*?)</datalist>', markup, re.S
    )
    assert datalist, "the named list of suggestions is not beside the text box"
    return re.findall(r'<option value="([^"]*)"', datalist.group(1))


def _choices(markup: str) -> list[str]:
    select = re.search(r"<select\b.*?</select>", markup, re.S)
    assert select, "not a dropdown"
    return re.findall(r'<option value="([^"]*)"', select.group(0))


class TestTheTable:
    def test_a_suggesting_column_is_a_text_box_that_offers_its_suggestions(self) -> None:
        cell = _table_cells()["instrument_model"]

        assert "<select" not in cell
        assert re.search(r'<input[^>]*value="test-sequencer-c"', cell), (
            "the stored value is not kept"
        )
        assert _suggestions(cell) == SUGGESTED

    def test_an_allowed_column_keeps_a_stored_value_outside_its_list(self) -> None:
        cell = _table_cells()["library_layout"]

        assert _choices(cell) == ["", "test-layout", "SINGLE", "PAIRED"]
        assert re.search(
            r'<option value="test-layout"\s+selected>test-layout \(not allowed\)', cell
        )


class TestTheForm:
    def test_a_suggesting_field_is_a_text_box_that_offers_its_suggestions(self) -> None:
        group = _form_groups()["instrument_model"]

        assert "<select" not in group
        assert re.search(r'<input[^>]*value="test-sequencer-c"', group, re.S)
        assert _suggestions(group) == SUGGESTED

    def test_an_allowed_field_keeps_a_stored_value_outside_its_list(self) -> None:
        group = _form_groups()["library_layout"]

        assert _choices(group) == ["", "test-layout", "SINGLE", "PAIRED"]
        assert re.search(
            r'<option value="test-layout"\s+selected>test-layout \(not allowed\)', group
        )


def test_no_hub_code_reads_a_fields_enum_itself() -> None:
    """A field's allowed values come from ``FieldSpec.allowed_values()``, through
    ``field_info``'s ``allowed_values``; the hub resolving them itself is how its
    table and form came to disagree with metaseed's. A validation rule's own
    ``enum`` is a different setting and is not matched.
    """
    reads = re.compile(
        r"constraints\.enum\b(?!\s*=[^=])|getattr\(\s*\w*constraints\w*\s*,\s*[\"']enum[\"']"
    )
    offenders = [
        f"{path.relative_to(SRC)}:{number}"
        for path in sorted([*SRC.rglob("*.py"), *SRC.rglob("*.html")])
        if "spec_builder" not in path.parts
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1)
        if reads.search(line)
    ]

    assert offenders == []
