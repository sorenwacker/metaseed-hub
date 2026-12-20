"""Route-level input validation and cleanup behavior in the spec builder.

Pins three fixes: client-controlled enum strings (member role, comment
reaction) must produce a 400 instead of an unhandled ValueError, malformed
numeric rule input must surface as a form error instead of a 500, and deleting
an entity must not leave dangling references in other entities or rules.
"""

from __future__ import annotations

from typing import Any

import pytest
from fastapi import APIRouter, Request
from fastapi.templating import Jinja2Templates
from metaseed.specs.schema import (
    EntityDefSpec,
    FieldSpec,
    FieldType,
    ProfileSpec,
    ValidationRuleSpec,
)
from sqlalchemy.ext.asyncio import AsyncSession

from metaseed_hub.models import SpecDraft, Tenant, User
from metaseed_hub.ui.spec_builder.access import DraftContext, load_state_for_draft
from metaseed_hub.ui.spec_builder.routes.comment_routes import register_comment_routes
from metaseed_hub.ui.spec_builder.routes.entity_routes import register_entity_routes
from metaseed_hub.ui.spec_builder.routes.field_routes import register_field_routes
from metaseed_hub.ui.spec_builder.routes.rule_routes import register_rule_routes
from metaseed_hub.ui.spec_builder.state import SpecBuilderState
from tests.factories import make_spec_draft, make_tenant, make_user

_TEMPLATES = Jinja2Templates(directory="src/metaseed_hub/ui/templates")


def _endpoint(register: Any, path_suffix: str, method: str) -> Any:
    """The registered endpoint function for a spec-builder route."""
    router = APIRouter()
    register(router, _TEMPLATES)
    for route in router.routes:
        if route.path.endswith(path_suffix) and method in route.methods:  # type: ignore[attr-defined]
            return route.endpoint  # type: ignore[attr-defined]
    raise AssertionError(f"no route {method} ...{path_suffix}")


def _request(method: str) -> Request:
    return Request({"type": "http", "method": method, "path": "/", "headers": []})


def _rule_form(**overrides: str) -> dict[str, str]:
    """Every form field of the rule update route, so direct endpoint calls do
    not fall back to the FastAPI ``Form`` sentinel defaults."""
    values = {
        "name": "sample_only",
        "description": "",
        "applies_to": "all",
        "field": "",
        "condition": "",
        "pattern": "",
        "minimum": "",
        "maximum": "",
        "enum_values": "",
        "reference": "",
        "unique_within": "",
        "min_items": "",
        "max_items": "",
    }
    values.update(overrides)
    return values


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


async def _owned_draft(session: AsyncSession, spec: ProfileSpec) -> tuple[SpecDraft, Tenant, User]:
    tenant = make_tenant()
    session.add(tenant)
    await session.flush()
    owner = make_user(tenant=tenant, email="owner@example.org")
    session.add(owner)
    await session.flush()
    draft = make_spec_draft(
        tenant=tenant,
        user=owner,
        name="demo",
        spec_data=SpecBuilderState(spec=spec).to_dict(),
    )
    session.add(draft)
    await session.commit()
    return draft, tenant, owner


async def _context(
    session: AsyncSession, draft: SpecDraft, tenant: Tenant, user: User
) -> DraftContext:
    builder, loaded = await load_state_for_draft(session, draft.id, user.id)
    return DraftContext(builder=builder, draft=loaded, user_id=user.id, tenant_id=tenant.id)


class TestInvalidEnumInput:
    """Client-controlled enum strings must fail as validation errors."""

    async def test_an_unknown_reaction_returns_400(self, session: AsyncSession) -> None:
        draft, tenant, owner = await _owned_draft(session, _cross_referencing_spec())
        endpoint = _endpoint(register_comment_routes, "/{comment_id}/react", "POST")

        response = await endpoint(
            request=_request("POST"),
            draft_id=draft.id,
            comment_id="irrelevant",
            session=session,
            user_ctx=(owner.id, tenant.id),
            reaction="explode",
        )

        assert response.status_code == 400


class TestRuleFormValidation:
    """Malformed rule input must be a form error, not a 500."""

    async def test_a_non_numeric_bound_is_a_form_error(self, session: AsyncSession) -> None:
        draft, tenant, owner = await _owned_draft(session, _cross_referencing_spec())
        ctx = await _context(session, draft, tenant, owner)
        endpoint = _endpoint(register_rule_routes, "/validation-rule/{idx}", "PUT")

        response = await endpoint(
            request=_request("PUT"),
            idx=0,
            ctx=ctx,
            session=session,
            **_rule_form(minimum="abc"),
        )

        assert response.status_code == 200
        assert "Minimum must be a number" in response.body.decode()
        assert ctx.spec.validation_rules[0].minimum is None, "the rule must be unchanged"

    async def test_an_empty_rule_name_is_rejected_on_update(self, session: AsyncSession) -> None:
        draft, tenant, owner = await _owned_draft(session, _cross_referencing_spec())
        ctx = await _context(session, draft, tenant, owner)
        endpoint = _endpoint(register_rule_routes, "/validation-rule/{idx}", "PUT")

        response = await endpoint(
            request=_request("PUT"),
            idx=0,
            ctx=ctx,
            session=session,
            **_rule_form(name="   "),
        )

        assert "Rule name is required" in response.body.decode()
        assert ctx.spec.validation_rules[0].name == "sample_only"

    async def test_valid_bounds_are_stored(self, session: AsyncSession) -> None:
        draft, tenant, owner = await _owned_draft(session, _cross_referencing_spec())
        ctx = await _context(session, draft, tenant, owner)
        endpoint = _endpoint(register_rule_routes, "/validation-rule/{idx}", "PUT")

        await endpoint(
            request=_request("PUT"),
            idx=0,
            ctx=ctx,
            session=session,
            **_rule_form(minimum="1.5", max_items="4"),
        )

        rule = ctx.spec.validation_rules[0]
        assert rule.minimum == 1.5
        assert rule.max_items == 4


class TestEntityDeleteCleanup:
    """Deleting an entity must remove every reference to it."""

    @pytest.fixture
    async def deleted_sample(self, session: AsyncSession) -> tuple[DraftContext, AsyncSession]:
        draft, tenant, owner = await _owned_draft(session, _cross_referencing_spec())
        ctx = await _context(session, draft, tenant, owner)
        endpoint = _endpoint(register_entity_routes, "/entity/{name}", "DELETE")
        await endpoint(request=_request("DELETE"), name="Sample", ctx=ctx, session=session)
        return ctx, session

    async def test_field_references_are_cleared(
        self, deleted_sample: tuple[DraftContext, AsyncSession]
    ) -> None:
        ctx, _session = deleted_sample
        fields = {f.name: f for f in ctx.spec.entities["Study"].fields}
        assert fields["samples"].items is None
        assert fields["sample_ref"].reference is None
        assert fields["parent"].parent_ref is None

    async def test_rules_no_longer_name_the_entity(
        self, deleted_sample: tuple[DraftContext, AsyncSession]
    ) -> None:
        ctx, _session = deleted_sample
        rules = {r.name: r for r in ctx.spec.validation_rules}
        assert "sample_only" not in rules, "a rule applying only to the entity is dropped"
        assert rules["both"].applies_to == ["Study"]
        assert rules["everyone"].applies_to == "all"

    async def test_rule_references_are_cleared(
        self, deleted_sample: tuple[DraftContext, AsyncSession]
    ) -> None:
        """A rule's ``reference`` (``Entity.field``) named the deleted entity
        on; fields had theirs cleared, rules kept theirs."""
        ctx, _session = deleted_sample
        rules = {r.name: r for r in ctx.spec.validation_rules}
        assert rules["sample_exists"].reference is None

    async def test_the_cleanup_is_persisted(
        self, deleted_sample: tuple[DraftContext, AsyncSession]
    ) -> None:
        ctx, session = deleted_sample
        await session.refresh(ctx.draft)
        stored = ctx.draft.spec_data["spec"]
        assert "Sample" not in stored["entities"]
        assert all(
            "Sample" not in str(rule.get("applies_to")) for rule in stored["validation_rules"]
        )


def _field_form(**overrides: str) -> dict[str, object]:
    """Every form field of update_field, so a direct call does not hit the
    FastAPI Form sentinel defaults."""
    values: dict[str, object] = {
        "name": "renamed",
        "field_type": "string",
        "required": False,
        "description": "",
        "ontology_term": "",
        "ontologies": "",
        "codename": "",
        "items": "",
        "parent_ref": "",
        "pattern": "",
        "min_length": "",
        "max_length": "",
        "minimum": "",
        "maximum": "",
        "min_items": "",
        "max_items": "",
        "enum_values": "",
        "unique_within": "",
        "reference": "",
        "isa_tag": "",
        "within": "",
        "reference_scope": "",
    }
    values.update(overrides)
    return values


class TestMalformedInputIsAFormErrorNotA500:
    """Client-controlled route input must never reach the database or the enum
    parser as a 500 that also leaves the cached draft half-mutated."""

    async def test_an_unknown_field_type_is_a_form_error(self, session: AsyncSession) -> None:
        draft, tenant, owner = await _owned_draft(session, _cross_referencing_spec())
        ctx = await _context(session, draft, tenant, owner)
        endpoint = _endpoint(register_field_routes, "/entity/{entity_name}/field/{idx}", "PUT")
        response = await endpoint(
            request=_request("PUT"),
            entity_name="Study",
            idx=0,
            ctx=ctx,
            session=session,
            **_field_form(field_type="not-a-type"),
        )
        assert response.status_code == 200
        assert ctx.spec.entities["Study"].fields[0].name == "samples", "the field is untouched"
        assert ctx.spec.entities["Study"].fields[0].type is FieldType.LIST

    async def test_a_rename_error_does_not_leak_the_new_description(
        self, session: AsyncSession
    ) -> None:
        """update_entity wrote description/ontology_term before validating the
        rename, so a rejected rename still mutated the cached entity."""
        draft, tenant, owner = await _owned_draft(session, _cross_referencing_spec())
        ctx = await _context(session, draft, tenant, owner)
        endpoint = _endpoint(register_entity_routes, "/entity/{name}", "PUT")
        response = await endpoint(
            request=_request("PUT"),
            name="Study",
            ctx=ctx,
            session=session,
            new_name="Sample",  # already exists -> rejected
            description="leaked",
            ontology_term="",
            seek_role="",
            seek_template="",
            seek_extended_metadata="",
        )
        assert response.status_code == 200
        assert ctx.spec.entities["Study"].description == "study", "description must not change"


class TestAMalformedIdIsNotFound:
    """A UUID column queried with a non-UUID path value raises a DBAPIError 500
    on Postgres; the address is simply wrong, so it is a 404."""

    async def test_a_non_uuid_draft_id_is_404(self, session: AsyncSession) -> None:
        from fastapi import HTTPException

        from metaseed_hub.ui.spec_builder.access import require_draft_access

        with pytest.raises(HTTPException) as exc:
            await require_draft_access(session, "not-a-uuid", "also-not")
        assert exc.value.status_code == 404


async def test_an_unknown_field_type_on_add_is_a_form_error(session: AsyncSession) -> None:
    """The update route parsed the type before touching the field; the add
    route built ``FieldType(field_type)`` straight from the form, a 500."""
    draft, tenant, owner = await _owned_draft(session, _cross_referencing_spec())
    ctx = await _context(session, draft, tenant, owner)
    endpoint = _endpoint(register_field_routes, "/entity/{entity_name}/field", "POST")
    before = len(ctx.spec.entities["Study"].fields)

    response = await endpoint(
        request=_request("POST"),
        entity_name="Study",
        ctx=ctx,
        session=session,
        name="brand_new",
        field_type="not-a-type",
    )

    assert response.status_code == 200
    assert b"not-a-type" in response.body, "the form names the type it does not know"
    assert len(ctx.spec.entities["Study"].fields) == before, "nothing was added"


class TestEntityRenameRewritesEverything:
    """The web rename was a hand-written copy of ``SpecBuilder.rename_entity``
    that had drifted: it moved the entity to the end of the mapping (changing
    the serialized order) and left a rule's ``reference`` naming the old
    entity, so the same draft renamed through the web editor and through MCP
    ended up with different content."""

    @pytest.fixture
    async def renamed(self, session: AsyncSession) -> DraftContext:
        draft, tenant, owner = await _owned_draft(session, _cross_referencing_spec())
        ctx = await _context(session, draft, tenant, owner)
        endpoint = _endpoint(register_entity_routes, "/entity/{name}", "PUT")
        response = await endpoint(
            request=_request("PUT"),
            name="Study",
            ctx=ctx,
            session=session,
            new_name="Trial",
            description="study",
            ontology_term="",
            seek_role="",
            seek_template="",
            seek_extended_metadata="",
        )
        assert response.status_code == 200
        return ctx

    async def test_rule_references_follow_the_rename(self, renamed: DraftContext) -> None:
        rules = {r.name: r for r in renamed.spec.validation_rules}
        assert rules["both"].applies_to == ["Sample", "Trial"]
        assert rules["sample_exists"].applies_to == "Trial"

    async def test_a_rule_reference_to_the_renamed_entity_is_rewritten(
        self, session: AsyncSession
    ) -> None:
        draft, tenant, owner = await _owned_draft(session, _cross_referencing_spec())
        ctx = await _context(session, draft, tenant, owner)
        endpoint = _endpoint(register_entity_routes, "/entity/{name}", "PUT")
        await endpoint(
            request=_request("PUT"),
            name="Sample",
            ctx=ctx,
            session=session,
            new_name="Specimen",
            description="sample",
            ontology_term="",
            seek_role="",
            seek_template="",
            seek_extended_metadata="",
        )
        rules = {r.name: r for r in ctx.spec.validation_rules}
        assert rules["sample_exists"].reference == "Specimen.id"
        fields = {f.name: f for f in ctx.spec.entities["Study"].fields}
        assert fields["sample_ref"].reference == "Specimen.id"

    async def test_the_entity_keeps_its_position(self, renamed: DraftContext) -> None:
        assert list(renamed.spec.entities) == ["Trial", "Sample"]
        assert renamed.spec.root_entity == "Trial"


async def test_an_added_field_reaches_the_diagram(session: AsyncSession) -> None:
    """The ERD reads the entity's fields from the editor the add returns
    (spec-builder-core.js syncEntityFromEditor); without that block the diagram
    kept the old fields until a reload (261126)."""
    import json
    import re

    draft, tenant, owner = await _owned_draft(session, _cross_referencing_spec())
    ctx = await _context(session, draft, tenant, owner)
    endpoint = _endpoint(register_field_routes, "/entity/{entity_name}/field", "POST")

    response = await endpoint(
        request=_request("POST"),
        entity_name="Study",
        ctx=ctx,
        session=session,
        name="brand_new",
        field_type="string",
    )

    block = re.search(
        rb'<script type="application/json" data-entity-fields="Study">(.*?)</script>',
        response.body,
        re.S,
    )
    assert block, "the editor carries no field data for the diagram"
    fields = json.loads(block.group(1))
    assert {"name": "brand_new", "type": "string"} | {
        k: fields[-1][k] for k in ("required", "items", "reference")
    } == fields[-1]


class TestTheFieldFormCancelsBackToItsDraft:
    """The field form is metaseed's template; its Cancel goes back to this draft.

    metaseed took the per-entity ``entity_url`` out of the template for one
    ``editor_url`` (metaseed #857). A hub that passed only ``entity_url`` then
    rendered Cancel as ``/entity/<name>``, outside the hub and the draft.
    """

    async def test_cancel_targets_the_draft_s_entity(self, session: AsyncSession) -> None:
        from jinja2 import ChoiceLoader, FileSystemLoader
        from metaseed.ui_assets import TEMPLATES_DIR as METASEED_TEMPLATES_DIR

        templates = Jinja2Templates(directory="src/metaseed_hub/ui/templates")
        templates.env.loader = ChoiceLoader(
            [
                FileSystemLoader("src/metaseed_hub/ui/templates"),
                FileSystemLoader(str(METASEED_TEMPLATES_DIR)),
            ]
        )
        router = APIRouter()
        register_field_routes(router, templates)
        endpoint = next(
            route.endpoint  # type: ignore[attr-defined]
            for route in router.routes
            if route.path.endswith("/entity/{entity_name}/field/{idx}")  # type: ignore[attr-defined]
            and "GET" in route.methods  # type: ignore[attr-defined]
        )
        draft, tenant, owner = await _owned_draft(session, _cross_referencing_spec())
        ctx = await _context(session, draft, tenant, owner)

        response = await endpoint(request=_request("GET"), entity_name="Study", idx=0, ctx=ctx)

        assert f'hx-get="/hub/spec-builder/{draft.id}/entity/Study"' in response.body.decode()
