"""What the hub stores as a specification must load again (metaseed #540).

The spec-builder routes change a ``ProfileSpec`` in place, and Pydantic runs a
model's validators when the model is built, not when an attribute is assigned.
The field editor could therefore turn a field into a ``list`` with a pattern
and no item type, a shape metaseed refuses since 0.69.0, and store it: every
later read of the draft failed, the editor and the datasets built on it alike.
"""

from __future__ import annotations

import ast
from pathlib import Path
from typing import Any

import pytest
from metaseed.specs.schema import Constraints, EntityDefSpec, FieldSpec, FieldType, ProfileSpec
from sqlalchemy.ext.asyncio import AsyncSession

from metaseed_hub.models import SpecDraft, Tenant, User
from metaseed_hub.ui.spec_builder.access import load_state_for_draft, save_state_to_draft
from metaseed_hub.ui.spec_builder.cache import state_cache
from metaseed_hub.ui.spec_builder.routes.field_routes import register_field_routes
from metaseed_hub.ui.spec_builder.state import (
    SpecBuilderState,
    SpecNotSavedError,
    dict_to_spec,
    handle_spec_not_saved,
)
from tests.factories import make_spec_draft, make_tenant, make_user
from tests.test_spec_builder_field_markers import _context, _endpoint, _field_form, _request

SRC = Path(__file__).resolve().parents[1] / "src" / "metaseed_hub"
STATE_MODULE = SRC / "ui" / "spec_builder" / "state.py"


def _spec() -> ProfileSpec:
    return ProfileSpec(
        name="demo",
        version="0.1",
        root_entity="Agent",
        entities={
            "Agent": EntityDefSpec(
                description="agent",
                fields=[FieldSpec(name="agent_type", type=FieldType.STRING)],
            )
        },
    )


async def _draft(session: AsyncSession) -> tuple[SpecDraft, Tenant, User]:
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
        spec_data=SpecBuilderState(spec=_spec()).to_dict(),
    )
    session.add(draft)
    await session.commit()
    state_cache.pop(draft.id)
    return draft, tenant, owner


def _stored_field(draft: SpecDraft) -> dict[str, Any]:
    field: dict[str, Any] = draft.spec_data["spec"]["entities"]["Agent"]["fields"][0]
    return field


async def _post_field(
    session: AsyncSession, draft: SpecDraft, tenant: Tenant, owner: User, **form: Any
) -> str:
    ctx = await _context(session, draft, tenant, owner)
    update = _endpoint(register_field_routes, "/field/{idx}", "PUT")
    response = await update(
        request=_request("PUT"),
        entity_name="Agent",
        idx=0,
        ctx=ctx,
        session=session,
        **_field_form(name="agent_type", **form),
    )
    body: str = response.body.decode()
    return body


class TestTheFieldEditor:
    """The path the refused production draft was stored through."""

    async def test_a_pattern_on_a_list_without_items_is_not_stored(
        self, session: AsyncSession
    ) -> None:
        draft, tenant, owner = await _draft(session)

        body = await _post_field(
            session, draft, tenant, owner, field_type="list", pattern="^[a-z]+$"
        )

        await session.refresh(draft)
        assert _stored_field(draft)["type"] == "string", "the draft keeps what it had"
        dict_to_spec(draft.spec_data["spec"])
        assert "Agent.agent_type" in body
        assert "a pattern applies to each item of a list of strings" in body

    async def test_the_next_read_sees_the_stored_draft_not_the_refused_edit(
        self, session: AsyncSession
    ) -> None:
        draft, tenant, owner = await _draft(session)

        await _post_field(session, draft, tenant, owner, field_type="list", pattern="^[a-z]+$")

        builder, _row = await load_state_for_draft(session, draft.id, owner.id)
        assert builder.spec is not None
        assert builder.spec.entities["Agent"].fields[0].type == FieldType.STRING

    async def test_the_list_is_stored_once_its_items_are_strings(
        self, session: AsyncSession
    ) -> None:
        draft, tenant, owner = await _draft(session)

        await _post_field(
            session,
            draft,
            tenant,
            owner,
            field_type="list",
            items="string",
            pattern="^[a-z]+$",
        )

        await session.refresh(draft)
        stored = _stored_field(draft)
        assert (stored["type"], stored["items"]) == ("list", "string")
        assert stored["constraints"]["pattern"] == "^[a-z]+$"


class TestTheSavePath:
    """Every draft save, whichever route changed the state."""

    async def test_a_state_that_would_not_load_is_refused_and_the_row_kept(
        self, session: AsyncSession
    ) -> None:
        draft, _tenant, owner = await _draft(session)
        builder, row = await load_state_for_draft(session, draft.id, owner.id)
        assert builder.spec is not None
        field = builder.spec.entities["Agent"].fields[0]
        field.type = FieldType.LIST
        field.constraints = Constraints(pattern="^[a-z]+$")

        with pytest.raises(SpecNotSavedError) as refused:
            await save_state_to_draft(session, builder, row)

        assert any("Agent.agent_type" in p for p in refused.value.problems)
        assert draft.id not in state_cache, "the changed copy is not served again"
        await session.refresh(draft)
        assert _stored_field(draft)["type"] == "string"


def test_the_refusal_names_the_problem_where_the_editor_shows_notifications() -> None:
    from starlette.requests import Request

    request = Request(
        {
            "type": "http",
            "method": "POST",
            "path": "/",
            "headers": [(b"hx-request", b"true")],
        }
    )

    response = handle_spec_not_saved(request, SpecNotSavedError(["Agent.x: <bad>"]))

    body = response.body.decode()
    assert "Agent.x: &lt;bad&gt;" in body
    assert "not saved" in body.lower()
    assert response.headers["HX-Retarget"] == "#notification-container"


def test_outside_htmx_the_refusal_is_an_error_status() -> None:
    from starlette.requests import Request

    request = Request({"type": "http", "method": "POST", "path": "/", "headers": []})

    response = handle_spec_not_saved(request, SpecNotSavedError(["Agent.x: bad"]))

    assert response.status_code == 422


# --- gate -------------------------------------------------------------------


def _unchecked_stores_in(source: str) -> list[int]:
    """Lines of ``source`` that store a state's ``to_dict()`` as ``spec_data``."""
    found = []
    for node in ast.walk(ast.parse(source)):
        values: list[ast.expr] = []
        if isinstance(node, ast.keyword) and node.arg == "spec_data":
            values.append(node.value)
        if isinstance(node, ast.Assign) and any(
            (isinstance(t, ast.Attribute) and t.attr == "spec_data")
            or (isinstance(t, ast.Name) and t.id == "spec_data")
            for t in node.targets
        ):
            values.append(node.value)
        for value in values:
            if (
                isinstance(value, ast.Call)
                and isinstance(value.func, ast.Attribute)
                and value.func.attr == "to_dict"
            ):
                found.append(value.lineno)
    return sorted(found)


def test_the_gate_sees_each_way_of_storing() -> None:
    source = (
        "row = Spec(spec_data=state.to_dict())\n"
        "draft.spec_data = state.to_dict()\n"
        "spec_data = builder.to_dict()\n"
        "row = Spec(spec_data=checked_spec_data(state))\n"
    )
    assert _unchecked_stores_in(source) == [1, 2, 3]


def test_every_stored_spec_goes_through_the_check() -> None:
    offenders = [
        f"{path.relative_to(SRC)}:{line}"
        for path in SRC.rglob("*.py")
        if path != STATE_MODULE
        for line in _unchecked_stores_in(path.read_text(encoding="utf-8"))
    ]
    assert not offenders, "store checked_spec_data(state), not state.to_dict():\n" + "\n".join(
        offenders
    )
