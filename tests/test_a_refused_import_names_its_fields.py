"""A specification file the hub refuses is named problem by problem, by entity and field.

**Import YAML** answered a refused file with pydantic's error text, which
locates a problem by list index and ends with a link to pydantic's site. The
hub reads a handed-in specification through metaseed's
``SpecBuilder.from_yaml``, so the page names each problem as metaseed's Repair
page and Spec Builder do.
"""

from __future__ import annotations

import pytest
import yaml
from sqlalchemy.ext.asyncio import AsyncSession

#: A specification with two refused fields: each sets a pattern on a list that
#: holds no item type.
TWO_REFUSED = {
    "name": "test-two-refused",
    "version": "1.0",
    "root_entity": "Agent",
    "entities": {
        "Agent": {
            "fields": [
                {"name": "name", "type": "string", "example": "Ada"},
                {"name": "agent_type", "type": "list", "constraints": {"pattern": "^[a-z]+$"}},
                {"name": "roles", "type": "list", "constraints": {"pattern": "^[A-Z]+$"}},
            ]
        }
    },
}


@pytest.mark.asyncio
async def test_a_refused_import_names_each_problem_by_entity_and_field(
    session: AsyncSession, app_db: None
) -> None:
    from tests.signed_in import account, signed_in

    sub, _user, _tenant = await account(session, "author")
    await session.commit()

    with signed_in(sub) as client:
        page = client.post(
            "/hub/spec-builder/import",
            files={
                "spec_file": ("profile.yaml", yaml.safe_dump(TWO_REFUSED), "application/x-yaml")
            },
        ).text

    for field in ("agent_type", "roles"):
        assert (
            f"Agent.{field}: a pattern applies to each item of a list of strings, "
            "but this list holds no item type"
        ) in page
    assert "errors.pydantic.dev" not in page
