"""A fresh table row carries only what is genuinely derivable.

`_get_default_values` fabricated placeholder data — "New Title", 0, 0.0,
False — and the add-row route persisted it with validation skipped: values
the user never entered, saved as if they had. Only two things are derivable
for a new row: a fresh identifier (the row needs an identity to be
addressable) and the reference to the parent it was created under, which
metaseed's ``parent_reference_values`` reads from the parent.
"""

from __future__ import annotations

from typing import Any

import pytest
from metaseed import MetaseedClient
from metaseed.session.state import AppState
from starlette.requests import Request

from metaseed_hub.ui.render import init_templates
from metaseed_hub.ui.routes import table as table_routes
from metaseed_hub.ui.routes.table_rows import _get_default_values
from tests.conftest import app_templates


def test_only_the_identifier_is_given() -> None:
    client = MetaseedClient("miappe", "1.2")

    defaults = _get_default_values(client.facade.get_helper("Study"))

    assert list(defaults) == ["unique_id"]
    assert defaults["unique_id"], "a new row needs an identity"


async def _saves(*args: Any, **kwargs: Any) -> None:
    """Stand-in for the database save; the test reads the in-memory state."""


@pytest.mark.asyncio
async def test_a_new_row_names_its_parent_and_nothing_is_fabricated(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client = MetaseedClient("miappe", "1.2")
    inv = client.create_entity("Investigation", {"unique_id": "INV-1", "title": "T"})
    state = AppState()
    state.profile, state.version, state.facade = "miappe", "1.2", client.facade
    state.invalidate_cache()
    init_templates(app_templates())
    monkeypatch.setattr(table_routes, "save_dataset_state", _saves)

    await table_routes.add_table_row(
        request=Request({"type": "http", "method": "POST", "path": "/", "headers": []}),
        dataset_id="d-1",
        parent_node_id=inv.id,
        field_name="studies",
        dataset_state=(object(), state),
        user=None,
        session=None,
    )

    values = state.nodes_by_id[inv.id].children[-1].instance.model_dump(exclude_none=True)
    assert values.get("investigation_id") == "INV-1"
    fabricated = {
        k: v
        for k, v in values.items()
        if (isinstance(v, str) and v.startswith("New ")) or v in (0, 0.0, False)
    }
    assert not fabricated, f"fabricated values would persist as real data: {fabricated}"
