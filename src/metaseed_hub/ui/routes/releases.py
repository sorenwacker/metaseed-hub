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
    citation,
    publish,
    release_for_viewer,
    short_hash,
    visible_releases,
)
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
    await session.refresh(release, ["created_by"])
    return render_template(
        request,
        "release.html",
        {
            "user": user,
            "nav_active": "home",
            "release": release,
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
