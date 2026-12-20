"""What the hub stores as a specification must load again (metaseed #540).

The spec-builder routes changed a ``ProfileSpec`` in place, and Pydantic runs a
model's validators when the model is built, not when an attribute is assigned.
The field editor could therefore turn a field into a ``list`` with a pattern
and no item type, a shape metaseed refuses since 0.69.0, and store it: every
later read of the draft failed, the editor and the datasets built on it alike.
The editor is metaseed's now (#395); its edits still reach the row only through
``save_state_to_draft``, which refuses what would not load.
"""

from __future__ import annotations

import ast
from pathlib import Path
from typing import Any

import pytest
from metaseed.session.spec_builder import SpecBuilderState
from metaseed.specs.schema import Constraints, EntityDefSpec, FieldSpec, FieldType, ProfileSpec
from sqlalchemy.ext.asyncio import AsyncSession

from metaseed_hub.models import SpecDraft
from metaseed_hub.ui.spec_builder.access import load_state_for_draft, save_state_to_draft
from metaseed_hub.ui.spec_builder.cache import state_cache
from metaseed_hub.ui.spec_builder.state import (
    SpecNotSavedError,
    dict_to_spec,
    handle_spec_not_saved,
    stored_state,
)
from tests.factories import make_spec_draft
from tests.signed_in import account, signed_in, stored_spec_data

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


async def _draft(session: AsyncSession) -> tuple[SpecDraft, str, str]:
    """A draft of ``_spec()``, the sub its owner signs in as, and the owner's id."""
    sub, owner, tenant = await account(session, "owner")
    draft = make_spec_draft(
        tenant=tenant,
        user=owner,
        name="demo",
        spec_data=stored_state(SpecBuilderState(spec=_spec())),
    )
    session.add(draft)
    await session.commit()
    state_cache.pop(draft.id)
    return draft, sub, owner.id


def _put_field(draft: SpecDraft, sub: str, **form: str) -> str:
    """The editor's answer to a change of the draft's one field."""
    with signed_in(sub) as client:
        response = client.put(
            f"/hub/spec-builder/{draft.id}/entity/Agent/field/0",
            data={"name": "agent_type", **form},
        )
    return response.text


def _stored_field(spec_data: dict[str, Any]) -> dict[str, Any]:
    field: dict[str, Any] = spec_data["spec"]["entities"]["Agent"]["fields"][0]
    return field


class TestTheFieldEditor:
    """The path the refused production draft was stored through."""

    async def test_a_pattern_on_a_list_without_items_is_not_stored(
        self, session: AsyncSession, app_db: None
    ) -> None:
        draft, sub, _owner = await _draft(session)

        body = _put_field(draft, sub, field_type="list", pattern="^[a-z]+$")

        stored = await stored_spec_data(session, draft.id)
        assert _stored_field(stored)["type"] == "string", "the draft keeps what it had"
        dict_to_spec(stored["spec"])
        assert "a pattern applies to each item of a list of strings" in body

    async def test_the_next_read_sees_the_stored_draft_not_the_refused_edit(
        self, session: AsyncSession, app_db: None
    ) -> None:
        draft, sub, owner_id = await _draft(session)
        draft_id = draft.id

        _put_field(draft, sub, field_type="list", pattern="^[a-z]+$")

        session.expire_all()
        builder, _row = await load_state_for_draft(session, draft_id, owner_id)
        assert builder.spec is not None
        assert builder.spec.entities["Agent"].fields[0].type == FieldType.STRING

    async def test_the_list_is_stored_once_its_items_are_strings(
        self, session: AsyncSession, app_db: None
    ) -> None:
        draft, sub, _owner = await _draft(session)

        _put_field(draft, sub, field_type="list", items="string", pattern="^[a-z]+$")

        stored = _stored_field(await stored_spec_data(session, draft.id))
        assert (stored["type"], stored["items"]) == ("list", "string")
        assert stored["constraints"]["pattern"] == "^[a-z]+$"


class TestTheSavePath:
    """Every draft save, whichever route changed the state."""

    async def test_a_state_that_would_not_load_is_refused_and_the_row_kept(
        self, session: AsyncSession
    ) -> None:
        draft, _sub, owner_id = await _draft(session)
        builder, row = await load_state_for_draft(session, draft.id, owner_id)
        assert builder.spec is not None
        field = builder.spec.entities["Agent"].fields[0]
        field.type = FieldType.LIST
        field.constraints = Constraints(pattern="^[a-z]+$")

        with pytest.raises(SpecNotSavedError) as refused:
            await save_state_to_draft(session, builder, row)

        assert any("Agent.agent_type" in p for p in refused.value.problems)
        assert draft.id not in state_cache, "the changed copy is not served again"
        assert _stored_field(await stored_spec_data(session, draft.id))["type"] == "string"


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
    """Lines of ``source`` that store ``stored_state(...)`` as ``spec_data`` unchecked."""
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
                and isinstance(value.func, ast.Name)
                and value.func.id == "stored_state"
            ):
                found.append(value.lineno)
    return sorted(found)


def test_the_gate_sees_each_way_of_storing() -> None:
    source = (
        "row = Spec(spec_data=stored_state(state))\n"
        "draft.spec_data = stored_state(state)\n"
        "spec_data = stored_state(builder)\n"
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
    assert not offenders, "store checked_spec_data(state), not stored_state(state):\n" + "\n".join(
        offenders
    )
