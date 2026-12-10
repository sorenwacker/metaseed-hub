"""Loading and persisting a dataset's AppState (facade + entity tree)."""

import logging
from typing import TYPE_CHECKING, Any

from sqlalchemy.ext.asyncio import AsyncSession

from metaseed_hub.models import Dataset, DatasetVersion, User
from metaseed_hub.ui.helpers.tree import serialize_tree
from metaseed_hub.ui.metaseed_ui import AppState

if TYPE_CHECKING:
    from collections.abc import Callable

    from metaseed import MetaseedClient, SkippedNode

    from metaseed_hub.auth import TokenUser

logger = logging.getLogger("metaseed_hub")


def _client_from_spec_data(raw_data: dict[str, Any]) -> "MetaseedClient":
    """Build a client from stored spec data, unwrapping SpecBuilderState.

    Both spec drafts and published specs store ``spec_data`` that may be in
    SpecBuilderState format with the ProfileSpec nested under a ``"spec"`` key.

    Args:
        raw_data: The stored ``spec_data`` payload.

    Returns:
        MetaseedClient built from the contained ProfileSpec data.
    """
    from metaseed import MetaseedClient

    from metaseed_hub.ui.spec_builder.state import dict_to_spec

    if isinstance(raw_data, dict) and "spec" in raw_data:
        raw_data = raw_data["spec"]
    # Through the hub's one reader of stored specs, so a refusal names the
    # entity and field rather than Pydantic's location path.
    return MetaseedClient.from_spec(dict_to_spec(raw_data))


def _has_stored_entities(data: dict[str, Any] | None) -> bool:
    """Report whether a stored payload contains entities that a save could lose.

    Args:
        data: The stored ``dataset.data`` payload.

    Returns:
        True if the payload holds a non-empty ``tree`` or flat ``entities`` list.
    """
    if not data:
        return False
    return bool(data.get("tree") or data.get("entities"))


async def ensure_dataset_facade(
    dataset: Dataset,
    session: AsyncSession,
    on_skip: "Callable[[SkippedNode], None] | None" = None,
    require_client: bool = False,
) -> AppState:
    """Load a dataset into an AppState whose facade holds the stored entities.

    This is the single load path: the facade is the source of truth for entity
    data, so every loaded state must carry one. For datasets using
    database-stored specs (spec_draft_id or spec_id), the spec is loaded and a
    MetaseedClient is created with from_spec(); built-in profiles get a
    standard client.

    The payload is loaded with ``MetaseedClient.load(..., on_skip=...)``, which
    reconstructs entities permissively (``skip_validation``), so incomplete
    drafts and legacy payloads load without loss, and drops -- rather than
    fails on -- a node the profile cannot place. Every drop is logged with the
    dataset id and passed to ``on_skip``: a dropped node is absent from the
    facade, so the next save deletes it from storage, which callers that report
    to a user or an agent must be able to say (see
    ``metaseed_hub.ui.helpers.load_report``).

    Args:
        dataset: Dataset model with profile, version, and optional spec ids.
        session: Database session for loading spec drafts.
        on_skip: Called once per dropped node. Optional: omitting it changes
            nothing about the load, only whether the caller hears about the
            drops, which are logged either way.

    Returns:
        AppState with facade ready to use.

    Raises:
        DatasetDataLoadError: If the dataset holds entity data that could not
            be loaded. This must propagate: returning an empty state instead
            would let the next save overwrite the stored entity tree.
    """
    from metaseed import MetaseedClient

    from metaseed_hub.models import Spec, SpecDraft

    # Always load fresh from database - no caching
    state = AppState()
    state.profile = dataset.profile
    state.version = dataset.version

    client: MetaseedClient | None = None
    # Why the client could not be built. Reported with the refusal below: on its
    # own "no client" says a dataset will not open but not what to fix, and the
    # cause (a profile version that no longer exists, a draft with no spec data)
    # is exactly what the owner needs to hear.
    load_failure: str | None = None
    # The Repair page of a draft the installed metaseed refuses (metaseed #540).
    repair_url: str | None = None

    from metaseed_hub.ui.spec_builder.state import StoredSpecError
    from metaseed_hub.ui.spec_builder.versioning import SpecVersionError

    # Load spec from database FIRST if dataset uses a user-defined spec
    if dataset.spec_draft_id:
        try:
            spec_draft = await session.get(SpecDraft, dataset.spec_draft_id)
            if spec_draft and spec_draft.spec_data:
                client = _client_from_spec_data(spec_draft.spec_data)
                state.facade = client.facade
                # Update state.profile to match facade's lowercased version
                state.profile = state.facade.profile
                logger.debug(f"Loaded draft spec for dataset {dataset.id}: {dataset.profile}")
            else:
                load_failure = f"its draft specification {dataset.spec_draft_id} holds no spec data"
                logger.warning(
                    f"No spec data found for dataset {dataset.id} "
                    f"spec_draft_id={dataset.spec_draft_id}"
                )
        except (StoredSpecError, SpecVersionError) as e:
            load_failure = f"its specification no longer meets the current rules: {e}"
            repair_url = f"/hub/spec-builder/{dataset.spec_draft_id}"
            logger.warning(f"Draft spec of dataset {dataset.id} is refused: {e}")
        except Exception as e:
            load_failure = f"its draft specification could not be loaded: {e}"
            logger.error(f"Failed to load spec for dataset {dataset.id}: {e}")
            # Don't re-raise - let downstream code handle missing facade
    elif dataset.spec_id:
        # Created from a published specification. Loaded even if the spec has
        # since been withdrawn: the dataset was built against it and must keep
        # opening and validating, which is why the foreign key is SET NULL
        # rather than CASCADE.
        try:
            published = await session.get(Spec, dataset.spec_id)
            if published and published.spec_data:
                client = _client_from_spec_data(published.spec_data)
                state.facade = client.facade
                state.profile = state.facade.profile
            else:
                load_failure = f"its published specification {dataset.spec_id} holds no spec data"
                logger.warning(f"No spec data for dataset {dataset.id} spec_id={dataset.spec_id}")
        except Exception as e:
            load_failure = f"its published specification could not be loaded: {e}"
            logger.error(f"Failed to load published spec for dataset {dataset.id}: {e}")
    else:
        # Built-in profile: create standard client
        try:
            client = MetaseedClient(dataset.profile, dataset.version)
            state.facade = client.facade
        except Exception as e:
            load_failure = f"profile {dataset.profile} {dataset.version} could not be loaded: {e}"
            logger.error(f"Failed to load profile {dataset.profile}: {e}")

    # Load entities into the facade's internal store using client.load().
    # A failure here must raise, not fall through to an empty state: mutation
    # routes save the facade's contents, so an empty state would overwrite the
    # stored entity tree on the next save.
    # ``require_client``: a WRITER cannot operate facade-less — it would have
    # nothing to create entities against — while a viewer may open the dataset
    # to be told why it is broken. The client demand extends to writers of
    # EMPTY datasets too; the entity load below stays gated on stored
    # entities, since a metadata-only payload holds nothing to load.
    holds_entities = _has_stored_entities(dataset.data)
    if holds_entities or require_client:
        from metaseed_hub.ui.services.exceptions import DatasetDataLoadError

        if client is None:
            reason = load_failure or "no specification is recorded for it"
            raise DatasetDataLoadError(
                f"No client for dataset {dataset.id}; cannot load its stored "
                f"entities because {reason}",
                user_message=(
                    f"This dataset's schema could not be loaded because {reason}. "
                    "Editing is disabled to protect the stored data."
                ),
                repair_url=repair_url,
            )

    if holds_entities:
        assert client is not None  # guaranteed by the refusal above

        def report(skip: "SkippedNode") -> None:
            """Log a dropped node, then hand it to the caller if one is listening."""
            logger.warning(
                "Dataset %s: skipped a stored %s node (%s), dropping %d node(s) below it",
                dataset.id,
                skip.entity_type or "untyped",
                skip.reason,
                skip.descendants_dropped,
            )
            if on_skip is not None:
                on_skip(skip)

        try:
            count = client.load(dataset.data, on_skip=report)
            logger.debug(f"Loaded {count} entities for dataset {dataset.id}")
        except Exception as e:
            logger.error(f"Failed to load entities for dataset {dataset.id}: {e}")
            raise DatasetDataLoadError(
                f"Failed to load entities for dataset {dataset.id}: {e}",
                user_message="The stored entities for this dataset could not be "
                "loaded. Editing is disabled to protect the stored data.",
            ) from e
        # Invalidate AppState cache to rebuild from facade
        state.invalidate_cache()

    return state


async def ensure_dataset_facade_for_write(dataset: Dataset, session: AsyncSession) -> AppState:
    """The load path for a route that will save what it loaded.

    Saving serializes the loaded facade, so a node the permissive load dropped
    is deleted from storage by the very next save. Reads may tolerate that;
    a route that writes may not, and this raises the same 409 refusal that
    ``get_dataset_state_for_mutation`` gives every cell edit — three import
    routes reached around that dependency and silently deleted whatever had
    not loaded.

    Args:
        dataset: Dataset model with profile, version, and optional spec ids.
        session: Database session for loading spec drafts.

    Returns:
        AppState with facade ready to use, holding every stored node.

    Raises:
        HTTPException: 409 naming the unloadable nodes and the way through.
    """
    from fastapi import HTTPException
    from sqlalchemy import inspect

    from metaseed_hub.ui.helpers.load_report import (
        BROWSER_WAY_THROUGH,
        unloadable_node_refusal,
    )

    # Serialise writers first, so what loads below is what the previous writer
    # committed. The REST API's payload check loads a transient row that is
    # never stored; there is no row to lock.
    if inspect(dataset).persistent:
        await lock_dataset_for_write(session, dataset)

    skipped: list[SkippedNode] = []
    state = await ensure_dataset_facade(
        dataset, session, on_skip=skipped.append, require_client=True
    )
    if skipped:
        raise HTTPException(
            status_code=409,
            detail=unloadable_node_refusal(skipped, BROWSER_WAY_THROUGH),
        )
    return state


async def lock_dataset_for_write(session: AsyncSession, dataset: Dataset) -> None:
    """Hold the dataset row until this transaction ends, then re-read it.

    Every mutation is a read-modify-write of the whole stored tree. Without the
    lock, two requests that arrived together loaded the same state and the
    later write replaced the earlier one; both also numbered their version from
    the same base, so the second insert failed on ``uq_dataset_versions_number``
    and its edit was lost. ``FOR UPDATE`` blocks a second writer here until the
    first commits; the refresh then loads what the first wrote, because the row
    was selected without the lock before this point. Reads never take it.

    Args:
        session: The request's session; the lock lasts until it commits or closes.
        dataset: A persisted dataset.
    """
    from sqlalchemy import select

    await session.execute(select(Dataset.id).where(Dataset.id == dataset.id).with_for_update())
    await session.refresh(dataset)


async def record_version(
    session: AsyncSession, dataset: Dataset, data: dict[str, Any], created_by_id: str | None
) -> DatasetVersion:
    """Add the next version of ``dataset``, holding ``data``, without committing.

    Numbered ``max + 1``, which is safe only under the row lock every writer
    holds. This is the one place a ``DatasetVersion`` is constructed, so the
    numbering cannot be copied somewhere the lock is not.

    Args:
        session: Database session; the caller commits.
        dataset: The dataset the version belongs to.
        data: The stored envelope the version holds.
        created_by_id: Database id of the author, or None.

    Returns:
        The pending version.
    """
    from sqlalchemy import func, select

    result = await session.execute(
        select(func.coalesce(func.max(DatasetVersion.version_number), 0)).where(
            DatasetVersion.dataset_id == dataset.id
        )
    )
    version = DatasetVersion(
        dataset_id=dataset.id,
        version_number=(result.scalar() or 0) + 1,
        data=data,
        created_by_id=created_by_id,
        spec_name=dataset.profile,
        spec_version=dataset.version,
    )
    session.add(version)
    return version


async def load_payload_for_write(
    dataset: Dataset, payload: dict[str, Any], session: AsyncSession
) -> AppState:
    """The state a payload loads into under the dataset's profile, ready to save.

    For a write whose contents come from outside the stored row -- a REST
    ``PATCH``, a version being restored, an agent's ``save_dataset`` -- the
    payload is loaded into a transient copy of the row, so the same refusal
    the browser gets for a node the profile cannot place applies, and nothing
    is stored that cannot be loaded back. The caller then hands the state to
    :func:`save_dataset_state` with the real row.

    Args:
        dataset: The row the state will be saved to, for its profile and specs.
        payload: The stored envelope or flat entity list to load.
        session: Database session, for draft and published specs.

    Returns:
        The loaded AppState.

    Raises:
        HTTPException: 409 naming the nodes that could not be placed.
        DatasetDataLoadError: If the payload cannot be loaded at all.
    """
    import copy

    # A fresh transient row, not a copy of ``dataset``: copying a mapped
    # instance shares its ORM state. The load rewrites nested dicts into model
    # objects in place, so it works on a deep copy and the caller's payload is
    # kept as it was.
    proposed = Dataset(
        tenant_id=dataset.tenant_id,
        profile=dataset.profile,
        version=dataset.version,
        spec_id=dataset.spec_id,
        spec_draft_id=dataset.spec_draft_id,
        data=copy.deepcopy(payload),
    )
    return await ensure_dataset_facade_for_write(proposed, session)


async def _latest_version_holds(
    session: AsyncSession, dataset: Dataset, data: dict[str, Any]
) -> bool:
    """Whether the newest recorded version already holds ``data``."""
    from sqlalchemy import select

    latest = (
        await session.execute(
            select(DatasetVersion.data)
            .where(DatasetVersion.dataset_id == dataset.id)
            .order_by(DatasetVersion.version_number.desc())
            .limit(1)
        )
    ).scalar_one_or_none()
    return latest == data


async def save_dataset_state(
    session: AsyncSession,
    dataset: Dataset,
    state: AppState,
    user: "TokenUser | User | None" = None,
    *,
    max_bytes: int | None = None,
) -> None:
    """Save AppState entity tree to database and create a version.

    The only writer of ``dataset.data``: every path that changes a dataset
    loads what it wants stored into a state and hands it here, so the stored
    form, the specification stamp and the version history cannot differ by
    interface. When the contents change and no version row holds the previous
    contents -- written before this rule existed, or by a path that once
    wrote the column itself -- they are recorded first, so no state is lost.

    Args:
        session: Database session.
        dataset: Dataset model to update.
        state: AppState with entity tree to save.
        user: The acting user — a request's ``TokenUser`` or the MCP layer's
            database ``User``; only ``keycloak_id`` is read, which both carry.
            When given, the created version records them as author
            (``created_by_id``). Optional so background/non-request callers
            can still persist without authorship.
        max_bytes: Refuse, before anything is written, a serialized envelope
            larger than this; an agent can generate a lot of text.

    Raises:
        ValueError: If the envelope exceeds ``max_bytes``.
    """
    import json

    from sqlalchemy import select
    from sqlalchemy.orm.attributes import flag_modified

    from metaseed_hub.ui.helpers.spec_hash import dataset_spec_hash, stamp_spec_hash

    # Stamped here rather than inside serialize_tree: the hash comes from the
    # database row, and serialize_tree only has the in-memory facade.
    new_data = stamp_spec_hash(serialize_tree(state), await dataset_spec_hash(session, dataset))
    if max_bytes is not None:
        size = len(json.dumps(new_data).encode())
        if size > max_bytes:
            raise ValueError(
                f"That edit takes the dataset to {size} bytes; the limit is {max_bytes}."
            )

    # Resolve the acting user's database id for version authorship.
    created_by_id: str | None = None
    if user is not None:
        db_user = (
            await session.execute(select(User).where(User.keycloak_id == user.keycloak_id))
        ).scalar_one_or_none()
        created_by_id = db_user.id if db_user else None

    if new_data != dataset.data:
        if _has_stored_entities(dataset.data) and not await _latest_version_holds(
            session, dataset, dataset.data
        ):
            await record_version(session, dataset, dataset.data, created_by_id)
        await record_version(session, dataset, new_data, created_by_id)

    dataset.data = new_data
    flag_modified(dataset, "data")
    session.add(dataset)
    await session.commit()
    await session.refresh(dataset)
