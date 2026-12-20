"""The hub's spec builder accepts the names metaseed's accepts (finding 47).

The hub carried its own ``validate_field_name``, which had drifted from the
library's: a field named ``sample-id`` is valid in metaseed's spec builder and
in the profiles it saves, and the hub's add-field route refused it. The hub
now serves metaseed's editor itself (#395).
"""

from __future__ import annotations

from metaseed.specs.schema import EntityDefSpec, ProfileSpec
from sqlalchemy.ext.asyncio import AsyncSession

from tests.signed_in import owned_draft, signed_in, stored_spec_data


async def test_a_hyphenated_field_name_is_added(session: AsyncSession, app_db: None) -> None:
    spec = ProfileSpec(
        name="demo",
        version="0.1",
        root_entity="Study",
        entities={"Study": EntityDefSpec(description="study", fields=[])},
    )
    draft_id, sub = await owned_draft(session, spec)

    with signed_in(sub) as client:
        client.post(
            f"/hub/spec-builder/{draft_id}/entity/Study/field",
            data={"name": "sample-id", "field_type": "string"},
        )

    fields = (await stored_spec_data(session, draft_id))["spec"]["entities"]["Study"]["fields"]
    assert "sample-id" in [f["name"] for f in fields]
