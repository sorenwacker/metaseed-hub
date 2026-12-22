"""The draft editor is metaseed's, mounted on the draft table (#395).

The hub had its own entity, field, rule and profile-metadata routes and
partials, copied from metaseed and drifted from it. It now mounts
``metaseed.web.spec_editor`` at ``/spec-builder/{draft_id}`` with
``DraftTableStore``. The gate fails when an editing route comes back in the
hub (``test_no_forked_templates.py`` holds the partials); the requests below
go through the hub's own app, so they check the store, the role gate and what
reaches the draft row.
"""

from __future__ import annotations

from typing import Any

from fastapi.routing import APIRoute
from metaseed.session.spec_builder import SpecBuilderState
from metaseed.specs.schema import EntityDefSpec, ProfileSpec
from metaseed.web.spec_editor import create_spec_editor_router
from sqlalchemy.ext.asyncio import AsyncSession

from metaseed_hub.models import Role, SpecDraftMember
from metaseed_hub.ui.spec_builder.routes import create_spec_builder_router
from metaseed_hub.ui.spec_builder.state import state_from_stored, stored_state
from metaseed_hub.ui.spec_builder.store import DraftTableStore
from tests.conftest import app_templates
from tests.factories import make_spec_draft
from tests.signed_in import account, signed_in, stored_spec_data

_DRAFT = "/spec-builder/{draft_id}"


def _routes(router: Any) -> set[tuple[str, str]]:
    return {
        (route.path, method)
        for route in router.routes
        if isinstance(route, APIRoute)
        for method in route.methods
    }


def test_the_hub_registers_no_route_the_library_editor_serves() -> None:
    library = _routes(create_spec_editor_router(app_templates(), DraftTableStore(), prefix=_DRAFT))
    hub_router = create_spec_builder_router(app_templates())
    hub_own = {
        (route.path, method)
        for route in hub_router.routes
        if isinstance(route, APIRoute) and route.endpoint.__module__.startswith("metaseed_hub")
        for method in route.methods
    }

    assert sorted(hub_own & library) == []


def test_the_library_editor_is_mounted_under_the_draft() -> None:
    library = _routes(create_spec_editor_router(app_templates(), DraftTableStore(), prefix=_DRAFT))

    assert library <= _routes(create_spec_builder_router(app_templates()))


def _spec() -> ProfileSpec:
    return ProfileSpec(
        name="test-draft",
        version="0.1",
        root_entity="Study",
        entities={"Study": EntityDefSpec(description="root", fields=[])},
    )


async def _shared_draft(session: AsyncSession) -> tuple[str, str, str]:
    """A draft, its owner's sub and a viewer's sub."""
    owner_sub, owner, tenant = await account(session, "owner")
    viewer_sub, viewer, _tenant = await account(session, "viewer")
    draft = make_spec_draft(
        tenant=tenant,
        user=owner,
        name="test-draft",
        spec_data=stored_state(SpecBuilderState(spec=_spec())),
    )
    session.add(draft)
    await session.flush()
    session.add(SpecDraftMember(spec_draft_id=draft.id, user_id=viewer.id, role=Role.VIEWER))
    await session.commit()
    return draft.id, owner_sub, viewer_sub


async def test_an_editor_s_entity_reaches_the_draft_row(session: AsyncSession, app_db) -> None:
    draft_id, owner, _viewer = await _shared_draft(session)

    with signed_in(owner) as client:
        response = client.post(f"/hub/spec-builder/{draft_id}/entity", data={"name": "Sample"})

    assert response.status_code == 200
    assert "Sample" in (await stored_spec_data(session, draft_id))["spec"]["entities"]


async def test_a_viewer_reads_and_changes_nothing(session: AsyncSession, app_db) -> None:
    draft_id, _owner, viewer = await _shared_draft(session)
    before = await stored_spec_data(session, draft_id)

    with signed_in(viewer) as client:
        read = client.get(f"/hub/spec-builder/{draft_id}/entity/Study")
        refused = client.post(f"/hub/spec-builder/{draft_id}/entity", data={"name": "Sample"})

    assert read.status_code == 200
    assert refused.status_code == 403
    assert await stored_spec_data(session, draft_id) == before


async def test_notes_are_kept_with_the_draft(session: AsyncSession, app_db) -> None:
    draft_id, owner, _viewer = await _shared_draft(session)

    with signed_in(owner) as client:
        client.post(f"/hub/spec-builder/{draft_id}/notes", data={"notes": "Test notes"})
        panel = client.get(f"/hub/spec-builder/{draft_id}/notes")

    assert state_from_stored(await stored_spec_data(session, draft_id)).notes == "Test notes"
    assert "Test notes" in panel.text


async def test_a_name_outside_lowercase_hyphen_form_is_refused(
    session: AsyncSession, app_db
) -> None:
    draft_id, owner, _viewer = await _shared_draft(session)

    with signed_in(owner) as client:
        client.post(
            f"/hub/spec-builder/{draft_id}/profile-metadata",
            data={"name": "Test Draft", "version": "0.1", "root_entity": "Study"},
        )

    assert (await stored_spec_data(session, draft_id))["spec"]["name"] == "test-draft"


async def test_the_page_offers_the_notes(session: AsyncSession, app_db) -> None:
    draft_id, owner, _viewer = await _shared_draft(session)

    with signed_in(owner) as client:
        page = client.get(f"/hub/spec-builder/{draft_id}")

    assert page.status_code == 200
    assert f'hx-get="/hub/spec-builder/{draft_id}/notes"' in page.text


def test_a_stored_state_keeps_its_notes_and_template() -> None:
    state = state_from_stored(
        {"spec": _spec().model_dump(mode="json"), "template_source": ["miappe", "1.1"]}
    )
    state.notes = "Test notes"

    again = state_from_stored(stored_state(state))

    assert again.notes == "Test notes"
    assert again.template_source == ("miappe", "1.1")
    assert again.spec == state.spec


def test_the_page_asks_metaseed_for_the_editor_s_address() -> None:
    """The page that hosts the editor gives its partials the address metaseed's
    router posts them to; worked out in the hub, the two could differ."""
    from pathlib import Path

    src = Path(__file__).resolve().parent.parent / "src" / "metaseed_hub"
    offenders = [
        f"{path.relative_to(src)}:{number}"
        for path in sorted(src.rglob("*.py"))
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1)
        if '"editor_url":' in line and "editor_url(" not in line
    ]

    assert offenders == [], "use metaseed.web.spec_editor.editor_url: " + ", ".join(offenders)


#: Elements only the editor's frame holds: its panels, its dialogs and its core
#: script. A hub template with one of them is a copy of metaseed's frame.
_FRAME_MARKS = (
    'id="profile-metadata-panel"',
    'id="validation-rules-panel"',
    'id="notes-panel-content"',
    'id="add-entity-modal"',
    'id="validation-rule-modal"',
    "spec-builder-core.js",
)


def test_no_hub_template_holds_the_editor_frame() -> None:
    """The draft page fills metaseed's frame (metaseed ADR 012, #426).

    The page was a copy of the frame, and the copy's script left out the
    editor functions the entity panel calls, so Apply and Delete Entity saved
    nothing (#429).
    """
    from pathlib import Path

    from metaseed_hub.ui.app import TEMPLATES_DIR

    copies = [
        f"{path.relative_to(TEMPLATES_DIR)}: {mark}"
        for path in sorted(Path(TEMPLATES_DIR).rglob("*.html"))
        for mark in _FRAME_MARKS
        if mark in path.read_text(encoding="utf-8")
    ]

    assert copies == [], "call metaseed's editor_frame and editor_scripts: " + ", ".join(copies)
