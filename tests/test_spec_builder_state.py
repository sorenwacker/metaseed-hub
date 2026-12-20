"""Tests that the stored form of a draft's state is lossless.

A draft is cloned from a published spec via ``state_from_stored`` and saved back
via ``stored_state``. The stored form must therefore preserve every field of the
ProfileSpec schema, including spec_version, ontologies, entity examples, and the
coordinate/date-range validation-rule fields.
"""

from metaseed.session.spec_builder import SpecBuilderState
from metaseed.specs.schema import (
    EntityDefSpec,
    FieldSpec,
    FieldType,
    OntologyDefinition,
    ProfileSpec,
    ValidationRuleSpec,
)
from sqlalchemy.ext.asyncio import AsyncSession

from metaseed_hub.ui.spec_builder.state import state_from_stored, stored_state
from tests.factories import make_spec_draft
from tests.signed_in import account, signed_in, stored_spec_data


def _rich_spec() -> ProfileSpec:
    return ProfileSpec(
        name="P",
        version="1.0",
        spec_version="2.0",
        ontologies={"envo": OntologyDefinition(name="ENVO", uri="http://envo")},
        root_entity="Investigation",
        entities={
            "Investigation": EntityDefSpec(
                description="An investigation",
                fields=[
                    FieldSpec(
                        name="studies",
                        type=FieldType.LIST,
                        items="Study",
                        owns=True,
                        tier="required",
                        label="Studies",
                        unit="count",
                        example="STU-1",
                        options=["a", "b"],
                    ),
                    FieldSpec(
                        name="unique_id",
                        type=FieldType.STRING,
                        is_identifier=True,
                        is_label=True,
                    ),
                ],
                example={"unique_id": "INV-1"},
            )
        },
        validation_rules=[
            ValidationRuleSpec(
                name="coords",
                description="lat/lon present",
                applies_to="all",
                type="coordinate_pair",
                message="bad coordinates",
                lat_field="latitude",
                lon_field="longitude",
            ),
            ValidationRuleSpec(
                name="dates",
                description="range valid",
                applies_to="all",
                type="date_range",
                start_field="start_date",
                end_field="end_date",
            ),
        ],
    )


def test_state_roundtrip_preserves_all_spec_fields() -> None:
    """stored_state/state_from_stored round-trips a rich spec without dropping fields."""
    state = SpecBuilderState(spec=_rich_spec())

    restored = state_from_stored(stored_state(state))

    assert restored.spec is not None
    spec = restored.spec
    # Profile-level fields the old manual serializer dropped.
    assert spec.spec_version == "2.0"
    assert spec.ontologies is not None
    assert spec.ontologies["envo"].name == "ENVO"
    # Entity-level field the old serializer dropped.
    assert spec.entities["Investigation"].example == {"unique_id": "INV-1"}
    # spec_version 0.6 field markers the builder must preserve (the ones the hub
    # editor now exposes: owns / is_identifier / is_label / tier / label / unit /
    # example / options).
    fields = {f.name: f for f in spec.entities["Investigation"].fields}
    studies = fields["studies"]
    assert studies.owns is True
    assert studies.tier == "required"
    assert studies.label == "Studies"
    assert studies.unit == "count"
    assert studies.example == "STU-1"
    assert studies.options == ["a", "b"]
    uid = fields["unique_id"]
    assert uid.is_identifier is True
    assert uid.is_label is True
    # Validation-rule fields the old serializer dropped.
    coords = next(r for r in spec.validation_rules if r.name == "coords")
    assert coords.type == "coordinate_pair"
    assert coords.message == "bad coordinates"
    assert coords.lat_field == "latitude"
    assert coords.lon_field == "longitude"
    dates = next(r for r in spec.validation_rules if r.name == "dates")
    assert dates.type == "date_range"
    assert dates.start_field == "start_date"
    assert dates.end_field == "end_date"


def test_state_roundtrip_preserves_basic_spec() -> None:
    """A minimal spec still round-trips correctly."""
    state = SpecBuilderState(spec=ProfileSpec(name="Basic", version="0.1"))

    restored = state_from_stored(stored_state(state))

    assert restored.spec is not None
    assert restored.spec.name == "Basic"
    assert restored.spec.version == "0.1"


async def test_reset_clears_the_editing_pointers(session: AsyncSession, app_db: None) -> None:
    """Resetting a draft must not persist pointers into the now-empty spec."""
    sub, owner, tenant = await account(session, "owner")
    state = SpecBuilderState(spec=ProfileSpec(name="test-old", version="1.0"))
    state.editing_entity = "Sample"
    state.editing_field_idx = 3
    state.editing_rule_idx = 2
    draft = make_spec_draft(
        tenant=tenant, user=owner, name="test-reset", version="2.0", spec_data=stored_state(state)
    )
    session.add(draft)
    await session.commit()

    with signed_in(sub) as client:
        client.post(f"/hub/spec-builder/{draft.id}/reset", follow_redirects=False)

    stored = await stored_spec_data(session, draft.id)
    assert stored["spec"]["name"] == "test-reset"
    assert stored["spec"]["version"] == "2.0"
    assert stored["spec"]["entities"] == {}
    assert stored["editing_entity"] is None
    assert stored["editing_field_idx"] is None
    assert stored["editing_rule_idx"] is None


def test_clone_is_not_reachable_by_get() -> None:
    """Cloning creates a draft — a state change no GET may perform.

    A crawler, browser prefetch, or link preview following the old GET link
    minted drafts the user never asked for.
    """
    from fastapi import APIRouter
    from fastapi.templating import Jinja2Templates

    from metaseed_hub.ui.spec_builder.routes.list_routes import register_list_routes

    router = APIRouter()
    register_list_routes(router, Jinja2Templates(directory="src/metaseed_hub/ui/templates"))
    clone_routes = [route for route in router.routes if "/clone/" in getattr(route, "path", "")]
    assert clone_routes, "the clone route exists"
    for route in clone_routes:
        assert route.methods == {"POST"}, route.methods
