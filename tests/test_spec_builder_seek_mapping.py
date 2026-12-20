"""The entity editor shows and sets an entity's SEEK mapping.

The push reads an entity's SEEK role, ISA template and extended metadata type,
and the SEEK controls appear on a dataset only when an entity has the
Investigation role -- yet the builder had no control for any of it. The
settings reached a specification through a YAML import only, and once there
were invisible: an author looking for "the ISA tag for Investigation" found a
field-level dropdown and nothing else. ``docs/spec-builder/index.md#seek-mapping``.

The editor is metaseed's (#395); these requests go through the hub's app, so
they check what a hub user can do and what reaches the draft row.
"""

from __future__ import annotations

from typing import Any

from metaseed.specs.schema import (
    SEEK_ROLES,
    EntityDefSpec,
    FieldSpec,
    FieldType,
    ProfileSpec,
    SeekEntityConfig,
)
from sqlalchemy.ext.asyncio import AsyncSession

from tests.signed_in import owned_draft, signed_in, stored_spec_data


def _spec() -> ProfileSpec:
    """An Investigation mapped onto SEEK, a Study with a grouped extended
    metadata type, and a Note SEEK does not receive."""
    return ProfileSpec(
        name="demo",
        version="0.1",
        root_entity="Investigation",
        entities={
            "Investigation": EntityDefSpec(
                description="the investigation",
                fields=[FieldSpec(name="title", type=FieldType.STRING)],
                seek=SeekEntityConfig(role="Investigation"),
            ),
            "Study": EntityDefSpec(
                description="a study",
                fields=[FieldSpec(name="site_latitude", type=FieldType.STRING)],
                seek=SeekEntityConfig(
                    role="Study",
                    extended_metadata="CropXR study",
                    extended_metadata_groups={"site": "location"},
                ),
            ),
            "Note": EntityDefSpec(
                description="a note",
                fields=[FieldSpec(name="text", type=FieldType.STRING)],
            ),
        },
    )


def _update_form(**overrides: str) -> dict[str, str]:
    values = {
        "description": "",
        "ontology_term": "",
        "seek_role": "",
        "seek_template": "",
        "seek_extended_metadata": "",
    }
    values.update(overrides)
    return values


async def _put(
    session: AsyncSession, spec: ProfileSpec, entity: str, **form: str
) -> tuple[str, Any]:
    """The editor's answer to saving ``entity``'s form, and the entity as stored after."""
    draft_id, sub = await owned_draft(session, spec)
    with signed_in(sub) as client:
        response = client.put(
            f"/hub/spec-builder/{draft_id}/entity/{entity}", data=_update_form(**form)
        )
    assert response.status_code == 200
    stored = (await stored_spec_data(session, draft_id))["spec"]["entities"][entity]
    return response.text, stored


async def _page(session: AsyncSession, entity: str) -> str:
    draft_id, sub = await owned_draft(session, _spec())
    with signed_in(sub) as client:
        return client.get(f"/hub/spec-builder/{draft_id}/entity/{entity}").text


class TestTheSectionIsShown:
    async def test_the_editor_offers_every_role(self, session: AsyncSession, app_db: None) -> None:
        html = await _page(session, "Note")

        assert 'data-testid="entity-seek-role"' in html
        for role in SEEK_ROLES:
            assert f'value="{role}"' in html, f"the role {role} is not on offer"
        assert 'data-testid="entity-seek-template"' in html
        assert 'data-testid="entity-seek-extended-metadata"' in html

    async def test_a_mapped_entity_shows_its_mapping(
        self, session: AsyncSession, app_db: None
    ) -> None:
        html = await _page(session, "Study")

        assert 'value="Study" selected' in html
        assert 'value="CropXR study"' in html


class TestTheMappingIsSet:
    async def test_a_role_and_type_are_stored(self, session: AsyncSession, app_db: None) -> None:
        _html, note = await _put(
            session,
            _spec(),
            "Note",
            description="a note",
            seek_role="Assay",
            seek_extended_metadata="CropXR assay",
        )

        assert note["seek"] == {"role": "Assay", "extended_metadata": "CropXR assay"}

    async def test_a_template_binds_a_sample_level_entity(
        self, session: AsyncSession, app_db: None
    ) -> None:
        _html, note = await _put(
            session, _spec(), "Note", seek_role="Sample", seek_template="CropXR source"
        )

        assert note["seek"] == {"role": "Sample", "template": "CropXR source"}

    async def test_clearing_everything_removes_the_mapping(
        self, session: AsyncSession, app_db: None
    ) -> None:
        _html, investigation = await _put(
            session, _spec(), "Investigation", description="the investigation"
        )

        assert investigation.get("seek") is None

    async def test_groups_the_editor_cannot_show_survive_an_update(
        self, session: AsyncSession, app_db: None
    ) -> None:
        """The prefix-to-attribute groups have no control; saving the form must
        not drop what it does not show."""
        _html, study = await _put(
            session,
            _spec(),
            "Study",
            description="a study",
            seek_role="Study",
            seek_extended_metadata="CropXR study v2",
        )

        assert study["seek"]["extended_metadata"] == "CropXR study v2"
        assert study["seek"]["extended_metadata_groups"] == {"site": "location"}

    async def test_an_unknown_role_is_a_form_error(
        self, session: AsyncSession, app_db: None
    ) -> None:
        html, note = await _put(
            session, _spec(), "Note", description="changed", seek_role="Experiment"
        )

        assert "Experiment" in html
        assert note.get("seek") is None
        assert note["description"] == "a note", "nothing else changed either"


async def test_an_assays_measurement_and_technology_type_survive_an_update(
    session: AsyncSession, app_db: None
) -> None:
    """The editor has no control for an Assay's SEEK types (#372); a save kept
    the four settings it knew and dropped these two."""
    spec = _spec()
    spec.entities["Assay"] = EntityDefSpec(
        description="an assay",
        fields=[FieldSpec(name="title", type=FieldType.STRING)],
        seek=SeekEntityConfig(
            role="Assay",
            measurement_type="test measurement",
            technology_type="test technology",
        ),
    )

    _html, assay = await _put(session, spec, "Assay", description="edited", seek_role="Assay")

    assert (assay["seek"]["measurement_type"], assay["seek"]["technology_type"]) == (
        "test measurement",
        "test technology",
    )
