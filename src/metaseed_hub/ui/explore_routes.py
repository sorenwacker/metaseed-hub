"""Explore routes for Metaseed Hub.

Reuses metaseed's Explorer (merge) interface with authentication and
tenant-scoped loading of database-backed specs.
"""

from __future__ import annotations

import logging
import re
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse, PlainTextResponse
from fastapi.templating import Jinja2Templates
from metaseed.specs.loader import SpecLoader, SpecLoadError
from metaseed.specs.merge import DiffVisualizer, SpecComparator, comparison_report
from metaseed.specs.schema import ProfileSpec
from metaseed.specs.versioning import version_sort_key
from sqlalchemy import and_, case, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.responses import Response

from metaseed_hub.database import get_session
from metaseed_hub.ui.spec_builder.state import dict_to_spec

logger = logging.getLogger(__name__)

#: A comparison report is of two profiles or more.
_A_PAIR = 2


def _extract_spec_data(raw_data: dict[str, Any]) -> dict[str, Any]:
    """Extract spec data from SpecBuilderState or raw format.

    Args:
        raw_data: The stored spec_data (may be SpecBuilderState or ProfileSpec).

    Returns:
        Dictionary containing ProfileSpec data.
    """
    if "spec" in raw_data and isinstance(raw_data["spec"], dict):
        return raw_data["spec"]
    return raw_data


class HubSpecLoader(SpecLoader):  # type: ignore[misc]
    """Extended SpecLoader that includes database specs."""

    def __init__(
        self,
        db_specs: dict[str, ProfileSpec] | None = None,
    ) -> None:
        """Initialize with optional database specs.

        Args:
            db_specs: Dict mapping "profile_key/version" to ProfileSpec.
        """
        super().__init__()
        self._db_specs = db_specs or {}

    def load_profile(
        self,
        version: str = "1.1",
        profile: str | None = None,
    ) -> ProfileSpec:
        """Load a profile from the database, else from the built-in specs.

        The signature mirrors ``SpecLoader.load_profile`` exactly. It used to
        accept a keyword-only ``ctx`` and pass it to ``super()``, which the
        library's method does not take — so every fall-through to a built-in
        profile raised TypeError and /explore was broken for all of them.
        """
        if profile:
            key = f"{profile}/{version}"
            if key in self._db_specs:
                return self._db_specs[key]
        return super().load_profile(version, profile)


async def load_profile_spec(
    session: AsyncSession,
    profile_key: str,
    version: str,
    tenant_id: str | None,
    user_id: str | None = None,
) -> tuple[str, ProfileSpec] | None:
    """Load a profile spec from built-in or database.

    Database-backed drafts and published specs are scoped to ``tenant_id`` so a
    caller cannot load specs belonging to another tenant. Built-in profiles are
    tenant-independent.

    Args:
        session: Database session.
        profile_key: Profile identifier (name, draft:id, or spec:id).
        version: Version string.
        tenant_id: Caller's tenant; database specs are only returned when they
            belong to this tenant. ``None`` means no database spec is accessible.

    Returns:
        Tuple of (display_name, ProfileSpec) or None if not found or not
        accessible to the caller's tenant.
    """
    from metaseed_hub.audience import visible_specs
    from metaseed_hub.models import Spec, SpecDraft, SpecStatus
    from metaseed_hub.sharing import accessible_ids, resource_for

    if profile_key.startswith("draft:"):
        if tenant_id is None and user_id is None:
            return None
        wanted = profile_key[6:]
        # The caller's own tenant, OR a draft shared with them: the catalog
        # offers shared drafts across tenants, and offering a draft the
        # loader then refuses left the picker lying.
        conditions = []
        if tenant_id is not None:
            conditions.append(SpecDraft.tenant_id == tenant_id)
        if user_id is not None:
            shared = await accessible_ids(session, resource_for("draft"), user_id)
            conditions.append(SpecDraft.id.in_(shared))
        # The key names the specification and the version selector beside it
        # chooses which draft; a key holding an id is what earlier pages sent,
        # and still resolves.
        identifies = (
            SpecDraft.id == wanted
            if _is_uuid(wanted)
            else and_(SpecDraft.name == wanted, SpecDraft.version == version)
        )
        # A name and version can match two rows: the caller's own draft and
        # one shared from another tenant (the unique constraint is per tenant
        # and user), and the catalog offers both under one key. The caller's
        # own draft is the one meant; among shared ones the oldest, so the
        # answer is deterministic. ``scalar_one_or_none`` raised
        # MultipleResultsFound here, a 500 from Compare.
        ordering: list[Any] = [SpecDraft.created_at.asc(), SpecDraft.id.asc()]
        if tenant_id is not None:
            ordering.insert(0, case((SpecDraft.tenant_id == tenant_id, 0), else_=1))
        result = await session.execute(
            select(SpecDraft).where(identifies, or_(*conditions)).order_by(*ordering)
        )
        draft = result.scalars().first()
        if draft and draft.spec_data:
            spec_data = _extract_spec_data(draft.spec_data)
            spec = dict_to_spec(spec_data)
            return (f"{draft.name} (Draft)", spec)
        return None

    elif profile_key.startswith("spec:"):
        # A published specification is readable by whoever it was published
        # to: everyone, or one collaboration. Drafts above stay scoped to the
        # caller's account: those are the private form and must not be
        # reachable by id.
        # The catalog keys a published specification by name, with its
        # versions beside it; a key naming an id still resolves. Republished
        # under the same name and version, the newest is the one meant.
        wanted = profile_key[5:]
        identifies = (
            Spec.id == wanted
            if _is_uuid(wanted)
            else and_(Spec.name == wanted, Spec.version == version)
        )
        result = await session.execute(
            select(Spec)
            .where(
                identifies,
                Spec.status == SpecStatus.PUBLISHED,
                Spec.deleted_at.is_(None),
                await visible_specs(session, user_id),
            )
            .order_by(Spec.created_at.desc(), Spec.id.desc())
        )
        db_spec = result.scalars().first()
        if db_spec and db_spec.spec_data:
            spec_data = _extract_spec_data(db_spec.spec_data)
            spec = dict_to_spec(spec_data)
            return (f"{db_spec.name} (Published)", spec)
        return None

    else:
        # Built-in profile
        loader = SpecLoader()
        try:
            spec = loader.load_profile(version, profile_key)
            return (profile_key, spec)
        except Exception:
            return None


async def load_profiles_for_comparison(
    session: AsyncSession,
    profile_specs: list[str],
    tenant_id: str | None,
    user_id: str | None = None,
) -> tuple[dict[str, ProfileSpec], list[tuple[str, str]]]:
    """Load profiles from various sources for comparison.

    Consolidates the common logic used by compare and get_diff_graph endpoints.
    Database-backed specs are scoped to the caller's tenant.

    Args:
        session: Database session.
        profile_specs: List of profile spec strings in "profile/version" format.
        tenant_id: Caller's tenant used to scope database specs; ``None`` means
            no database spec is accessible.

    Returns:
        Tuple of (db_specs dict, profile_tuples list).
    """
    db_specs: dict[str, ProfileSpec] = {}
    profile_tuples: list[tuple[str, str]] = []

    for spec_str in profile_specs:
        if isinstance(spec_str, str) and "/" in spec_str:
            parts = spec_str.split("/", 1)
            profile_key, version = parts[0], parts[1]
            profile_tuples.append((profile_key, version))

            if profile_key.startswith("draft:") or profile_key.startswith("spec:"):
                loaded = await load_profile_spec(
                    session, profile_key, version, tenant_id, user_id=user_id
                )
                if loaded:
                    db_specs[f"{profile_key}/{version}"] = loaded[1]

    return db_specs, profile_tuples


async def _db_user_id_of(session: AsyncSession, user: Any) -> str | None:
    """The database User.id behind a session user, or None before onboarding."""
    from metaseed_hub.models import User

    result = await session.execute(select(User).where(User.keycloak_id == user.keycloak_id))
    db_user = result.scalar_one_or_none()
    return db_user.id if db_user else None


def _is_uuid(value: str) -> bool:
    """Whether ``value`` is a draft id rather than a specification name."""
    from uuid import UUID

    try:
        UUID(value)
    except ValueError:
        return False
    return True


async def _build_explore_catalog(
    session: AsyncSession, user: Any
) -> tuple[list[str], dict[str, list[str]], dict[str, str]]:
    """Assemble the explorer's profile catalog.

    Combines the built-in profiles with the user's own and shared spec drafts and
    published specs.

    Returns:
        A tuple of (profiles, profile_versions, profile_display_names).
    """
    from metaseed_hub.audience import visible_specs
    from metaseed_hub.models import Spec, SpecDraft, SpecStatus, Tenant, User
    from metaseed_hub.sharing import accessible_ids, resource_for
    from metaseed_hub.ui.dependencies import tenant_slug_for

    # Built-in profiles from SpecLoader
    loader = SpecLoader()
    profiles = loader.list_profiles()

    profile_versions: dict[str, list[str]] = {}
    profile_display_names: dict[str, str] = {}
    for profile in profiles:
        versions = loader.list_versions(profile)
        profile_versions[profile] = versions
        try:
            spec = loader.load_profile(versions[0], profile)
            profile_display_names[profile] = spec.display_name or profile
        except Exception:
            profile_display_names[profile] = profile

    # User's tenant, drafts, and published specs
    tenant_slug = tenant_slug_for(user.keycloak_id)
    result = await session.execute(select(Tenant).where(Tenant.slug == tenant_slug))
    tenant = result.scalar_one_or_none()

    user_drafts: list[SpecDraft] = []

    db_user_result = await session.execute(select(User).where(User.keycloak_id == user.keycloak_id))
    db_user = db_user_result.scalar_one_or_none()

    if tenant:
        drafts_result = await session.execute(
            select(SpecDraft).where(SpecDraft.tenant_id == tenant.id)
        )
        user_drafts = list(drafts_result.scalars().all())

    # Published specs are readable by whoever they were published to:
    # everyone, or one collaboration. Offered even to a user whose Tenant
    # row does not exist yet.
    specs_result = await session.execute(
        select(Spec).where(
            Spec.status == SpecStatus.PUBLISHED,
            Spec.deleted_at.is_(None),
            await visible_specs(session, db_user.id if db_user else None),
        )
    )
    published_specs: list[Spec] = list(specs_result.scalars().all())

    # Drafts shared with the user: by membership or a collaboration grant
    if db_user:
        shared_result = await session.execute(
            select(SpecDraft).where(
                SpecDraft.id.in_(await accessible_ids(session, resource_for("draft"), db_user.id))
            )
        )
        shared_drafts = list(shared_result.scalars().all())
        existing_ids = {d.id for d in user_drafts}
        for draft in shared_drafts:
            if draft.id not in existing_ids:
                user_drafts.append(draft)

    # One entry per specification, not per version: a draft is one name at one
    # version, so three versions produced three identical entries beside a
    # version selector holding one version each.
    for draft in user_drafts:
        draft_key = f"draft:{draft.name}"
        if draft_key not in profile_versions:
            profiles.append(draft_key)
            profile_versions[draft_key] = []
        if draft.version not in profile_versions[draft_key]:
            profile_versions[draft_key].append(draft.version)
        display_name = draft.name
        if draft.spec_data:
            spec_data = _extract_spec_data(draft.spec_data)
            display_name = spec_data.get("display_name") or spec_data.get("name") or draft.name
        profile_display_names[draft_key] = f"{display_name} (Draft)"

    # One entry per published specification, as for drafts: each published
    # version is its own row, and keyed by id they showed as identical entries.
    for spec in published_specs:
        spec_key = f"spec:{spec.name}"
        if spec_key not in profiles:
            profiles.append(spec_key)
            profile_versions[spec_key] = []
        if spec.version not in profile_versions[spec_key]:
            profile_versions[spec_key].append(spec.version)
        display_name = spec.name
        if spec.spec_data:
            spec_data = _extract_spec_data(spec.spec_data)
            display_name = spec_data.get("display_name") or spec_data.get("name") or spec.name
        profile_display_names[spec_key] = f"{display_name} (Published)"

    for versions in profile_versions.values():
        # Oldest first: the picker selects the last as the default.
        versions.sort(key=version_sort_key)

    return profiles, profile_versions, _told_apart(profile_display_names)


def _told_apart(labels: dict[str, str]) -> dict[str, str]:
    """Append the name to every label another entry also carries.

    Two specifications can share a display name: a draft created at a name
    already taken is saved as ``<name>-2`` with its display name unchanged.
    Labelled by display name alone they were indistinguishable in the picker.

    Args:
        labels: Picker key (``draft:<name>``, ``spec:<name>`` or a built-in
            profile) to label.

    Returns:
        The labels, with ``· <name>`` added to each that is not unique.
    """
    counts: dict[str, int] = {}
    for label in labels.values():
        counts[label] = counts.get(label, 0) + 1
    return {
        key: f"{label} · {key.split(':', 1)[-1]}" if counts[label] > 1 else label
        for key, label in labels.items()
    }


def create_explore_router(templates: Jinja2Templates) -> APIRouter:
    """Create the explore router with routes.

    Uses metaseed's merge/index.html template for consistency.

    Args:
        templates: Jinja2Templates instance (must include metaseed templates).

    Returns:
        Configured APIRouter.
    """
    from metaseed_hub.ui.helpers import set_csrf_cookie
    from metaseed_hub.ui.render import standard_context

    router = APIRouter(prefix="/explore", tags=["explore"])

    def render(request: Request, template: str, context: dict[str, Any]) -> Response:
        """Render an explorer template with the standard context."""
        context["nav_active"] = "explore"
        csrf_token = standard_context(request, context)
        response = templates.TemplateResponse(request, template, context)
        set_csrf_cookie(request, response, csrf_token)
        return response

    @router.get("/", response_model=None)
    async def explore_index(
        request: Request,
        session: Annotated[AsyncSession, Depends(get_session)],
    ) -> Response:
        """Explorer page - reuses metaseed's merge interface."""
        from metaseed_hub.ui.dependencies import (
            AuthRequiredError,
            get_current_user_from_cookie,
        )

        user = await get_current_user_from_cookie(request)
        if not user:
            raise AuthRequiredError()

        try:
            profiles, profile_versions, profile_display_names = await _build_explore_catalog(
                session, user
            )

            return render(
                request,
                "explore/index.html",
                {
                    "profiles": profiles,
                    "profile_versions": profile_versions,
                    "profile_display_names": profile_display_names,
                    "user": user,
                },
            )

        except Exception as e:
            logger.exception("Explorer page failed: %s", e)
            # The cause is in the log; the client gets that it failed, not the
            # exception's text, which can name paths and internals.
            return JSONResponse(
                {"error": "The explorer could not load. The server log has the cause."},
                status_code=500,
            )

    @router.post("/compare", response_model=None)
    async def explore_compare(
        request: Request,
        session: Annotated[AsyncSession, Depends(get_session)],
    ) -> JSONResponse:
        """Compare/explore profiles - matches metaseed's API."""
        from metaseed_hub.ui.dependencies import (
            AuthRequiredError,
            get_current_user_from_cookie,
            get_tenant_for_user,
        )

        user = await get_current_user_from_cookie(request)
        if not user:
            # Read by fetch, which would follow a redirect to the identity
            # provider and fail opaquely; the refusal names the sign-in page.
            raise AuthRequiredError(as_json=True)

        form = await request.form()
        profile_specs = form.getlist("profiles")

        if len(profile_specs) < 1:
            return JSONResponse({"error": "Select at least 1 profile"}, status_code=400)

        tenant = await get_tenant_for_user(session, user)
        db_specs, profile_tuples = await load_profiles_for_comparison(
            session,
            [str(s) for s in profile_specs],
            tenant.id if tenant else None,
            user_id=await _db_user_id_of(session, user),
        )

        if len(profile_tuples) < 1:
            return JSONResponse({"error": "No valid profiles found"}, status_code=400)

        try:
            loader = HubSpecLoader(db_specs=db_specs)
            comparator = SpecComparator(loader)
            result = comparator.compare(profile_tuples)

            visualizer = DiffVisualizer()
            graph_data = visualizer.build_diff_graph(result, show_unchanged=True)

            return JSONResponse(
                {
                    "success": True,
                    "graph": graph_data,
                    "statistics": {
                        "profiles": result.profiles,
                        "total_entities": result.statistics.total_entities,
                        "common_entities": result.statistics.common_entities,
                        "unique_entities": result.statistics.unique_entities,
                        "modified_entities": result.statistics.modified_entities,
                        "total_fields": result.statistics.total_fields,
                        "common_fields": result.statistics.common_fields,
                        "conflicting_fields": result.statistics.conflicting_fields,
                    },
                }
            )

        except Exception as e:
            logger.exception("Compare failed: %s", e)
            return JSONResponse(
                {"error": "The comparison failed. The server log has the cause."},
                status_code=500,
            )

    @router.get("/graph/{profiles:path}", response_model=None)
    async def get_diff_graph(
        request: Request,
        profiles: str,
        session: Annotated[AsyncSession, Depends(get_session)],
    ) -> JSONResponse:
        """Get diff visualization data - matches metaseed's API."""
        from metaseed_hub.ui.dependencies import (
            AuthRequiredError,
            get_current_user_from_cookie,
            get_tenant_for_user,
        )

        user = await get_current_user_from_cookie(request)
        if not user:
            # Read by fetch, which would follow a redirect to the identity
            # provider and fail opaquely; the refusal names the sign-in page.
            raise AuthRequiredError(as_json=True)

        profile_specs = profiles.split(",")

        if len(profile_specs) < 1:
            return JSONResponse({"error": "At least 1 profile required"}, status_code=400)

        tenant = await get_tenant_for_user(session, user)
        db_specs, profile_tuples = await load_profiles_for_comparison(
            session,
            profile_specs,
            tenant.id if tenant else None,
            user_id=await _db_user_id_of(session, user),
        )

        try:
            loader = HubSpecLoader(db_specs=db_specs)
            comparator = SpecComparator(loader)
            result = comparator.compare(profile_tuples)
            visualizer = DiffVisualizer()
            graph_data = visualizer.build_diff_graph(result, show_unchanged=True)
            return JSONResponse(graph_data)

        except Exception as e:
            logger.exception("Graph generation failed: %s", e)
            return JSONResponse(
                {"error": "The graph could not be built. The server log has the cause."},
                status_code=500,
            )

    @router.get("/doc/{format_type}/{profile:path}", response_model=None)
    async def get_model_documentation(
        request: Request,
        format_type: str,
        profile: str,
        session: Annotated[AsyncSession, Depends(get_session)],
    ) -> Response:
        """One profile's model as Markdown, a fields CSV, or an ``xlsx`` workbook.

        The profile is loaded as the explorer loads it, so a caller gets the
        documentation of exactly the specs they may open.
        """
        from metaseed_hub.ui.dependencies import (
            AuthRequiredError,
            get_current_user_from_cookie,
            get_tenant_for_user,
        )
        from metaseed_hub.ui.services.documentation import documentation_response

        user = await get_current_user_from_cookie(request)
        if not user:
            raise AuthRequiredError()
        key, _, version = profile.rpartition("/")
        tenant = await get_tenant_for_user(session, user)
        loaded = await load_profile_spec(
            session,
            key,
            version,
            tenant.id if tenant else None,
            user_id=await _db_user_id_of(session, user),
        )
        if loaded is None:
            return JSONResponse({"error": f"No profile {profile} you can open"}, status_code=404)
        download: Response = documentation_response(loaded[1], format_type)
        return download

    @router.get("/report/{format_type}/{profiles:path}", response_model=None)
    async def get_comparison_report(
        request: Request,
        format_type: str,
        profiles: str,
        session: Annotated[AsyncSession, Depends(get_session)],
    ) -> Response:
        """The comparison of two or more profiles as Markdown, CSV or HTML (#408).

        metaseed's report, read through the loader the explorer compares with,
        so it covers exactly the specs the caller may open; one the caller may
        not open is not found. Markdown and CSV download; HTML opens as a page.
        """
        from metaseed_hub.ui.dependencies import (
            AuthRequiredError,
            get_current_user_from_cookie,
            get_tenant_for_user,
        )

        user = await get_current_user_from_cookie(request)
        if not user:
            raise AuthRequiredError()
        requested = profiles.split(",")
        if len(requested) < _A_PAIR:
            return PlainTextResponse(
                "A comparison report needs two profiles; /explore/doc documents one.",
                status_code=400,
            )
        tenant = await get_tenant_for_user(session, user)
        db_specs, profile_tuples = await load_profiles_for_comparison(
            session,
            requested,
            tenant.id if tenant else None,
            user_id=await _db_user_id_of(session, user),
        )
        try:
            content = comparison_report(
                profile_tuples, format_type, loader=HubSpecLoader(db_specs=db_specs)
            )
        except SpecLoadError:
            # The loader's message stays in the log: it can name more than the
            # caller sent.
            logger.info("comparison report: a profile of %s did not load", requested, exc_info=True)
            return PlainTextResponse(
                "A profile in this comparison does not exist, or you may not open it.",
                status_code=404,
            )

        kind = format_type if format_type in ("csv", "html") else "markdown"
        if kind == "html":
            return Response(content, media_type="text/html")
        name = "-vs-".join(
            re.sub(r"[^\w.-]+", "-", f"{key}-{version}") for key, version in profile_tuples
        )
        extension = "md" if kind == "markdown" else "csv"
        return Response(
            content,
            media_type="text/csv" if kind == "csv" else "text/markdown",
            headers={"Content-Disposition": f'attachment; filename="{name}.{extension}"'},
        )

    return router
