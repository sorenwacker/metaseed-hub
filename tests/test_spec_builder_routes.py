"""Route-level input validation and cleanup behavior in the spec builder.

Pins three fixes: client-controlled enum strings (comment reaction) must
produce a 400 instead of an unhandled ValueError, malformed numeric rule input
must surface as a form error instead of a 500, and deleting an entity must not
leave dangling references in other entities or rules. The editing routes are
metaseed's editor, mounted on the draft (#395); the requests go through the
hub's app, so each check covers what a hub user does and what reaches the row.
"""

from __future__ import annotations

import json
import re
from typing import Any

import pytest
from fastapi import HTTPException
from metaseed.specs.schema import (
    EntityDefSpec,
    FieldSpec,
    FieldType,
    ProfileSpec,
    ValidationRuleSpec,
)
from sqlalchemy.ext.asyncio import AsyncSession

from metaseed_hub.ui.spec_builder.access import require_draft_access
from tests.signed_in import owned_draft, signed_in, stored_spec_data


def _cross_referencing_spec() -> ProfileSpec:
    """A spec where Study references Sample in every reference-carrying slot."""
    return ProfileSpec(
        name="demo",
        version="0.1",
        root_entity="Study",
        entities={
            "Study": EntityDefSpec(
                description="study",
                fields=[
                    FieldSpec(name="samples", type=FieldType.LIST, items="Sample"),
                    FieldSpec(name="sample_ref", type=FieldType.STRING, reference="Sample.id"),
                    FieldSpec(name="parent", type=FieldType.STRING, parent_ref="Sample.id"),
                ],
            ),
            "Sample": EntityDefSpec(description="sample", fields=[]),
        },
        validation_rules=[
            ValidationRuleSpec(name="sample_only", description="", applies_to="Sample"),
            ValidationRuleSpec(name="both", description="", applies_to=["Sample", "Study"]),
            ValidationRuleSpec(name="everyone", description="", applies_to="all"),
            ValidationRuleSpec(
                name="sample_exists", description="", applies_to="Study", reference="Sample.id"
            ),
        ],
    )


def _rule_form(**overrides: str) -> dict[str, str]:
    """The rule editor's inputs for the first rule, ``sample_only``."""
    return {"name": "sample_only", "applies_to": "Sample", **overrides}


async def _send(
    session: AsyncSession, method: str, path: str, data: dict[str, Any] | None = None
) -> tuple[Any, dict[str, Any]]:
    """One request against a fresh draft of ``_cross_referencing_spec``.

    Returns:
        The response, and the draft's specification as stored after it.
    """
    draft_id, sub = await owned_draft(session, _cross_referencing_spec())
    with signed_in(sub) as client:
        response = client.request(method, f"/hub/spec-builder/{draft_id}/{path}", data=data)
    return response, (await stored_spec_data(session, draft_id))["spec"]


def _named(items: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    return {item["name"]: item for item in items}


async def test_an_unknown_reaction_returns_400(session: AsyncSession, app_db: None) -> None:
    response, _spec = await _send(
        session, "POST", "comments/irrelevant/react", {"reaction": "explode"}
    )

    assert response.status_code == 400


class TestRuleFormValidation:
    """Malformed rule input must be a form error, not a 500."""

    async def test_a_non_numeric_bound_is_a_form_error(
        self, session: AsyncSession, app_db: None
    ) -> None:
        response, spec = await _send(session, "PUT", "validation-rule/0", _rule_form(minimum="abc"))

        assert response.status_code == 200
        assert "Minimum must be a number" in response.text
        assert spec["validation_rules"][0].get("minimum") is None, "the rule must be unchanged"

    async def test_an_empty_rule_name_is_rejected_on_update(
        self, session: AsyncSession, app_db: None
    ) -> None:
        response, spec = await _send(session, "PUT", "validation-rule/0", _rule_form(name="   "))

        assert "name" in response.text.lower()
        assert spec["validation_rules"][0]["name"] == "sample_only"

    async def test_valid_bounds_are_stored(self, session: AsyncSession, app_db: None) -> None:
        _response, spec = await _send(
            session, "PUT", "validation-rule/0", _rule_form(minimum="1.5", max_items="4")
        )

        rule = spec["validation_rules"][0]
        assert rule["minimum"] == 1.5
        assert rule["max_items"] == 4


class TestEntityDeleteCleanup:
    """Deleting an entity must remove every reference to it, in the stored draft."""

    async def test_what_names_the_entity_goes_with_it(
        self, session: AsyncSession, app_db: None
    ) -> None:
        _response, stored = await _send(session, "DELETE", "entity/Sample")

        assert "Sample" not in stored["entities"]
        fields = _named(stored["entities"]["Study"]["fields"])
        assert "samples" not in fields, "a field nesting the entity can hold nothing now"
        assert fields["sample_ref"].get("reference") is None
        assert fields["parent"].get("parent_ref") is None
        rules = _named(stored["validation_rules"])
        assert "sample_only" not in rules, "a rule applying only to the entity is dropped"
        assert rules["both"]["applies_to"] == ["Study"]
        assert rules["everyone"]["applies_to"] == "all"
        # A rule's ``reference`` (``Entity.field``) named the deleted entity on;
        # fields had theirs cleared, rules kept theirs.
        assert rules["sample_exists"].get("reference") is None


class TestMalformedInputIsAFormErrorNotA500:
    """Client-controlled route input must never reach the database or the enum
    parser as a 500 that also leaves the draft half-changed."""

    async def test_an_unknown_field_type_is_a_form_error(
        self, session: AsyncSession, app_db: None
    ) -> None:
        response, spec = await _send(
            session,
            "PUT",
            "entity/Study/field/0",
            {"name": "renamed", "field_type": "not-a-type"},
        )

        assert response.status_code == 200
        field = spec["entities"]["Study"]["fields"][0]
        assert (field["name"], field["type"]) == ("samples", "list"), "the field is untouched"

    async def test_a_rename_error_does_not_leak_the_new_description(
        self, session: AsyncSession, app_db: None
    ) -> None:
        """A rejected rename must not keep the description sent with it."""
        response, spec = await _send(
            session, "PUT", "entity/Study", {"name": "Sample", "description": "leaked"}
        )

        assert response.status_code == 200
        assert spec["entities"]["Study"]["description"] == "study"

    async def test_an_unknown_field_type_on_add_is_a_form_error(
        self, session: AsyncSession, app_db: None
    ) -> None:
        response, spec = await _send(
            session,
            "POST",
            "entity/Study/field",
            {"name": "brand_new", "field_type": "not-a-type"},
        )

        assert response.status_code == 200
        assert "not-a-type" in response.text, "the form names the type it does not know"
        assert "brand_new" not in [f["name"] for f in spec["entities"]["Study"]["fields"]]


async def test_a_non_uuid_draft_id_is_404(session: AsyncSession) -> None:
    """A UUID column queried with a non-UUID path value raises a DBAPIError 500
    on Postgres; the address is simply wrong, so it is a 404."""
    with pytest.raises(HTTPException) as exc:
        await require_draft_access(session, "not-a-uuid", "also-not")
    assert exc.value.status_code == 404


class TestEntityRenameRewritesEverything:
    """The web rename was a hand-written copy of ``SpecBuilder.rename_entity``
    that had drifted: it moved the entity to the end of the mapping (changing
    the serialized order) and left a rule's ``reference`` naming the old
    entity, so the same draft renamed through the web editor and through MCP
    ended up with different content."""

    async def test_rules_and_position_follow_the_rename(
        self, session: AsyncSession, app_db: None
    ) -> None:
        response, spec = await _send(
            session, "PUT", "entity/Study", {"name": "Trial", "description": "study"}
        )

        assert response.status_code == 200
        rules = _named(spec["validation_rules"])
        assert rules["both"]["applies_to"] == ["Sample", "Trial"]
        assert rules["sample_exists"]["applies_to"] == "Trial"
        assert list(spec["entities"]) == ["Trial", "Sample"]
        assert spec["root_entity"] == "Trial"

    async def test_a_rule_reference_to_the_renamed_entity_is_rewritten(
        self, session: AsyncSession, app_db: None
    ) -> None:
        _response, spec = await _send(
            session, "PUT", "entity/Sample", {"name": "Specimen", "description": "sample"}
        )

        assert _named(spec["validation_rules"])["sample_exists"]["reference"] == "Specimen.id"
        fields = _named(spec["entities"]["Study"]["fields"])
        assert fields["sample_ref"]["reference"] == "Specimen.id"


async def test_an_added_field_reaches_the_diagram(session: AsyncSession, app_db: None) -> None:
    """The ERD reads the entity's fields from the editor the add returns
    (spec-builder-core.js syncEntityFromEditor); without that block the diagram
    kept the old fields until a reload (261126)."""
    response, _spec = await _send(
        session, "POST", "entity/Study/field", {"name": "brand_new", "field_type": "string"}
    )

    block = re.search(
        r'<script type="application/json" data-entity-fields="Study">(.*?)</script>',
        response.text,
        re.S,
    )
    assert block, "the editor carries no field data for the diagram"
    fields = json.loads(block.group(1))
    assert {"name": "brand_new", "type": "string"} | {
        k: fields[-1][k] for k in ("required", "items", "reference")
    } == fields[-1]


async def test_the_field_form_cancels_back_to_its_draft(
    session: AsyncSession, app_db: None
) -> None:
    """metaseed took the per-entity ``entity_url`` out of the field form for one
    ``editor_url`` (metaseed #857); a Cancel outside the draft left the hub."""
    draft_id, sub = await owned_draft(session, _cross_referencing_spec())

    with signed_in(sub) as client:
        form = client.get(f"/hub/spec-builder/{draft_id}/entity/Study/field/0").text

    assert f'hx-get="/hub/spec-builder/{draft_id}/entity/Study"' in form
