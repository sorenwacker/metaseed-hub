"""Publishing a dataset and reading its releases in the browser.

See docs/datasets/publishing.md.
"""

from __future__ import annotations

from html import escape
from typing import Annotated, Any

from fastapi import APIRouter, Form, HTTPException, Request
from fastapi.responses import HTMLResponse
from metaseed.web.downloads import attachment_headers
from starlette.responses import Response

from metaseed_hub.access import require_dataset_owner
from metaseed_hub.audience import EVERYONE
from metaseed_hub.collaborations import collaborations_of
from metaseed_hub.dataset_origin import creators_of, license_of
from metaseed_hub.features import granted
from metaseed_hub.models import Dataset, DatasetRelease
from metaseed_hub.public_records import (
    has_public_record,
    record_fields,
    record_of,
    script_safe_json,
    serialized,
)
from metaseed_hub.releases import (
    PublicationRefusedError,
    audience_size,
    canonical_json,
    change_audience,
    citation,
    may_manage,
    newer_release,
    previous_release,
    publish,
    release_client,
    release_for_viewer,
    release_origin,
    short_hash,
    unpublish,
    visible_releases,
)
from metaseed_hub.repositories.datasets import DuplicateDatasetNameError, create_dataset
from metaseed_hub.sharing import account_owner
from metaseed_hub.ui.comment_threads import (
    Thread,
    add_comment,
    delete_comment,
    react_to_comment,
    thread_html,
)
from metaseed_hub.ui.dependencies import (
    AuthRequiredError,
    CurrentUser,
    DbSession,
    OptionalUser,
    ensure_tenant_and_user,
    login_url_for,
)
from metaseed_hub.ui.helpers.dataset_diff import detailed_diff
from metaseed_hub.ui.render import get_templates, render_template
from metaseed_hub.ui.security import csrf_error_response, validate_csrf_or_error
from metaseed_hub.ui.services.adapter_export import (
    adapter_export_options,
    adapter_zip,
    export_action,
    require_offered,
)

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
        display_name: Their name, the first curator offered.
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
        "fixed_creators": creators_of(dataset.origin),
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
    curator_name: Annotated[list[str] | None, Form()] = None,
    curator_orcid: Annotated[list[str] | None, Form()] = None,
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

    names = curator_name or []
    orcids = (curator_orcid or []) + [""] * len(names)
    try:
        release = await publish(
            session,
            dataset,
            actor_id=db_user.id,
            audience_urn=audience_urn,
            curators=[{"name": n, "orcid": o} for n, o in zip(names, orcids, strict=False)],
            license_choice=license_choice,
            note=release_note,
            personal_data_checked=personal_data_checked is not None,
        )
    except PublicationRefusedError as refused:
        await session.rollback()
        message = escape(str(refused))
        # Shown in the dialog's #publish-result: metaseed's notifications.js
        # swaps an HTML refusal where the answer would have gone (htmx alone
        # discards a 400). A notification would sit under the modal dialog.
        return HTMLResponse(
            f'<div class="alert alert-error" role="alert" data-testid="publish-refused">'
            f"{message}</div>",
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


def entity_counts(entities: list[dict[str, Any]]) -> list[tuple[str, int]]:
    """How many entities of each type a release holds, in order of first appearance."""
    counts: dict[str, int] = {}

    def walk(nodes: list[dict[str, Any]]) -> None:
        for node in nodes:
            kind = str(node.get("entity_type") or "Entity")
            counts[kind] = counts.get(kind, 0) + 1
            walk(node["children"])

    walk(entities)
    return list(counts.items())


#: The serializations of a public record, by media type: file extension.
RECORD_TYPES = {"text/turtle": "ttl", "application/ld+json": "jsonld"}


def _wanted_record(request: Request) -> str | None:
    """The record serialization the request asks for, if it asks for one."""
    accept = request.headers.get("accept", "")
    asked = [(accept.find(t), t) for t in RECORD_TYPES if t in accept]
    return min(asked)[1] if asked else None


def _link_for(request: Request) -> Any:
    return lambda release_id: str(request.url_for("release_page", release_id=release_id))


def _signposts(request: Request, release: DatasetRelease) -> str:
    """The ``Link`` header of every response for a release with a public record."""
    from metaseed.dcat import spdx_license_uri

    link = _link_for(request)(release.id)
    parts = [
        f'<{link}/record.{ext}>; rel="describedby"; type="{media}"'
        for media, ext in RECORD_TYPES.items()
    ]
    license_uri = spdx_license_uri(release.license)
    if license_uri:
        parts.append(f'<{license_uri}>; rel="license"')
    parts.append(f'<{link}>; rel="cite-as"')
    return ", ".join(parts)


async def _record_response(
    session: DbSession,
    request: Request,
    release: DatasetRelease,
    media_type: str,
    *,
    as_file: bool = False,
) -> Response:
    record = await record_of(session, release, _link_for(request))
    headers = {"Link": _signposts(request, release)}
    if as_file:
        name = f"{_stem(release)}.dcat.{RECORD_TYPES[media_type]}"
        headers.update(attachment_headers(name))
    return Response(serialized(record, media_type), media_type=media_type, headers=headers)


async def _release_at_link(session: DbSession, release_id: str, user: Any) -> DatasetRelease:
    """The release a request for its link may see.

    Signed in: a release in the caller's audience, else 404. Not signed in: a
    release with a public record; any other asks the visitor to sign in, like
    every page that needs it, so a link says nothing about a release it does
    not show.
    """
    if user is None:
        release = await session.get(DatasetRelease, release_id)
        if release is None or not has_public_record(release):
            raise AuthRequiredError()
        return release
    _tenant, db_user = await ensure_tenant_and_user(session, user)
    release = await release_for_viewer(session, release_id, db_user.id)
    if release is None:
        raise HTTPException(status_code=404, detail="No such release")
    return release


@router.get("/releases/{release_id}", response_class=HTMLResponse)
async def release_page(
    request: Request, release_id: str, session: DbSession, user: OptionalUser
) -> Response:
    """A release: its page for its audience, its public record for anyone.

    A release published to Everyone answers ``Accept: text/turtle`` and
    ``application/ld+json`` with its record, signed in or not, shows a visitor
    who is not signed in the record as a page, and signposts the record in a
    ``Link`` header. See docs/datasets/publishing.md, *Reading the record*.
    """
    release = await _release_at_link(session, release_id, user)
    public = has_public_record(release)
    wanted = _wanted_record(request)
    if wanted is not None:
        if not public:
            raise HTTPException(status_code=404, detail="This release has no public record.")
        return await _record_response(session, request, release, wanted)
    record_jsonld = (
        script_safe_json(
            serialized(await record_of(session, release, _link_for(request)), "application/ld+json")
        )
        if public
        else None
    )
    if user is None:
        response = render_template(
            request,
            "release_record.html",
            {
                "user": None,
                "release": release,
                "citation": citation(release),
                "short_hash": short_hash(release),
                "release_link": _release_url(request, release),
                "record_jsonld": record_jsonld,
                "description": (release.record or record_fields(release)).get("description"),
                "sign_in_url": login_url_for(request),
            },
        )
        response.headers["Link"] = _signposts(request, release)
        return response
    _tenant, db_user = await ensure_tenant_and_user(session, user)
    await session.refresh(release, ["created_by", "withdrawn_by"])
    manages = release.withdrawn_at is None and await may_manage(session, release, db_user.id)
    previous = await previous_release(session, release)
    live = release.withdrawn_at is None
    entities = release_entities((release.data or {}).get("tree") or [])
    counts = entity_counts(entities)
    response = render_template(
        request,
        "release.html",
        {
            "user": user,
            "nav_active": "home",
            "release": release,
            "manages": manages,
            "newer": await newer_release(session, release, db_user.id),
            "previous": previous,
            "changes": detailed_diff(previous.data, release.data) if previous and live else [],
            "export_options": adapter_export_options(release.profile, granted(request)),
            "audiences": await collaborations_of(session, db_user.id) if manages else [],
            "citation": citation(release),
            "short_hash": short_hash(release),
            "release_link": _release_url(request, release),
            "account_owner": await account_owner(session, release.tenant_id),
            "entities": entities,
            "entity_counts": counts,
            "entity_count": sum(n for _kind, n in counts),
            "record_jsonld": record_jsonld,
        },
    )
    if public:
        response.headers["Link"] = _signposts(request, release)
    return response


@router.get("/releases/{release_id}/record.{ext}")
async def release_record_file(
    request: Request, release_id: str, ext: str, session: DbSession, user: OptionalUser
) -> Response:
    """The public record as a file: ``record.ttl`` or ``record.jsonld``."""
    media = {e: m for m, e in RECORD_TYPES.items()}.get(ext)
    if media is None:
        raise HTTPException(status_code=404, detail="No such record format")
    release = await _release_at_link(session, release_id, user)
    if not has_public_record(release):
        raise HTTPException(status_code=404, detail="This release has no public record.")
    return await _record_response(session, request, release, media, as_file=True)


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


def _release_url(request: Request, release: DatasetRelease) -> str:
    return str(request.url_for("release_page", release_id=release.id))


async def _readable_release(session: DbSession, release_id: str, user: Any) -> DatasetRelease:
    """A live release the caller may read; 404 otherwise, also once withdrawn."""
    _tenant, db_user = await ensure_tenant_and_user(session, user)
    release = await release_for_viewer(session, release_id, db_user.id)
    if release is None or release.withdrawn_at is not None:
        raise HTTPException(status_code=404, detail="No such release")
    return release


def _stamp(request: Request, release: DatasetRelease) -> list[tuple[str, Any]]:
    """What every export of a release says about it."""
    return [
        ("Dataset", release.name),
        ("Release", release.release_number),
        ("Content hash", release.content_hash),
        ("License", release.license),
        ("Link", _release_url(request, release)),
    ]


def _stem(release: DatasetRelease) -> str:
    return f"{release.name or 'dataset'}-release-{release.release_number}"


@router.get("/releases/{release_id}/export/yaml")
async def release_export_yaml(
    request: Request, release_id: str, session: DbSession, user: CurrentUser
) -> Response:
    """The release as YAML, headed by a comment block naming the release."""
    from metaseed_hub.ui.services.export import export_to_yaml

    release = await _readable_release(session, release_id, user)
    header = "".join(f"# {label}: {value}\n" for label, value in _stamp(request, release))
    body = export_to_yaml(release_client(release))
    return Response(
        header + "\n" + body,
        media_type="application/yaml",
        headers=attachment_headers(f"{_stem(release)}.yaml"),
    )


@router.get("/releases/{release_id}/export")
async def release_export_workbook(
    request: Request, release_id: str, session: DbSession, user: CurrentUser
) -> Response:
    """The release as an Excel workbook whose first sheet names the release."""
    from io import BytesIO

    from fastapi.responses import StreamingResponse
    from metaseed.workbook.export import build_workbook_from_client

    release = await _readable_release(session, release_id, user)
    workbook = build_workbook_from_client(release_client(release))
    sheet = workbook.create_sheet("Release", 0)
    for row in _stamp(request, release):
        sheet.append(list(row))
    sheet.column_dimensions["A"].width = 16
    sheet.column_dimensions["B"].width = 90
    output = BytesIO()
    workbook.save(output)
    output.seek(0)
    return StreamingResponse(
        output,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers=attachment_headers(f"{_stem(release)}.xlsx"),
    )


@router.get("/releases/{release_id}/export/canonical.json")
async def release_export_canonical(
    release_id: str, session: DbSession, user: CurrentUser
) -> Response:
    """The exact bytes the content hash is computed over."""
    release = await _readable_release(session, release_id, user)
    return Response(
        canonical_json(release.data),
        media_type="application/json",
        headers=attachment_headers(f"{_stem(release)}.canonical.json"),
    )


@router.get("/releases/{release_id}/export/adapter/{fmt}")
async def release_export_adapter(
    request: Request, release_id: str, fmt: str, session: DbSession, user: CurrentUser
) -> Response:
    """The release through a metaseed integration adapter, exactly as the format prescribes."""
    action = export_action(request, fmt)
    release = await _readable_release(session, release_id, user)
    require_offered(action, fmt, release.profile)
    return adapter_zip(action, fmt, release_client(release), _stem(release))


@router.get("/releases/{release_id}/graph", response_class=HTMLResponse)
async def release_graph(
    request: Request, release_id: str, session: DbSession, user: CurrentUser
) -> Response:
    """The release's entities as a graph."""
    release = await _readable_release(session, release_id, user)
    return render_template(
        request,
        "graph.html",
        {
            "user": user,
            "nav_active": "home",
            "graph": {
                "title": f"{release.name}, release {release.release_number}",
                "badge": f"{release.profile} {release.version}",
                "back_url": f"/hub/releases/{release.id}",
                "back_label": "Back to Release",
                "data_url": f"/hub/releases/{release.id}/api/graph",
            },
        },
    )


@router.get("/releases/{release_id}/api/graph")
async def release_graph_data(release_id: str, session: DbSession, user: CurrentUser) -> Response:
    """The graph data of a release (JSON)."""
    from fastapi.responses import JSONResponse

    release = await _readable_release(session, release_id, user)
    return JSONResponse(content=release_client(release).to_graph())


async def _release_thread(session: DbSession, release_id: str, user: Any) -> tuple[Thread, str]:
    """The comment thread of a live release the caller may read, and their id."""
    from metaseed_hub.models import ThreadComment
    from metaseed_hub.notifications import release_comment_posted

    _tenant, db_user = await ensure_tenant_and_user(session, user)
    release = await release_for_viewer(session, release_id, db_user.id)
    if release is None or release.withdrawn_at is not None:
        raise HTTPException(status_code=404, detail="No such release")

    async def notify(session: Any, actor_id: str, parent_author_id: str | None) -> None:
        await release_comment_posted(
            session, release, actor_id=actor_id, parent_author_id=parent_author_id
        )

    thread = Thread(
        ThreadComment.dataset_release_id,
        release.id,
        f"/hub/releases/{release.id}",
        notify,
        get_templates(),
    )
    return thread, db_user.id


@router.get("/releases/{release_id}/comments", response_class=HTMLResponse)
async def release_comments(
    request: Request, release_id: str, session: DbSession, user: CurrentUser
) -> Response:
    """The release's comments."""
    thread, user_id = await _release_thread(session, release_id, user)
    return await thread_html(request, thread, session, user_id)


@router.post("/releases/{release_id}/comments", response_class=HTMLResponse)
async def add_release_comment(
    request: Request,
    release_id: str,
    session: DbSession,
    user: CurrentUser,
    content: Annotated[str, Form()],
    parent_id: Annotated[str | None, Form()] = None,
) -> Response:
    """Comment on a release, or reply to a comment on it."""
    try:
        validate_csrf_or_error(request)
    except Exception:
        return csrf_error_response()
    thread, user_id = await _release_thread(session, release_id, user)
    return await add_comment(request, thread, session, user_id, content, parent_id)


@router.delete("/releases/{release_id}/comments/{comment_id}", response_class=HTMLResponse)
async def delete_release_comment(
    request: Request, release_id: str, comment_id: str, session: DbSession, user: CurrentUser
) -> Response:
    """Delete a comment on a release; only its author can."""
    try:
        validate_csrf_or_error(request)
    except Exception:
        return csrf_error_response()
    thread, user_id = await _release_thread(session, release_id, user)
    return await delete_comment(request, thread, session, user_id, comment_id)


@router.post("/releases/{release_id}/comments/{comment_id}/react", response_class=HTMLResponse)
async def react_to_release_comment(
    request: Request,
    release_id: str,
    comment_id: str,
    session: DbSession,
    user: CurrentUser,
    reaction: Annotated[str, Form()],
) -> Response:
    """Like or dislike a comment on a release, or take it back."""
    try:
        validate_csrf_or_error(request)
    except Exception:
        return csrf_error_response()
    thread, user_id = await _release_thread(session, release_id, user)
    return await react_to_comment(request, thread, session, user_id, comment_id, reaction)
