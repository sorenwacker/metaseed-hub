"""The DCAT marker must be settable from the browser field editor.

metaseed's ``FieldSpec`` carries a ``dcat`` marker naming the DCAT property a
root-entity field supplies on the dataset's catalogue record. Its eleven sibling
markers were already editable in the web field editor; this one was reachable
only over MCP, so a specification authored in the browser could not describe its
dataset to a catalogue at all. These tests drive the field editor's own routes,
so the form wiring is what is exercised, not a helper underneath it. The editor
is metaseed's (#395); the requests go through the hub's app to the draft row.
"""

from __future__ import annotations

from typing import Any

from metaseed.specs.schema import ISA_TAGS, EntityDefSpec, FieldSpec, FieldType, ProfileSpec
from sqlalchemy.ext.asyncio import AsyncSession

from tests.signed_in import owned_draft, signed_in, stored_spec_data

_FIELD = "entity/Investigation/field/0"


def _investigation_spec() -> ProfileSpec:
    """A root entity with one dataset-level field, the case DCAT is meant for."""
    return ProfileSpec(
        name="demo",
        version="0.1",
        root_entity="Investigation",
        entities={
            "Investigation": EntityDefSpec(
                description="investigation",
                fields=[FieldSpec(name="submission_date", type=FieldType.STRING)],
            )
        },
    )


async def _put_each(
    session: AsyncSession, *forms: dict[str, str], spec: ProfileSpec | None = None
) -> tuple[str, dict[str, Any], str, str]:
    """Save the field once per form, in order.

    Returns:
        The last answer, the field as stored after, the draft id and the sub.
    """
    draft_id, sub = await owned_draft(session, spec or _investigation_spec())
    text = ""
    with signed_in(sub) as client:
        for form in forms:
            text = client.put(
                f"/hub/spec-builder/{draft_id}/{_FIELD}", data={"name": "submission_date", **form}
            ).text
    stored = (await stored_spec_data(session, draft_id))["spec"]["entities"]["Investigation"]
    return text, stored["fields"][0], draft_id, sub


class TestDcatMarker:
    """The DCAT property marker, set and re-read through the field editor.

    DCAT is an adapter like ENA and SEEK; its marker writes for every
    signed-in user (the per-group gate is gone).
    """

    async def test_the_marker_is_stored_on_the_field(
        self, session: AsyncSession, app_db: None
    ) -> None:
        _text, field, _draft, _sub = await _put_each(session, {"dcat": "dct:issued"})

        assert field["dcat"] == "dct:issued"

    async def test_the_marker_survives_a_reload_of_the_form(
        self, session: AsyncSession, app_db: None
    ) -> None:
        _text, _field, draft_id, sub = await _put_each(session, {"dcat": "dct:issued"})

        with signed_in(sub) as client:
            body = client.get(f"/hub/spec-builder/{draft_id}/{_FIELD}").text

        assert 'name="dcat"' in body, "the field editor offers no DCAT input"
        assert 'value="dct:issued"' in body, "the stored DCAT property is not shown back"

    async def test_clearing_the_input_removes_the_marker(
        self, session: AsyncSession, app_db: None
    ) -> None:
        _text, field, _draft, _sub = await _put_each(
            session, {"dcat": "dct:issued"}, {"dcat": "   "}
        )

        assert field.get("dcat") is None


class TestIsaTagWithinAndReferenceScope:
    """The field form shows three controls whose values were silently dropped:
    ``update_field`` declared none of them, so FastAPI discarded what the
    form posted, and ``get_field_form`` passed no ``isa_tags`` so the ISA tag
    select offered nothing but "(unset)". The MCP tool accepted all three -- a
    capability reachable only from MCP, which the project treats as unfinished.
    """

    async def test_the_form_offers_the_isa_tags(self, session: AsyncSession, app_db: None) -> None:
        draft_id, sub = await owned_draft(session, _investigation_spec())

        with signed_in(sub) as client:
            body = client.get(f"/hub/spec-builder/{draft_id}/{_FIELD}").text

        for tag in ISA_TAGS:
            assert f'value="{tag}"' in body, f"the ISA tag {tag} is not on offer"

    async def test_set_values_are_stored(self, session: AsyncSession, app_db: None) -> None:
        _text, field, _draft, _sub = await _put_each(
            session,
            {"isa_tag": "sample", "within": "CO_715:0000006", "reference_scope": "external"},
        )

        assert (field["isa_tag"], field["within"], field["reference_scope"]) == (
            "sample",
            "CO_715:0000006",
            "external",
        )

    async def test_empty_values_clear_what_was_set(
        self, session: AsyncSession, app_db: None
    ) -> None:
        spec = _investigation_spec()
        stored = spec.entities["Investigation"].fields[0]
        stored.isa_tag, stored.within, stored.reference_scope = "sample", "CO_715:1", "external"

        _text, field, _draft, _sub = await _put_each(session, {}, spec=spec)

        assert (field.get("isa_tag"), field.get("within"), field.get("reference_scope")) == (
            None,
            None,
            None,
        )

    async def test_an_unknown_isa_tag_is_a_form_error(
        self, session: AsyncSession, app_db: None
    ) -> None:
        """FieldSpec validates the tag at construction only; an assignment of
        a typo would be stored and rejected later by SEEK as a missing tag."""
        text, field, _draft, _sub = await _put_each(session, {"isa_tag": "smaple"})

        assert "smaple" in text
        assert field.get("isa_tag") is None
