"""A table cell of a list of plain values stores the values it holds (metaseed #912).

A cell holds such a list as its values separated by commas, as the table shows
it and as a workbook cell does. The hub's cell route stored the cell's text as
one string, which the model refuses as not a list. It reads a cell through
metaseed's ``cell_value``, as metaseed's own table does through ``metaseed.cell_text``.
"""

from __future__ import annotations

from typing import Any

import pytest
from metaseed import MetaseedClient
from metaseed.session.state import AppState

from metaseed_hub.ui.routes import table as table_routes


class _Request:
    """A form-posting request."""

    def __init__(self, form: dict[str, str]) -> None:
        self._form = form

    async def form(self) -> dict[str, str]:
        return self._form


async def _saves(*args: Any, **kwargs: Any) -> None:
    """Stand-in for the database save; the test reads the in-memory state."""


@pytest.mark.asyncio
async def test_a_hierarchy_typed_in_a_study_cell_is_stored_as_its_levels(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client = MetaseedClient("miappe", "1.2")
    client.create_entity("Study", {"unique_id": "STU-1", "title": "S"}, skip_validation=True)
    state = AppState()
    state.profile, state.version, state.client = "miappe", "1.2", client
    state.invalidate_cache()
    node_id = next(iter(state.nodes_by_id))
    monkeypatch.setattr(table_routes, "save_dataset_state", _saves)

    response = await table_routes.update_table_cell(
        request=_Request({"observation_unit_level_hierarchy": "block, plot"}),
        dataset_id="d-1",
        node_id=node_id,
        dataset_state=(object(), state),
        user=None,
        session=None,
    )

    assert response.status_code == 200
    stored = state.nodes_by_id[node_id].data["observation_unit_level_hierarchy"]
    assert stored == ["block", "plot"]
