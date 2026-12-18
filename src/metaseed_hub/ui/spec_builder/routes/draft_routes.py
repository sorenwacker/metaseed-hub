"""Draft editing, publishing, and viewing routes."""

from __future__ import annotations

import logging
from collections.abc import Callable
from typing import Annotated, Any
from urllib.parse import quote

import yaml
from fastapi import APIRouter, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse, StreamingResponse
from fastapi.templating import Jinja2Templates
from metaseed.specs import content_hash, short_hash
from metaseed.specs.builder import SpecBuilder
from metaseed.specs.schema import FieldType, ProfileSpec
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import selectinload
from starlette.responses import Response

from metaseed_hub.audience import audience_for_publisher, visible_specs
from metaseed_hub.collaborations import NotInCollaborationError, collaborations_of
from metaseed_hub.models import Dataset, Spec, SpecDraft, SpecDraftMember, SpecStatus, User
from metaseed_hub.notifications import collaboration_reached
from metaseed_hub.sharing import account_owner, resource_for
from metaseed_hub.ui.helpers import get_or_create_csrf_token, validate_csrf_token
from metaseed_hub.ui.helpers.text import safe_filename
from metaseed_hub.ui.spec_builder.access import (
    SpecInUseError,
    can_edit_draft,
    can_edit_spec,
    create_draft_at_a_free_name,
    datasets_using_spec,
    load_state_for_draft,
    require_draft_access,
    require_edit_role,
    require_owner_role,
    require_visible_spec,
    save_state_to_draft,
    state_of,
    unpublish_spec,
)
from metaseed_hub.ui.spec_builder.access import (
    delete_draft as delete_draft_row,
)
from metaseed_hub.ui.spec_builder.cache import state_cache
from metaseed_hub.ui.spec_builder.state import (
    StoredSpecError,
    checked_spec_data,
    dict_to_spec,
    spec_to_dict,
)
from metaseed_hub.ui.spec_builder.versioning import (
    SpecVersionError,
    bump_refusal,
    latest_published_spec,
    published_spelling_of,
)
from metaseed_hub.ui.spec_builder_helpers import slugify_spec_name

from ._common import DraftContextDep, SessionDep, UserContextDep, create_render_helper

__all__ = ["register_draft_routes"]

logger = logging.getLogger(__name__)


def _dependent_datasets_message(names: list[str]) -> str:
    """Why a spec cannot be deleted, with the dataset names escaped.

    A dataset name is whatever its owner typed, and this message is an HTML
    fragment htmx swaps into the page — so the names are content, never markup.
    """
    from html import escape

    shown = ", ".join(escape(n) for n in names[:3])
    if len(names) > 3:
        shown += f" and {len(names) - 3} more"
    return (
        f"Cannot delete: {len(names)} dataset(s) are using this spec "
        f"({shown}). They must be deleted first; a dataset cannot move to "
        "another version of its profile."
    )


def register_draft_routes(router: APIRouter, templates: Jinja2Templates) -> None:
    """Register draft editing, publishing, and viewing routes."""

    render = create_render_helper(templates)

    @router.get("/{draft_id}", response_model=None)
    async def edit_draft(
        request: Request,
        draft_id: str,
        session: SessionDep,
        user_ctx: UserContextDep,
    ) -> Response:
        """Edit a specific draft."""
        user_id, tenant_id = user_ctx

        try:
            builder, draft = await load_state_for_draft(session, draft_id, user_id)
        except (StoredSpecError, SpecVersionError) as error:
            # The access check ran before the spec was read, so the caller may
            # see the draft: show what is wrong and let an editor repair it.
            return await _repair_page(request, session, draft_id, user_id, error)

        if builder.spec is None:
            builder.spec = SpecBuilder.empty("", "0.1").spec
            # Only persist the scaffold when the caller may write; a viewer
            # opening an uninitialized draft still gets a rendered page from
            # the in-memory state without mutating the row.
            if await can_edit_draft(session, draft, user_id):
                await save_state_to_draft(session, builder, draft)

        # Load draft owner - draft.user_id is a FK to users.id
        owner_result = await session.execute(select(User).where(User.id == draft.user_id))
        draft_owner = owner_result.scalar_one_or_none()

        # Check if current user is the owner (both are User.id)
        is_current_user_owner = draft.user_id == user_id

        # Load members for sharing tab
        members_result = await session.execute(
            select(SpecDraftMember)
            .where(SpecDraftMember.spec_draft_id == draft_id)
            .options(selectinload(SpecDraftMember.user))
        )
        members = list(members_result.scalars().all())

        return await render(
            request,
            "spec_builder/base.html",
            {
                "draft": draft,
                "draft_id": draft_id,
                "tenant": draft.tenant,
                "spec": builder.spec,
                "editing_entity": builder.editing_entity,
                "template_source": builder.template_source,
                "field_types": [t.value for t in FieldType],
                "members": members,
                "draft_owner": draft_owner,
                "current_user_id": user_id,
                "is_current_user_owner": is_current_user_owner,
                # Publishing asks who it is for; the list is what this person
                # may choose, so it cannot offer a group they are not in.
                "publish_audiences": await collaborations_of(session, user_id),
            },
        )

    async def _repair_page(
        request: Request,
        session: Any,
        draft_id: str,
        user_id: str,
        error: Exception,
        *,
        spec_yaml: str | None = None,
        status_code: int = 200,
    ) -> Response:
        """The page that lists why a stored draft is refused and takes its repair."""
        draft = await require_draft_access(session, draft_id, user_id)
        stored = (draft.spec_data or {}).get("spec") or {}
        problems = list(error.problems) if isinstance(error, StoredSpecError) else [str(error)]
        owner = (
            await session.execute(select(User).where(User.id == draft.user_id))
        ).scalar_one_or_none()
        response = await render(
            request,
            "spec_builder/repair_draft.html",
            {
                "draft": draft,
                "draft_id": draft_id,
                "problems": problems,
                "spec_yaml": spec_yaml
                if spec_yaml is not None
                else yaml.safe_dump(stored, sort_keys=False, allow_unicode=True),
                "may_edit": await can_edit_draft(session, draft, user_id),
                "draft_owner": owner,
                "csrf_token": get_or_create_csrf_token(request),
            },
        )
        response.status_code = status_code
        return response

    @router.post("/{draft_id}/repair", response_model=None)
    async def repair_draft(
        request: Request,
        draft_id: str,
        session: SessionDep,
        user_ctx: UserContextDep,
        spec_yaml: str = Form(""),
        csrf_token: Annotated[str | None, Form(alias="_csrf_token")] = None,
    ) -> Response:
        """Store a corrected specification for a draft the current rules refuse (#540).

        The YAML is checked against the installed metaseed before it is
        stored; a draft is never saved in a state that cannot be opened.
        """
        user_id, _tenant_id = user_ctx
        if not validate_csrf_token(request, csrf_token):
            raise HTTPException(status_code=403, detail="CSRF validation failed")
        draft = await require_draft_access(session, draft_id, user_id)
        await require_edit_role(session, draft, user_id)
        try:
            data = yaml.safe_load(spec_yaml)
            if not isinstance(data, dict):
                raise ValueError("the YAML must describe a specification: a mapping")
            spec = dict_to_spec(data)
        except (StoredSpecError, SpecVersionError) as error:
            return await _repair_page(
                request, session, draft_id, user_id, error, spec_yaml=spec_yaml, status_code=400
            )
        except (yaml.YAMLError, ValueError) as error:
            return await _repair_page(
                request,
                session,
                draft_id,
                user_id,
                ValueError(f"The YAML could not be read: {error}"),
                spec_yaml=spec_yaml,
                status_code=400,
            )
        stored = dict(draft.spec_data or {})
        stored["spec"] = spec_to_dict(spec)
        state = state_of(stored)
        # The refused draft was never cached, so the revision to guard against a
        # concurrent change is the one read here.
        await save_state_to_draft(session, state, draft, expected_revision=draft.updated_at)
        return RedirectResponse(url=f"/hub/spec-builder/{draft_id}", status_code=303)

    @router.delete("/{draft_id}", response_model=None)
    async def delete_draft(
        request: Request,
        draft_id: str,
        session: SessionDep,
        user_ctx: UserContextDep,
    ) -> Response:
        """Delete a draft."""
        user_id, _tenant_id = user_ctx

        result = await session.execute(select(SpecDraft).where(SpecDraft.id == draft_id))
        draft = result.scalar_one_or_none()

        if not draft:
            raise HTTPException(status_code=404, detail="Draft not found")

        if draft.user_id != user_id:
            raise HTTPException(status_code=403, detail="Access denied")

        dependent_datasets = await delete_draft_row(session, draft)
        if dependent_datasets:
            msg = _dependent_datasets_message(dependent_datasets)
            return HTMLResponse(
                content=f'<div class="notification notification-error">{msg}</div>',
                headers={"HX-Reswap": "beforeend", "HX-Retarget": "#notification-container"},
            )

        return HTMLResponse(
            content='<div hx-redirect="/hub/spec-builder"></div>',
            headers={"HX-Redirect": "/hub/spec-builder"},
        )

    @router.post("/{draft_id}/reset")
    async def reset_draft(
        request: Request,
        draft_id: str,
        session: SessionDep,
        user_ctx: UserContextDep,
    ) -> Response:
        """Reset a draft to empty state."""
        user_id, _tenant_id = user_ctx
        builder, draft = await load_state_for_draft(session, draft_id, user_id)

        # Resetting discards the whole specification, so it is reserved for the
        # draft owner and OWNER-role members, not editors or viewers.
        await require_owner_role(session, draft, user_id)

        builder.reset_to_empty(draft.name, draft.version)

        # Saved the way any save is, against the revision the state was read at.
        await save_state_to_draft(session, builder, draft)

        return RedirectResponse(
            url=f"/hub/spec-builder/{quote(draft_id, safe='')}", status_code=303
        )

    @router.post("/{draft_id}/publish", response_class=HTMLResponse)
    async def publish_draft(
        request: Request,
        draft_id: str,
        session: SessionDep,
        user_ctx: UserContextDep,
        audience_urn: str = Form(""),
    ) -> HTMLResponse:
        """Publish a draft as a spec, to a collaboration or to everyone."""
        user_id, _tenant_id = user_ctx
        builder, draft = await load_state_for_draft(session, draft_id, user_id)

        # Publishing deletes the draft and creates an immutable Spec, so it is
        # reserved for the draft owner and OWNER-role members. No permission on
        # a fork's source spec is required: the new Spec row lands in the
        # draft's own tenant and the source is never touched, and anyone may
        # fork a published spec (see create_draft_from_spec), so a fork must be
        # publishable by its forker.
        await require_owner_role(session, draft, user_id)

        if builder.spec is None:
            raise HTTPException(status_code=400, detail="No spec to publish")

        if not builder.spec.name:
            return templates.TemplateResponse(
                request,
                "spec_builder/partials/save_result.html",
                {"error": "Profile name is required before publishing"},
            )

        # The release event, and the only moment the declared version becomes a
        # claim about compatibility. Saving a draft is not: an author is allowed
        # to be mid-thought, which is why this gate is here and not in
        # metaseed's save path.
        previous = await latest_published_spec(
            session, tenant_id=draft.tenant_id, name=builder.spec.name
        )
        if previous is not None and previous.spec_data:
            previous_spec = state_of(previous).spec
            refusal = (
                bump_refusal(previous_spec, builder.spec) if previous_spec is not None else None
            )
            if refusal is not None:
                logger.info("Refused publish of draft %s: %s", draft_id, refusal.message)
                return templates.TemplateResponse(
                    request,
                    "spec_builder/partials/save_result.html",
                    {"refusal": refusal},
                )

        alias = await published_spelling_of(
            session,
            tenant_id=draft.tenant_id,
            name=builder.spec.name,
            version=builder.spec.version,
        )
        if alias is not None:
            return templates.TemplateResponse(
                request,
                "spec_builder/partials/save_result.html",
                {
                    "error": (
                        f"'{builder.spec.name}' {builder.spec.version} is the same "
                        f"version as the published {alias}. Bump the version to "
                        f"release again."
                    )
                },
            )

        try:
            audience = await audience_for_publisher(session, user_id, audience_urn)
        except NotInCollaborationError as exc:
            return templates.TemplateResponse(
                request,
                "spec_builder/partials/save_result.html",
                {"error": str(exc)},
            )

        spec = Spec(
            tenant_id=draft.tenant_id,
            audience_urn=audience,
            name=builder.spec.name,
            version=builder.spec.version,
            description=builder.spec.description,
            spec_data=checked_spec_data(builder),
            # A version says how a specification relates to its predecessor; it
            # does not identify one. Two releases can declare the same version
            # and differ, so the hash is what datasets record and compare.
            content_hash=content_hash(builder.spec),
            status=SpecStatus.PUBLISHED,
            created_by_id=user_id,
        )
        session.add(spec)
        # The unique (tenant, name, version) index turns a double publish into
        # an IntegrityError; flushing here keeps it a form message, not a 500.
        try:
            await session.flush()
        except IntegrityError:
            await session.rollback()
            return templates.TemplateResponse(
                request,
                "spec_builder/partials/save_result.html",
                {
                    "error": (
                        f"A published specification named "
                        f"'{builder.spec.name}' {builder.spec.version} already "
                        f"exists in this account. Bump the version to release "
                        f"again."
                    )
                },
            )
        if audience is not None:
            await collaboration_reached(
                session, resource_for("spec"), spec.id, actor_id=user_id, urn=audience
            )

        # Publish is the moment the draft becomes the spec, so the datasets
        # built on the draft follow it into release. Deleting the draft sets
        # their spec_draft_id NULL (the FK's ondelete); without this rebind
        # they were left with no specification at all and their editors were
        # disabled -- delete_draft refuses in exactly that situation, and
        # publish performed the same deletion unchecked.
        dependents = (
            (
                await session.execute(
                    select(Dataset).where(
                        Dataset.spec_draft_id == draft.id, Dataset.deleted_at.is_(None)
                    )
                )
            )
            .scalars()
            .all()
        )
        for dataset in dependents:
            dataset.spec_id = spec.id

        await session.delete(draft)
        await session.commit()
        state_cache.pop(draft_id, None)

        return templates.TemplateResponse(
            request,
            "spec_builder/partials/save_result.html",
            {
                "success": True,
                "message": "Specification published successfully",
                "redirect_url": "/hub/spec-builder",
            },
        )

    @router.post("/{draft_id}/save", response_class=HTMLResponse)
    async def save_spec_endpoint(
        request: Request,
        ctx: DraftContextDep,
        session: SessionDep,
    ) -> HTMLResponse:
        """Save the spec draft."""
        if not ctx.spec.name:
            return templates.TemplateResponse(
                request,
                "spec_builder/partials/save_result.html",
                {"error": "Profile name is required before saving"},
            )
        await ctx.save(session)

        return templates.TemplateResponse(
            request,
            "spec_builder/partials/save_result.html",
            {"success": True, "message": "Draft saved successfully"},
        )

    @router.get("/spec/{spec_id}", response_model=None)
    async def view_spec(
        request: Request,
        spec_id: str,
        session: SessionDep,
        user_ctx: UserContextDep,
    ) -> Response:
        """View a published spec (read-only)."""
        user_id, _tenant_id = user_ctx
        # Not every signed-in user: a specification published to a
        # collaboration is for its members, and reading it by its address
        # must follow the rule the listings follow.
        spec = await require_visible_spec(session, spec_id, user_id)
        builder = state_of(spec)

        return await render(
            request,
            "spec_builder/view.html",
            {
                "spec_record": spec,
                "spec": builder.spec,
                # Named before the button is pressed, not only after it is
                # refused: withdrawing a specification other people's datasets
                # are built on used to break them silently.
                "datasets_using": await datasets_using_spec(session, spec),
                "unpublish_error": request.query_params.get("error"),
                # Recomputed rather than read from the column: the column is
                # what was recorded at publish time, and showing a stale value
                # beside the content it is supposed to name would be worse than
                # showing none. Rows published before the column existed have
                # nothing stored at all.
                "spec_short_hash": short_hash(builder.spec) if builder.spec else None,
                "tenant": spec.tenant,
                "owner": await account_owner(session, spec.tenant_id),
                "can_edit": await can_edit_spec(session, user_id, spec_id),
            },
        )

    @router.post("/spec/{spec_id}/edit", response_model=None)
    async def create_draft_from_spec(
        request: Request,
        spec_id: str,
        session: SessionDep,
        user_ctx: UserContextDep,
    ) -> Response:
        """Create a draft from a published spec for editing."""
        user_id, tenant_id = user_ctx

        # Anyone who may see a published specification may fork it; that is the
        # point of publishing one. Seeing is the audience rule every listing
        # applies (#363): one published to a collaboration is forked only by its
        # members, and a withdrawn one by no one. No tenant check, and the copy
        # is created below in the forker's own account.
        result = await session.execute(
            select(Spec).where(
                Spec.id == spec_id,
                Spec.deleted_at.is_(None),
                Spec.status == SpecStatus.PUBLISHED,
                await visible_specs(session, user_id),
            )
        )
        spec = result.scalar_one_or_none()

        if not spec:
            raise HTTPException(status_code=404, detail="Spec not found")

        builder = state_of(spec)

        if builder.spec is None:
            raise HTTPException(status_code=400, detail="Invalid spec data")

        # The forker's own account, not the source spec's: a fork is the
        # forker's copy. Taking the source's tenant would put their work in
        # someone else's account, where they could not find it.
        draft = await create_draft_at_a_free_name(
            session,
            user_id=user_id,
            tenant_id=tenant_id,
            name=spec.name,
            spec=builder.spec,
            source_spec_id=spec.id,
        )

        return RedirectResponse(url=f"/hub/spec-builder/{draft.id}", status_code=302)

    @router.post("/spec/{spec_id}/unpublish", response_model=None)
    async def unpublish_spec_endpoint(
        request: Request,
        spec_id: str,
        session: SessionDep,
        user_ctx: UserContextDep,
        csrf_token: Annotated[str | None, Form(alias="_csrf_token")] = None,
    ) -> Response:
        """Withdraw a published spec from the tenant, back to a private draft."""
        user_id, _tenant_id = user_ctx

        # A state change driven by a form post, so it needs the double-submit
        # check: without it another site could withdraw a colleague's spec by
        # pointing a form at this URL.
        # The token must be read from the form field. validate_csrf_token only
        # looks at an X-CSRF-Token header otherwise, and this is an ordinary form
        # post, so passing request alone rejected every legitimate attempt.
        if not validate_csrf_token(request, csrf_token):
            raise HTTPException(status_code=403, detail="CSRF validation failed")

        result = await session.execute(
            select(Spec).where(Spec.id == spec_id, Spec.deleted_at.is_(None))
        )
        spec = result.scalar_one_or_none()

        if not spec:
            raise HTTPException(status_code=404, detail="Spec not found")

        # The same people who may edit a spec may withdraw it: its publisher, and
        # tenant admins and owners. Mere tenant membership is not enough, or any
        # colleague could retract someone else's release.
        if not await can_edit_spec(session, user_id, spec.id):
            raise HTTPException(status_code=403, detail="Cannot unpublish this spec")

        try:
            draft = await unpublish_spec(session, spec, user_id)
        except SpecInUseError as exc:
            # Back to the page it was pressed on, carrying the reason: this is
            # an ordinary form post, so an HTTPException would replace the page
            # with a bare error document.
            return RedirectResponse(
                url=f"/hub/spec-builder/spec/{quote(spec_id, safe='')}?error={quote(str(exc))}",
                status_code=303,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

        return RedirectResponse(url=f"/hub/spec-builder/{draft.id}", status_code=302)

    @router.get("/{draft_id}/profile-metadata", response_class=HTMLResponse)
    async def get_profile_metadata_form(
        request: Request,
        ctx: DraftContextDep,
    ) -> HTMLResponse:
        """Get the profile metadata form."""
        return templates.TemplateResponse(
            request,
            "spec_builder/partials/profile_metadata_form.html",
            {"spec": ctx.spec, "draft_id": ctx.draft.id},
        )

    @router.post("/{draft_id}/profile-metadata", response_class=HTMLResponse)
    async def update_profile_metadata(
        request: Request,
        ctx: DraftContextDep,
        session: SessionDep,
        name: str = Form(""),
        version: str = Form("0.1"),
        display_name: str = Form(""),
        description: str = Form(""),
        ontology: str = Form(""),
        root_entity: str = Form(""),
    ) -> HTMLResponse:
        """Update profile metadata."""
        # Pydantic validates `version` on construction, not on assignment, so
        # a raw form value like "v1.0" would be persisted — and every later
        # load of the draft would raise, bricking it. Refused here instead.
        from metaseed.specs.versioning import check_profile_version

        cleaned_version = version.strip() or "0.1"
        version_problem = check_profile_version(cleaned_version)
        if version_problem is not None:
            return templates.TemplateResponse(
                request,
                "spec_builder/partials/profile_metadata_form.html",
                {
                    "spec": ctx.spec,
                    "draft_id": ctx.draft.id,
                    "error": f"Version not saved: {version_problem}",
                },
            )

        ctx.spec.name = slugify_spec_name(name)
        ctx.spec.version = cleaned_version
        ctx.spec.display_name = display_name.strip() or None
        ctx.spec.description = description.strip()
        ctx.spec.ontology = ontology.strip() or None
        ctx.spec.root_entity = root_entity.strip()
        await ctx.save(session)

        return templates.TemplateResponse(
            request,
            "spec_builder/partials/profile_metadata_form.html",
            {"spec": ctx.spec, "draft_id": ctx.draft.id, "success": True},
        )

    @router.get("/{draft_id}/preview", response_class=HTMLResponse)
    async def preview_yaml(
        request: Request,
        ctx: DraftContextDep,
    ) -> HTMLResponse:
        """Get YAML preview of the current spec."""
        yaml_content = SpecBuilder.from_spec(ctx.spec).to_yaml()

        return templates.TemplateResponse(
            request,
            "spec_builder/partials/yaml_preview.html",
            {"yaml_content": yaml_content, "draft_id": ctx.draft.id},
        )

    @router.get("/{draft_id}/export/doc/{format_type}", response_model=None)
    async def export_documentation(
        request: Request,
        draft_id: str,
        format_type: str,
        session: SessionDep,
    ) -> Response:
        """Download the draft's model as Markdown, a fields CSV or an ``xlsx`` workbook."""
        from metaseed_hub.ui.services.documentation import documentation_response
        from metaseed_hub.ui.spec_builder.access import (
            get_user_context,
            load_state_for_draft,
        )

        user_id, _tenant_id = await get_user_context(request, session)
        try:
            state, _draft = await load_state_for_draft(session, draft_id, user_id)
        except HTTPException as e:
            if e.status_code == 403:
                return RedirectResponse(url="/hub/auth/login", status_code=302)
            raise
        if state.spec is None:
            raise HTTPException(status_code=400, detail="No spec in progress")
        download: Response = documentation_response(state.spec, format_type)
        return download

    async def _download(
        request: Request,
        draft_id: str,
        session: SessionDep,
        text_of: Callable[[ProfileSpec], str],
        suffix: str,
    ) -> StreamingResponse | RedirectResponse:
        """The draft's specification as a file, written by ``text_of``.

        A download that meets an expired session ends on the sign-in page:
        ``get_user_context`` raises ``AuthRequiredError`` and the handler
        redirects, rather than the browser saving a 401 body as the file.
        """
        from metaseed_hub.ui.spec_builder.access import (
            get_user_context,
            load_state_for_draft,
        )

        user_id, _tenant_id = await get_user_context(request, session)

        # Load draft state. A draft someone else owns is a 403, and sending the
        # user to sign in again is the only thing the browser can show them for
        # a download it cannot render.
        try:
            state, _draft = await load_state_for_draft(session, draft_id, user_id)
        except HTTPException as e:
            if e.status_code == 403:
                return RedirectResponse(url="/hub/auth/login", status_code=302)
            raise

        if state.spec is None:
            raise HTTPException(status_code=400, detail="No spec in progress")

        filename = f"{safe_filename(state.spec.name or '', fallback='profile')}{suffix}"
        return StreamingResponse(
            iter([text_of(state.spec)]),
            media_type="application/x-yaml",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )

    @router.get("/{draft_id}/export", response_model=None)
    async def export_yaml(
        request: Request,
        draft_id: str,
        session: SessionDep,
    ) -> StreamingResponse | RedirectResponse:
        """Download the spec as the hub's YAML."""
        return await _download(
            request,
            draft_id,
            session,
            lambda spec: SpecBuilder.from_spec(spec).to_yaml(),
            ".yaml",
        )

    @router.get("/{draft_id}/export/linkml", response_model=None)
    async def export_linkml(
        request: Request,
        draft_id: str,
        session: SessionDep,
    ) -> StreamingResponse | RedirectResponse:
        """Download the spec as a LinkML schema, for LinkML's own tools."""
        from metaseed.specs.linkml import to_linkml_yaml

        return await _download(request, draft_id, session, to_linkml_yaml, ".linkml.yaml")
