"""The hub's spec builder accepts the names metaseed's accepts (finding 47).

The hub carried its own ``validate_field_name``, which had drifted from the
library's: a field named ``sample-id`` is valid in metaseed's spec builder and
in the profiles it saves, and the hub's add-field route refused it.
"""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from metaseed_hub.ui.spec_builder.routes.field_routes import register_field_routes
from tests.test_spec_builder_routes import (
    _context,
    _cross_referencing_spec,
    _endpoint,
    _owned_draft,
    _request,
)


async def test_a_hyphenated_field_name_is_added(session: AsyncSession) -> None:
    draft, tenant, owner = await _owned_draft(session, _cross_referencing_spec())
    ctx = await _context(session, draft, tenant, owner)
    endpoint = _endpoint(register_field_routes, "/entity/{entity_name}/field", "POST")

    await endpoint(
        request=_request("POST"),
        entity_name="Study",
        ctx=ctx,
        session=session,
        name="sample-id",
        field_type="string",
    )

    assert "sample-id" in [f.name for f in ctx.spec.entities["Study"].fields]
