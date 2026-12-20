"""Access control helpers for spec builder.

Provides authentication, authorization, and tenant access functions.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime
from typing import Annotated, Any

from fastapi import Depends, HTTPException, Request
from fastapi.responses import HTMLResponse, Response
from metaseed.session.spec_builder import SpecBuilderState
from metaseed.specs.schema import ProfileSpec
from sqlalchemy import and_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from metaseed_hub.database import get_session
from metaseed_hub.models import Dataset, Spec, SpecDraft
from metaseed_hub.sharing import EDIT_ROLES, Role, resource_for, role_of

from .cache import state_cache
from .state import SpecNotSavedError, StoredSpecError, checked_spec_data, state_from_stored

logger = logging.getLogger(__name__)

# Distinguishes "caller did not say" from an explicit None, which means "I hold
# a copy of unknown age" and must be treated as a conflict.
_UNSET_REVISION: Any = object()


def _is_uuid(value: str) -> bool:
    """Whether ``value`` is a syntactic UUID.

    ``SpecDraft.id`` and ``Spec.id`` are UUID columns; querying them with a
    path segment that is not a UUID raises a DBAPIError 500 on Postgres. A
    malformed id is a wrong address, so callers turn a False here into a 404.
    """
    from uuid import UUID

    try:
        UUID(value)
    except (ValueError, AttributeError, TypeError):
        return False
    return True


class SpecInUseError(Exception):
    """A published spec cannot be withdrawn while datasets are built on it.

    Withdrawing soft-deletes the spec, which removes it from every query at
    once — including the profile lookup that a dataset performs on every page
    load. Datasets bind to a specification by name and version, and published
    specs are visible hub-wide, so the datasets that break are usually other
    people's: acdc_ks 2.0 was withdrawn on 260728 and two datasets in another
    account raised SpecLoadError on every page from then on.
    """

    def __init__(self, spec_name: str, version: str, datasets: list[str]) -> None:
        self.datasets = datasets
        listed = ", ".join(datasets[:5])
        more = f" and {len(datasets) - 5} more" if len(datasets) > 5 else ""
        super().__init__(
            f"{len(datasets)} dataset(s) are built on {spec_name} {version} "
            f"({listed}{more}). Withdrawing it would break them on every page "
            "load. Move them to another specification first, or leave this one "
            "published."
        )


class DraftConflictError(Exception):
    """Raised when a save would overwrite an edit made since the state loaded.

    Saving rewrites the draft's whole ``spec_data``, so a writer holding an
    older copy would silently destroy whatever landed in between. Callers turn
    this into a message telling the user to reload, rather than reporting a
    success that discards someone's work.
    """


def handle_draft_conflict(request: Request, exc: Exception) -> Response:
    """Report a refused save to the user instead of a false success.

    htmx swaps no error response, so inside htmx the notification is a
    successful answer aimed at the notification container, whichever control
    made the request (#376); a 409 showed nothing and refused the edit without a
    word. Outside htmx it is a 409.
    """
    logger.warning("Refused a spec-draft save that would overwrite a newer edit: %s", exc)
    content = (
        "<div class='notification notification-error'>"
        "This spec changed somewhere else since you opened it, so saving would "
        "have discarded that change. Reload the page to pick up the current "
        "version, then reapply your edit."
        "</div>"
    )
    if request.headers.get("HX-Request") == "true":
        return HTMLResponse(
            content,
            headers={"HX-Reswap": "beforeend", "HX-Retarget": "#notification-container"},
        )
    return HTMLResponse(content, status_code=409)


async def get_user_context(
    request: Request,
    session: AsyncSession,
) -> tuple[str, str]:
    """Get user_id and tenant_id from request context.

    Args:
        request: The FastAPI request
        session: Database session

    Returns:
        Tuple of (user_id, tenant_id)

    Raises:
        AuthRequiredError: If there is no usable session.
    """
    from metaseed_hub.ui.dependencies import (
        AuthRequiredError,
        ensure_tenant_and_user,
        get_current_user_from_cookie,
    )

    token_user = await get_current_user_from_cookie(request)

    if not token_user:
        # One refusal for every caller: the handler answers a page request with
        # a redirect and an htmx request with HX-Redirect, so a route no longer
        # chooses between them.
        raise AuthRequiredError()

    # Provision the tenant and user through the canonical helper so onboarding
    # behaves identically here and on the other entry points.
    tenant, user = await ensure_tenant_and_user(session, token_user)
    return user.id, tenant.id


async def can_edit_spec(
    session: AsyncSession,
    user_id: str,
    spec_id: str,
) -> bool:
    """Whether ``user_id`` may edit — and so also withdraw — a published spec.

    Its author, the account it lives in, or anyone it has been shared with in
    an edit-capable role: :func:`metaseed_hub.sharing.role_of` decides.
    """
    if not _is_uuid(spec_id):
        return False
    result = await session.execute(
        select(Spec).where(Spec.id == spec_id, Spec.deleted_at.is_(None))
    )
    spec = result.scalar_one_or_none()
    if not spec:
        return False
    return await role_of(session, resource_for("spec"), spec.id, user_id) in EDIT_ROLES


# Request methods that never modify a draft; everything else must be gated on
# an edit-capable role.
_READ_METHODS = frozenset({"GET", "HEAD"})


async def get_draft_role(session: AsyncSession, draft: SpecDraft, user_id: str) -> Role | None:
    """The caller's role on a draft: :func:`metaseed_hub.sharing.role_of`.

    The draft's creator (``draft.user_id``), an explicit membership, or the
    account the draft lives in. There is no tenant-wide grant: an account
    belongs to one person, so "a colleague in the same account" names nobody.

    Args:
        session: Database session
        draft: The draft to check access for
        user_id: Database User.id (not keycloak_id)

    Returns:
        The effective role, or None if the user may not access the draft.
    """
    return await role_of(session, resource_for("draft"), draft.id, user_id)


async def can_edit_draft(session: AsyncSession, draft: SpecDraft, user_id: str) -> bool:
    """Whether the caller may modify the draft's specification content."""
    return await get_draft_role(session, draft, user_id) in EDIT_ROLES


async def require_edit_role(session: AsyncSession, draft: SpecDraft, user_id: str) -> None:
    """Require the caller to hold an edit-capable role on a draft.

    Gates every route that modifies the draft's specification. Members shared
    with the VIEWER role may read it but not change it.

    Raises:
        HTTPException: 403 if the caller does not hold EDITOR or OWNER.
    """
    if not await can_edit_draft(session, draft, user_id):
        raise HTTPException(
            status_code=403, detail="Viewer access only: editing requires the editor or owner role"
        )


async def require_owner_role(session: AsyncSession, draft: SpecDraft, user_id: str) -> None:
    """Require the caller to hold the OWNER role on a draft.

    Gates the destructive draft-level operations (publish, reset), which are
    granted to owners but not to editors or viewers.

    Raises:
        HTTPException: 403 if the caller's effective role is not OWNER.
    """
    if await get_draft_role(session, draft, user_id) is not Role.OWNER:
        raise HTTPException(status_code=403, detail="Only a draft owner may do this")


async def require_draft_access(
    session: AsyncSession,
    draft_id: str,
    user_id: str,
) -> SpecDraft:
    """Load a draft, requiring the caller to hold any role on it.

    Used to gate reading and commenting on a draft. Access is granted to the
    draft's creator, to explicit members regardless of role, to the owner of
    the account the draft lives in, and through a collaboration grant -- the
    rules ``role_of`` applies (see ``get_draft_role``).

    Args:
        session: Database session.
        draft_id: Draft identifier.
        user_id: Database User.id (not keycloak_id) of the caller.

    Returns:
        The draft the caller may access.

    Raises:
        HTTPException: 404 if the draft does not exist, 403 if the caller may
            not access it.
    """
    if not _is_uuid(draft_id):
        raise HTTPException(status_code=404, detail="Draft not found")
    result = await session.execute(select(SpecDraft).where(SpecDraft.id == draft_id))
    draft = result.scalar_one_or_none()
    if draft is None:
        raise HTTPException(status_code=404, detail="Draft not found")
    if await get_draft_role(session, draft, user_id) is None:
        raise HTTPException(status_code=403, detail="Access denied")
    return draft


async def require_visible_spec(session: AsyncSession, spec_id: str, user_id: str) -> Spec:
    """Load a published specification the caller may see.

    Seeing it is the audience rule every listing applies, or holding a role on
    it, so its publisher keeps sight of it after leaving the collaboration it
    went to. Someone outside both gets the 404 of a specification that does
    not exist: a release to a collaboration is absent for everyone else, not
    listed and then refused.

    Args:
        session: Database session.
        spec_id: Specification identifier.
        user_id: Database User.id (not keycloak_id) of the caller.

    Returns:
        The specification, with its tenant and publisher loaded.

    Raises:
        HTTPException: 404 if it does not exist or the caller may not see it.
    """
    from metaseed_hub.audience import visible_specs

    if not _is_uuid(spec_id):
        raise HTTPException(status_code=404, detail="Spec not found")
    spec = (
        await session.execute(
            select(Spec)
            .options(selectinload(Spec.tenant), selectinload(Spec.created_by))
            .where(Spec.id == spec_id, Spec.deleted_at.is_(None))
        )
    ).scalar_one_or_none()
    if spec is None:
        raise HTTPException(status_code=404, detail="Spec not found")
    visible = await session.scalar(
        select(Spec.id).where(Spec.id == spec_id, await visible_specs(session, user_id))
    )
    if visible is None and await role_of(session, resource_for("spec"), spec_id, user_id) is None:
        raise HTTPException(status_code=404, detail="Spec not found")
    return spec


def state_of(source: Any) -> SpecBuilderState:
    """The ``SpecBuilderState`` a draft or specification row holds.

    The one loader: the ``from_dict``-or-empty sequence was written eight
    times across the spec-builder routes, the REST spec routes and the MCP
    tools, and three copies is how one stops handling an empty row. An empty
    row is an empty state whose ``spec`` is None; callers decide whether that
    is an error for them.

    Args:
        source: A ``SpecDraft`` or ``Spec`` row, the ``spec_data`` mapping
            itself, or None for a row that holds nothing.

    Returns:
        The state, empty when the row holds nothing.
    """
    data = source if source is None or isinstance(source, dict) else source.spec_data
    try:
        return state_from_stored(data) if data else SpecBuilderState()
    except StoredSpecError as error:
        # A draft can be repaired by whoever may edit it; say where (#540).
        if isinstance(source, SpecDraft):
            error.repair_url = f"/hub/spec-builder/{source.id}"
        raise


async def load_state_for_draft(
    session: AsyncSession,
    draft_id: str,
    user_id: str,
) -> tuple[SpecBuilderState, SpecDraft]:
    """Load state from database for a specific draft.

    Args:
        session: Database session
        draft_id: Draft ID to load
        user_id: Database User.id (not keycloak_id) for access control

    Returns:
        Tuple of (SpecBuilderState, SpecDraft)

    Raises:
        HTTPException 404 if draft not found, 403 if not accessible
    """
    if not _is_uuid(draft_id):
        raise HTTPException(status_code=404, detail="Draft not found")
    result = await session.execute(
        select(SpecDraft).options(selectinload(SpecDraft.tenant)).where(SpecDraft.id == draft_id)
    )
    draft = result.scalar_one_or_none()

    if not draft:
        raise HTTPException(status_code=404, detail="Draft not found")

    if await get_draft_role(session, draft, user_id) is None:
        raise HTTPException(status_code=403, detail="Access denied to this draft")

    # The cache is only trusted while the stored row has not moved on. Another
    # worker (production runs two) has its own cache and writes straight to the
    # row, so serving a cached copy unchecked meant the next save rewrote the
    # whole spec_data from a stale copy and silently dropped that worker's edit.
    cached_state = state_cache.get(draft_id)
    if cached_state is not None and state_cache.revision(draft_id) == draft.updated_at:
        return cached_state, draft

    state = state_of(draft)

    state_cache.set(draft_id, state, revision=draft.updated_at)
    return state, draft


async def save_state_to_draft(
    session: AsyncSession,
    state: SpecBuilderState,
    draft: SpecDraft,
    expected_revision: datetime | None = _UNSET_REVISION,
) -> None:
    """Save state to an existing draft.

    Args:
        session: Database session.
        state: The state to persist; its spec replaces the draft's whole
            ``spec_data``.
        draft: The draft row to write.
        expected_revision: The ``updated_at`` the caller's state was read at.
            Defaults to the revision recorded when the state was cached, which
            is what the request handlers want. Pass ``None`` to say "I do not
            know", which is treated as a conflict whenever the row has moved.

    Raises:
        DraftConflictError: If the row changed since the state was read. Saving
            anyway would rewrite ``spec_data`` from an older copy and destroy
            the intervening edit while reporting success.
        ValueError: If the state holds no spec; there is nothing meaningful to
            persist and writing it would empty the draft.
        SpecNotSavedError: If the spec would not load again; the row is left
            as it was and the cached copy is dropped.
    """
    from sqlalchemy.orm.attributes import flag_modified

    if state.spec is None:
        raise ValueError("Cannot save a state with no spec")

    try:
        spec_data = checked_spec_data(state)
    except SpecNotSavedError:
        # The route changed the cached copy in place; the next read rebuilds
        # from the row, which still holds the last specification that loads.
        state_cache.pop(draft.id, None)
        raise

    if expected_revision is _UNSET_REVISION:
        expected_revision = state_cache.revision(draft.id)
    stored_revision = await _stored_revision(session, draft.id)
    if stored_revision is not None and expected_revision != stored_revision:
        # Drop the stale copy so the next read rebuilds from the row rather than
        # handing the same doomed state back.
        state_cache.pop(draft.id, None)
        raise DraftConflictError(draft.id)

    # A name is a label in a list; another draft holding it must not cost the
    # user this save. See free_draft_name.
    draft.name = await free_draft_name(
        session,
        user_id=draft.user_id,
        tenant_id=draft.tenant_id,
        wanted=state.spec.name or draft.name,
        version=state.spec.version,
        exclude_draft_id=draft.id,
    )
    draft.version = state.spec.version
    draft.spec_data = spec_data
    flag_modified(draft, "spec_data")
    if state.template_source:
        draft.template_source = f"{state.template_source[0]}:{state.template_source[1]}"

    await session.commit()
    await session.refresh(draft)
    state_cache.set(draft.id, state, revision=draft.updated_at)


async def _stored_revision(session: AsyncSession, draft_id: str) -> datetime | None:
    """Read and lock the draft row's ``updated_at``, or None if it is gone.

    ``FOR UPDATE`` holds the row until this transaction commits, so the
    compare-then-write in :func:`save_state_to_draft` is atomic: a second saver
    (another request, or the other production worker) blocks here until the
    first commits, then reads the new revision and its own expected revision no
    longer matches — a conflict instead of a lost overwrite. Without the lock
    both could read the same revision, both pass the check, and the later write
    silently discarded the earlier one.
    """
    result = await session.execute(
        select(SpecDraft.updated_at).where(SpecDraft.id == draft_id).with_for_update()
    )
    return result.scalar_one_or_none()


async def create_new_draft(
    session: AsyncSession,
    user_id: str,
    tenant_id: str,
    name: str,
    spec: ProfileSpec,
    template_source: tuple[str, str] | None = None,
    source_spec_id: str | None = None,
) -> SpecDraft:
    """Create a new draft in a tenant."""
    state = SpecBuilderState()
    state.spec = spec
    state.template_source = template_source

    draft = SpecDraft(
        user_id=user_id,
        tenant_id=tenant_id,
        source_spec_id=source_spec_id,
        name=name,
        version=spec.version,
        spec_data=checked_spec_data(state),
        template_source=(f"{template_source[0]}:{template_source[1]}" if template_source else None),
    )
    session.add(draft)
    await session.commit()
    await session.refresh(draft)

    # Tag the entry with the row revision, as every other cache write does;
    # an untagged entry never matches the revision check and is always stale.
    state_cache.set(draft.id, state, revision=draft.updated_at)
    return draft


async def delete_draft(session: AsyncSession, draft: SpecDraft) -> list[str]:
    """Remove a draft, unless datasets are built on it.

    The draft holds the specification those datasets validate against, so
    deleting it would leave them without one; they are reported instead and
    nothing is removed. The cached state goes with the row, or a later read in
    this process would serve a draft that no longer exists.

    The caller is responsible for authorization: this deletes whatever draft it
    is given.

    Args:
        session: The session to delete in.
        draft: The draft to remove.

    Returns:
        The names of the datasets still built on the draft. A non-empty list
        means nothing was deleted.
    """
    result = await session.execute(
        select(Dataset.name).where(Dataset.spec_draft_id == draft.id, Dataset.deleted_at.is_(None))
    )
    dependents = list(result.scalars().all())
    if dependents:
        return dependents

    draft_id = draft.id
    await session.delete(draft)
    await session.commit()
    state_cache.pop(draft_id, None)
    return []


@dataclass
class DraftContext:
    """Context for draft-specific route handlers.

    Encapsulates user context, draft, and builder state needed by endpoints.
    """

    builder: SpecBuilderState
    draft: SpecDraft
    user_id: str
    tenant_id: str

    @property
    def spec(self) -> ProfileSpec:
        """Get the spec, guaranteed to be non-None."""
        assert self.builder.spec is not None
        return self.builder.spec

    async def save(self, session: AsyncSession) -> None:
        """Save the current state to the draft."""
        await save_state_to_draft(session, self.builder, self.draft)


async def get_draft_context(
    request: Request,
    draft_id: str,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> DraftContext:
    """FastAPI dependency that loads and validates draft context.

    For mutating request methods (anything other than GET/HEAD) the caller
    must additionally hold an EDITOR or OWNER role on the draft, so a member
    shared as VIEWER can read every panel but cannot change the spec.

    Raises:
        HTTPException: 404 if the draft does not exist, 403 if the caller may
            not access it or holds only read access on a mutating request,
            400 if the draft holds no spec.
    """
    user_id, tenant_id = await get_user_context(request, session)
    builder, draft = await load_state_for_draft(session, draft_id, user_id)

    if request.method not in _READ_METHODS:
        await require_edit_role(session, draft, user_id)

    if builder.spec is None:
        raise HTTPException(status_code=400, detail="No spec in progress")

    return DraftContext(
        builder=builder,
        draft=draft,
        user_id=user_id,
        tenant_id=tenant_id,
    )


async def datasets_using_spec(session: AsyncSession, spec: Spec) -> list[str]:
    """Names of live datasets built on ``spec``, in any account.

    Datasets bind by profile name and version rather than by foreign key —
    ``spec_id`` is null on datasets created from a published spec — so matching
    on the id alone finds nothing. Published specs are hub-wide, so the search
    deliberately crosses tenants: the datasets at risk are usually not the
    publisher's own.
    """
    from metaseed_hub.models import Dataset

    result = await session.execute(
        select(Dataset.name).where(
            Dataset.deleted_at.is_(None),
            or_(
                Dataset.spec_id == spec.id,
                and_(Dataset.profile == spec.name, Dataset.version == spec.version),
            ),
        )
    )
    return list(result.scalars().all())


async def unpublish_spec(
    session: AsyncSession,
    spec: Spec,
    user_id: str,
) -> SpecDraft:
    """Withdraw a published spec and hand it back as a private draft.

    Publishing is one-way: it replaces an editable draft with an immutable
    published specification and deletes the draft, leaving no way back short of
    editing the database by hand. This is the way back.

    The spec is soft-deleted rather than erased, so it leaves every tenant-scoped
    query at once — the Specs page, the profile choices for a new dataset, the
    Explorer, and anyone it was shared with — while an administrator can still
    account for what existed. The specification itself is not lost: it returns as
    a draft owned by the caller, who can fix whatever was wrong and publish
    again.

    Args:
        session: Database session.
        spec: The published spec to withdraw. Caller must already have checked
            that this user may edit it.
        user_id: Who is unpublishing, and who owns the resulting draft.

    Returns:
        The private draft carrying the specification: the caller's existing
        draft of that name and version, its content replaced, or a new one.

    Raises:
        ValueError: If the spec holds no usable specification, in which case
            there is nothing to hand back and the withdrawal is not performed.
        SpecInUseError: If datasets are built on this specification. The check
            lives here rather than in the route so every caller is covered —
            the API and the MCP tools withdraw through this function too.
    """
    in_use = await datasets_using_spec(session, spec)
    if in_use:
        raise SpecInUseError(spec.name, spec.version, in_use)

    builder = state_of(spec)
    if builder.spec is None:
        raise ValueError(f"Spec {spec.id} holds no specification to restore")

    # Marked before create_new_draft commits, so the withdrawal and the draft
    # land in one transaction: a failure must not leave the spec visible with a
    # duplicate draft beside it, nor withdraw it with the work gone.
    spec.soft_delete()

    # The withdrawn version becomes the owner's draft of that name and version.
    # One already held there is replaced rather than joined by a renamed
    # ``<name>-2`` copy nobody asked for (hub #289).
    existing = (
        await session.execute(
            select(SpecDraft).where(
                SpecDraft.user_id == user_id,
                SpecDraft.tenant_id == spec.tenant_id,
                SpecDraft.name == spec.name,
                SpecDraft.version == builder.spec.version,
            )
        )
    ).scalar_one_or_none()
    if existing is None:
        return await create_new_draft(
            session,
            user_id=user_id,
            tenant_id=spec.tenant_id,
            name=spec.name,
            spec=builder.spec,
            source_spec_id=spec.id,
        )
    state = SpecBuilderState()
    state.spec = builder.spec
    existing.spec_data = checked_spec_data(state)
    existing.source_spec_id = spec.id
    await session.commit()
    await session.refresh(existing)
    state_cache.set(existing.id, state, revision=existing.updated_at)
    return existing


async def create_draft_at_a_free_name(
    session: AsyncSession,
    *,
    user_id: str,
    tenant_id: str,
    name: str,
    spec: ProfileSpec,
    template_source: tuple[str, str] | None = None,
    source_spec_id: str | None = None,
) -> SpecDraft:
    """Create a draft called ``name``, suffixed if the user already holds one.

    Forking, cloning and restoring a specification all want the draft named
    after it (the published row's name, or the template's), and the user may
    already hold a draft at that name and version: the second fork raised
    IntegrityError on the unique index. One place picks the free name (see
    ``free_draft_name``) and creates the draft, so none of the three can
    forget to.
    """
    name = await free_draft_name(
        session,
        user_id=user_id,
        tenant_id=tenant_id,
        wanted=name,
        version=spec.version,
    )
    return await create_new_draft(
        session,
        user_id=user_id,
        tenant_id=tenant_id,
        name=name,
        spec=spec,
        template_source=template_source,
        source_spec_id=source_spec_id,
    )


async def free_draft_name(
    session: AsyncSession,
    *,
    user_id: str,
    tenant_id: str,
    wanted: str,
    version: str,
    exclude_draft_id: str | None = None,
) -> str:
    """Return a draft name ``user_id`` can hold at ``version``, suffixed if taken.

    A draft is one name at one version per user
    (``uq_spec_drafts_tenant_user_name_version``), and a draft's row name and
    version are rewritten from its spec on every save. Two drafts whose specs
    share both therefore collided, and the IntegrityError took down saving,
    deleting a field, and importing alike -- leaving the draft unsavable. A
    name is a label in a list; losing someone's edit to a clash between two
    labels is the wrong trade.

    The suffix is the draft's own id, not a counter, so it is the same on every
    save. A counter would have to re-derive itself each time and would walk
    ``-2``, ``-3``, ``-4`` as the draft was saved again.

    Args:
        session: Database session.
        user_id: Database ``User.id`` of the owner.
        tenant_id: Tenant the draft belongs to.
        wanted: The preferred name.
        version: The version the draft will carry; a name is only taken at it.
        exclude_draft_id: The draft being saved, whose own name is not a clash.

    Returns:
        ``wanted`` when it is free at ``version``, otherwise ``wanted-<short id>``.
    """
    result = await session.execute(
        select(SpecDraft.id, SpecDraft.name).where(
            SpecDraft.user_id == user_id,
            SpecDraft.tenant_id == tenant_id,
            SpecDraft.version == version,
        )
    )
    taken = {name for draft_id, name in result.all() if draft_id != exclude_draft_id}
    if wanted not in taken:
        return wanted
    if exclude_draft_id:
        return f"{wanted}-{exclude_draft_id.split('-')[0]}"
    # No draft to key the suffix to yet (a create): fall back to a counter,
    # which is stable because the row does not exist to be renamed again.
    suffix = 2
    while f"{wanted}-{suffix}" in taken:
        suffix += 1
    return f"{wanted}-{suffix}"
