"""Publishing a dataset and reading its releases in the browser.

See docs/datasets/publishing.md.
"""

from __future__ import annotations

from html import escape
from typing import Annotated, Any

from fastapi import APIRouter, Form, HTTPException, Request
from fastapi.responses import HTMLResponse
from starlette.responses import Response

from metaseed_hub.access import require_dataset_owner
from metaseed_hub.audience import EVERYONE
from metaseed_hub.collaborations import collaborations_of
from metaseed_hub.dataset_origin import license_of
from metaseed_hub.models import Dataset, DatasetRelease
from metaseed_hub.releases import (
    PublicationRefusedError,
    audience_size,
    change_audience,
    citation,
    may_manage,
    publish,
    release_for_viewer,
    release_origin,
    short_hash,
    unpublish,
    visible_releases,
)
from metaseed_hub.repositories.datasets import DuplicateDatasetNameError, create_dataset
from metaseed_hub.sharing import account_owner
from metaseed_hub.ui.dependencies import CurrentUser, DbSession, ensure_tenant_and_user
from metaseed_hub.ui.render import render_template
from metaseed_hub.ui.security import csrf_error_response, validate_csrf_or_error

router = APIRouter(tags=["releases"])

#: Where a dataset that names no license of its own starts the choice.
DEFAULT_LICENSE = "CC-BY-4.0"


async def publish_dialog_context(
    session: DbSession, dataset: Dataset, user_id: str, display_name: str, card_license: str | None
) -> dict[str, Any]:
    """What the Publish dialog offers an owner of ``dataset``.

    Args:
        session: Database session.
        dataset: The dataset to publish.
        user_id: The owner opening the dialog.
        display_name: Their name, the first creator offered.
        card_license: The license the dataset's own data names, if any.
    """
    audiences = [
        {
            "urn": c.urn,
            "label": f"{c.name}: {await audience_size(session, c.urn)} members",
        }
        for c in await collaborations_of(session, user_id)
    ]
    return {
        "audiences": audiences,
        "everyone_label": f"Everyone: {await audience_size(session, EVERYONE)} users",
        "fixed_license": license_of(dataset.origin),
        "default_license": card_license or DEFAULT_LICENSE,
        "publisher_name": display_name,
    }


@router.post("/datasets/{dataset_id}/publish", response_class=HTMLResponse)
async def publish_dataset(
    request: Request,
    dataset_id: str,
    session: DbSession,
    user: CurrentUser,
    audience_urn: Annotated[str, Form()] = "",
    creator_name: Annotated[list[str] | None, Form()] = None,
    creator_orcid: Annotated[list[str] | None, Form()] = None,
    license_choice: Annotated[str, Form()] = "",
    release_note: Annotated[str, Form()] = "",
    personal_data_checked: Annotated[str | None, Form()] = None,
) -> Response:
    """Publish what the dataset holds now as its next release."""
    try:
        validate_csrf_or_error(request)
    except Exception:
        return csrf_error_response()
    dataset = await require_dataset_owner(dataset_id, session, user)
    _tenant, db_user = await ensure_tenant_and_user(session, user)

    names = creator_name or []
    orcids = (creator_orcid or []) + [""] * len(names)
    try:
        release = await publish(
            session,
            dataset,
            actor_id=db_user.id,
            audience_urn=audience_urn,
            creators=[{"name": n, "orcid": o} for n, o in zip(names, orcids, strict=False)],
            license_choice=license_choice,
            note=release_note,
            personal_data_checked=personal_data_checked is not None,
        )
    except PublicationRefusedError as refused:
        await session.rollback()
        message = escape(str(refused))
        return HTMLResponse(
            f"<div class='notification error' data-testid='publish-refused'>{message}</div>",
            status_code=400,
        )
    await session.commit()
    response = HTMLResponse(status_code=200)
    response.headers["HX-Redirect"] = f"/hub/releases/{release.id}"
    return response


def _shown_value(value: Any) -> str | None:
    """A field value as the read-only page shows it, or None to leave it out."""
    if value is None or value == "" or value == [] or value == {}:
        return None
    if isinstance(value, list):
        if all(not isinstance(v, dict | list) for v in value):
            return ", ".join(str(v) for v in value)
        return None  # nested entities, shown as children
    if isinstance(value, dict):
        return None
    return str(value)


def release_entities(nodes: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The release's stored tree as the read-only page lists it."""
    return [
        {
            "entity_type": node.get("entity_type"),
            "label": node.get("label") or node.get("entity_type"),
            "fields": [
                (name, shown)
                for name, value in (node.get("data") or {}).items()
                if (shown := _shown_value(value)) is not None
            ],
            "children": release_entities(node.get("children") or []),
        }
        for node in nodes
    ]


@router.get("/releases/{release_id}", response_class=HTMLResponse)
async def release_page(
    request: Request, release_id: str, session: DbSession, user: CurrentUser
) -> Response:
    """A release, read-only, for the people in its audience."""
    _tenant, db_user = await ensure_tenant_and_user(session, user)
    release = await release_for_viewer(session, release_id, db_user.id)
    if release is None:
        raise HTTPException(status_code=404, detail="No such release")
    await session.refresh(release, ["created_by", "withdrawn_by"])
    manages = release.withdrawn_at is None and await may_manage(session, release, db_user.id)
    return render_template(
        request,
        "release.html",
        {
            "user": user,
            "nav_active": "home",
            "release": release,
            "manages": manages,
            "audiences": await collaborations_of(session, db_user.id) if manages else [],
            "citation": citation(release),
            "short_hash": short_hash(release),
            "release_link": str(request.url),
            "account_owner": await account_owner(session, release.tenant_id),
            "entities": release_entities((release.data or {}).get("tree") or []),
        },
    )


async def published_groups(session: DbSession, user_id: str) -> list[dict[str, Any]]:
    """The releases ``user_id`` can see, one group per dataset, latest release first."""
    groups: dict[str, list[DatasetRelease]] = {}
    for release in await visible_releases(session, user_id):
        groups.setdefault(release.dataset_id, []).append(release)
    return [{"latest": rs[0], "earlier": rs[1:]} for rs in groups.values()]


def _refusal(message: str) -> HTMLResponse:
    return HTMLResponse(
        f"<div class='notification error' data-testid='release-refused'>{escape(message)}</div>",
        status_code=400,
    )


def _redirect(url: str) -> HTMLResponse:
    response = HTMLResponse(status_code=200)
    response.headers["HX-Redirect"] = url
    return response


async def _managed_release(session: DbSession, release_id: str, user_id: str) -> DatasetRelease:
    """The live release ``user_id`` may manage; 404 or 403 otherwise."""
    release = await release_for_viewer(session, release_id, user_id)
    if release is None or release.withdrawn_at is not None:
        raise HTTPException(status_code=404, detail="No such release")
    if not await may_manage(session, release, user_id):
        raise HTTPException(status_code=403, detail="Only its author and the dataset's owners")
    return release


@router.post("/releases/{release_id}/copy", response_class=HTMLResponse)
async def copy_release(
    request: Request,
    release_id: str,
    session: DbSession,
    user: CurrentUser,
    name: Annotated[str, Form()],
) -> Response:
    """Create a dataset in the caller's account from a release."""
    from metaseed_hub.ui.helpers.dataset_state import (
        load_payload_for_write,
        lock_dataset_for_write,
        save_dataset_state,
    )

    try:
        validate_csrf_or_error(request)
    except Exception:
        return csrf_error_response()
    tenant, db_user = await ensure_tenant_and_user(session, user)
    release = await release_for_viewer(session, release_id, db_user.id)
    if release is None or release.withdrawn_at is not None:
        raise HTTPException(status_code=404, detail="No such release")
    source = await session.get(Dataset, release.dataset_id)
    try:
        dataset = await create_dataset(
            session,
            tenant_id=tenant.id,
            name=name.strip(),
            profile=release.profile,
            version=release.version,
            creator_id=db_user.id,
            spec_id=source.spec_id if source is not None else None,
            origin=release_origin(release),
        )
    except DuplicateDatasetNameError:
        return _refusal("You already have a dataset with that name. Choose another name.")
    await lock_dataset_for_write(session, dataset)
    state = await load_payload_for_write(dataset, release.data, session)
    await save_dataset_state(session, dataset, state, user)
    await session.commit()
    return _redirect(f"/hub/datasets/{dataset.id}")


@router.post("/releases/{release_id}/audience", response_class=HTMLResponse)
async def change_release_audience(
    request: Request,
    release_id: str,
    session: DbSession,
    user: CurrentUser,
    audience_urn: Annotated[str, Form()] = "",
    personal_data_checked: Annotated[str | None, Form()] = None,
) -> Response:
    """Widen or narrow who sees a release."""
    try:
        validate_csrf_or_error(request)
    except Exception:
        return csrf_error_response()
    _tenant, db_user = await ensure_tenant_and_user(session, user)
    release = await _managed_release(session, release_id, db_user.id)
    try:
        await change_audience(
            session,
            release,
            actor_id=db_user.id,
            audience_urn=audience_urn,
            personal_data_checked=personal_data_checked is not None,
        )
    except PublicationRefusedError as refused:
        await session.rollback()
        return _refusal(str(refused))
    await session.commit()
    return _redirect(f"/hub/releases/{release.id}")


@router.post("/releases/{release_id}/unpublish", response_class=HTMLResponse)
async def unpublish_release(
    request: Request,
    release_id: str,
    session: DbSession,
    user: CurrentUser,
    reason: Annotated[str, Form()] = "",
) -> Response:
    """Withdraw a release; its page then says when, by whom and why."""
    try:
        validate_csrf_or_error(request)
    except Exception:
        return csrf_error_response()
    _tenant, db_user = await ensure_tenant_and_user(session, user)
    release = await _managed_release(session, release_id, db_user.id)
    try:
        await unpublish(session, release, actor_id=db_user.id, reason=reason)
    except PublicationRefusedError as refused:
        await session.rollback()
        return _refusal(str(refused))
    await session.commit()
    return _redirect(f"/hub/releases/{release.id}")
