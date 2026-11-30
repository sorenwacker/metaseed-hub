"""Publishing a dataset as a release, and reading releases back.

A release is a frozen copy of a dataset, with the specification it validated
against, published to a collaboration or to every user of the hub. The
working dataset is not changed. See docs/datasets/publishing.md.
"""

from __future__ import annotations

import hashlib
import json
import re
from typing import TYPE_CHECKING, Any

from metaseed.provenance import normalize_license
from sqlalchemy import func, select

from metaseed_hub.audience import EVERYONE, audience_for_publisher, audience_label, visible_to
from metaseed_hub.collaborations import NotInCollaborationError
from metaseed_hub.dataset_events import record_event
from metaseed_hub.dataset_origin import creators_of, license_of
from metaseed_hub.models import DatasetRelease, DatasetVersion, Spec, User

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

    from metaseed_hub.models import Dataset

_ORCID = re.compile(r"^(?:https?://orcid\.org/)?(\d{4}-\d{4}-\d{4}-\d{3}[\dX])$")
# The keys of a stored tree node that are the hub's own bookkeeping, not content.
_NODE_BOOKKEEPING = {"id", "label"}


class PublicationRefusedError(Exception):
    """A release was not written; the message says why and what to do."""


def _canonical_nodes(nodes: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [
        {
            **{k: v for k, v in node.items() if k not in _NODE_BOOKKEEPING and k != "children"},
            "children": _canonical_nodes(node.get("children") or []),
        }
        for node in nodes
    ]


def canonical_json(data: dict[str, Any]) -> bytes:
    """The release's entity tree as canonical JSON, the bytes its hash is taken over.

    Sorted keys, no insignificant whitespace, UTF-8, with the identifiers and
    labels the hub assigns to nodes left out, so the same entities with the
    same values give the same bytes whoever published them and when.

    Args:
        data: A stored dataset payload, ``{profile, version, tree}``.
    """
    return json.dumps(
        _canonical_nodes(data.get("tree") or []),
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    ).encode("utf-8")


def content_hash(data: dict[str, Any]) -> str:
    """The ``sha256:`` digest identifying a release's content: of :func:`canonical_json`."""
    return "sha256:" + hashlib.sha256(canonical_json(data)).hexdigest()


def _curators(curators: list[dict[str, str]]) -> list[dict[str, str]]:
    """The curators given, blanks dropped, ORCID iDs reduced to their digits."""
    kept: list[dict[str, str]] = []
    for curator in curators:
        name = (curator.get("name") or "").strip()
        if not name:
            continue
        orcid = (curator.get("orcid") or "").strip()
        match = _ORCID.match(orcid)
        if orcid and match is None:
            raise PublicationRefusedError(
                f"{orcid} is not an ORCID iD; give it as 0000-0000-0000-0000, or leave it empty."
            )
        kept.append({"name": name, "orcid": match.group(1) if match else ""})
    if not kept:
        raise PublicationRefusedError("Name at least one curator: who prepared this release.")
    return kept


async def _require_readable_specification(
    session: AsyncSession, dataset: Dataset, audience: str | None
) -> None:
    """Refuse an audience that could not open the dataset's specification."""
    if dataset.spec_draft_id:
        raise PublicationRefusedError(
            "This dataset follows a draft specification, which nobody else can open. "
            "Publish the specification first."
        )
    if not dataset.spec_id:
        return  # a built-in profile, which every user of the hub has
    spec = await session.get(Spec, dataset.spec_id)
    spec_audience = spec.audience_urn if spec is not None else EVERYONE
    if spec_audience is not EVERYONE and spec_audience != audience:
        raise PublicationRefusedError(
            f"This dataset follows a specification published to "
            f"{audience_label(spec_audience)} only, so a release can be published to "
            f"{audience_label(spec_audience)} only."
        )


async def _live_release_with_hash(
    session: AsyncSession, dataset_id: str, digest: str
) -> DatasetRelease | None:
    return (
        await session.execute(
            select(DatasetRelease).where(
                DatasetRelease.dataset_id == dataset_id,
                DatasetRelease.content_hash == digest,
                DatasetRelease.withdrawn_at.is_(None),
            )
        )
    ).scalar_one_or_none()


async def _version_number_holding(session: AsyncSession, dataset: Dataset) -> int | None:
    """The number of the latest version, when it holds what the dataset holds."""
    latest = (
        await session.execute(
            select(DatasetVersion)
            .where(DatasetVersion.dataset_id == dataset.id)
            .order_by(DatasetVersion.version_number.desc())
            .limit(1)
        )
    ).scalar_one_or_none()
    return latest.version_number if latest is not None and latest.data == dataset.data else None


async def publish(
    session: AsyncSession,
    dataset: Dataset,
    *,
    actor_id: str,
    audience_urn: str | None,
    curators: list[dict[str, str]],
    license_choice: str | None,
    note: str | None,
    personal_data_checked: bool,
) -> DatasetRelease:
    """Publish what the dataset holds now as its next release, without committing.

    The caller has established that ``actor_id`` owns the dataset.

    Args:
        session: Database session; the caller commits.
        dataset: The dataset to release.
        actor_id: The person publishing.
        audience_urn: A collaboration URN, or empty for everyone.
        curators: ``name`` and optional ``orcid`` of each person who prepared it.
        license_choice: The license the publisher chose; ignored when the
            dataset's origin fixes one.
        note: The release note, if any.
        personal_data_checked: Whether the publisher confirmed the release
            holds no personal data its audience should not see.

    Raises:
        PublicationRefusedError: With the reason, when nothing was written.
    """
    from metaseed_hub.ui.helpers.dataset_state import ensure_dataset_facade
    from metaseed_hub.ui.helpers.spec_hash import dataset_profile_spec
    from metaseed_hub.ui.helpers.validation_report import validation_issues

    if not personal_data_checked:
        raise PublicationRefusedError(
            "Confirm that the release contains no personal data its audience should not see."
        )
    credited = _curators(curators)
    if not (dataset.data or {}).get("tree"):
        raise PublicationRefusedError(
            "This dataset has no entities, so there is nothing to release."
        )
    try:
        audience = await audience_for_publisher(session, actor_id, audience_urn)
    except NotInCollaborationError as refused:
        raise PublicationRefusedError(str(refused)) from refused
    # Before validating: these need no load, and a draft specification may
    # hold nothing a load could use.
    await _require_readable_specification(session, dataset, audience)
    issues = await validation_issues(await ensure_dataset_facade(dataset, session))
    if issues:
        raise PublicationRefusedError(
            f"Validation reports {len(issues)} problem{'s' if len(issues) != 1 else ''}. "
            "Fix what Validate reports and publish again."
        )

    license_text = license_of(dataset.origin) or normalize_license(license_choice)
    if license_text is None:
        raise PublicationRefusedError(
            "Give the license as an SPDX identifier such as CC-BY-4.0, or as a link to the terms."
        )
    digest = content_hash(dataset.data)
    existing = await _live_release_with_hash(session, dataset.id, digest)
    if existing is not None:
        raise PublicationRefusedError(
            f"Release {existing.release_number} already holds exactly this content. "
            "Change its audience instead."
        )
    spec = await dataset_profile_spec(session, dataset)
    if spec is None:
        raise PublicationRefusedError("The dataset's specification could not be loaded.")

    number = (
        await session.scalar(
            select(func.max(DatasetRelease.release_number)).where(
                DatasetRelease.dataset_id == dataset.id
            )
        )
        or 0
    ) + 1
    release = DatasetRelease(
        dataset_id=dataset.id,
        tenant_id=dataset.tenant_id,
        release_number=number,
        name=dataset.name,
        profile=dataset.profile,
        version=dataset.version,
        data=dataset.data,
        content_hash=digest,
        dataset_version_number=await _version_number_holding(session, dataset),
        spec_name=spec.name,
        spec_version=spec.version,
        spec_hash=spec.content_hash,
        spec_data=spec.model_dump(mode="json"),
        origin=dataset.origin,
        audience_urn=audience,
        # Nobody becomes an author of someone else's data by publishing it.
        creators=creators_of(dataset.origin) or credited,
        curators=credited,
        license=license_text,
        release_note=(note or "").strip() or None,
        created_by_id=actor_id,
    )
    # Computed once: a release cannot change, and the catalogue reads it
    # without opening the data.
    from metaseed_hub.public_records import record_fields

    release.record = record_fields(release)
    session.add(release)
    await session.flush()
    await record_event(
        session,
        dataset.id,
        "published",
        actor_id,
        {"release_id": release.id, "release_number": number, "audience_urn": audience},
    )
    if audience is not None:  # a collaboration; EVERYONE tells nobody
        from metaseed_hub.notifications import RELEASE, collaboration_reached

        await collaboration_reached(session, RELEASE, release.id, actor_id=actor_id, urn=audience)
    return release


async def _entitled(session: AsyncSession, user_id: str) -> set[str]:
    from metaseed_hub.collaborations import entitled_urns_of

    return await entitled_urns_of(session, user_id)


async def visible_releases(session: AsyncSession, user_id: str) -> list[DatasetRelease]:
    """The live releases ``user_id`` may see, newest first.

    The audience is read from the membership recorded at the person's last
    sign-in, as for specifications.
    """
    result = await session.execute(
        select(DatasetRelease)
        .where(
            DatasetRelease.withdrawn_at.is_(None),
            visible_to(await _entitled(session, user_id), DatasetRelease.audience_urn),
        )
        .order_by(DatasetRelease.created_at.desc())
    )
    return list(result.scalars().all())


async def release_for_viewer(
    session: AsyncSession, release_id: str, user_id: str
) -> DatasetRelease | None:
    """The release, when ``user_id`` is in its audience; None otherwise."""
    release = await session.get(DatasetRelease, release_id)
    if release is None:
        return None
    if release.audience_urn is EVERYONE or release.created_by_id == user_id:
        return release
    if release.audience_urn in await _entitled(session, user_id):
        return release
    return None


async def audience_size(session: AsyncSession, urn: str | None) -> int:
    """How many people an audience reaches: a collaboration's members, or every user."""
    if urn is None:  # EVERYONE
        return int(await session.scalar(select(func.count(User.id))) or 0)
    from metaseed_hub.collaborations import users_entitled_to

    return len(await users_entitled_to(session, urn))


def short_hash(release: DatasetRelease) -> str:
    """The hash as shown: ``sha256:`` and its first twelve digits."""
    return release.content_hash[:19]


def citation(release: DatasetRelease) -> str:
    """The release's citation, without its link.

    *Creators (year). Dataset name, release N (sha256:…). Metaseed Hub.*; for
    an imported dataset or a copy, *Derived from …* and *Curated by …* follow
    the hash.
    """
    names = ", ".join(c["name"] for c in release.creators)
    text = (
        f"{names} ({release.created_at:%Y}). {release.name}, release {release.release_number} "
        f"({short_hash(release)})."
    )
    origin = release.origin or {}
    if origin.get("kind") == "repository":
        text += f" Derived from {origin.get('repository')} {origin.get('identifier')}."
    elif origin.get("kind") == "release":
        text += (
            f" Derived from {origin.get('dataset_name')}, release {origin.get('release_number')}"
            f" ({str(origin.get('content_hash'))[:19]})."
        )
    if creators_of(origin) is not None:
        text += " Curated by " + ", ".join(c["name"] for c in release.curators) + "."
    return text + " Metaseed Hub."


async def may_manage(session: AsyncSession, release: DatasetRelease, user_id: str) -> bool:
    """Whether ``user_id`` may change the release's audience or withdraw it.

    Its author and the owners of its dataset may.
    """
    from metaseed_hub.sharing import Role, resource_for, role_of

    if release.created_by_id == user_id:
        return True
    return (
        await role_of(session, resource_for("dataset"), release.dataset_id, user_id) is Role.OWNER
    )


def _widens(old: str | None, new: str | None) -> bool:
    """Whether moving the audience from ``old`` to ``new`` reaches anyone new."""
    return old is not EVERYONE and new != old


async def change_audience(
    session: AsyncSession,
    release: DatasetRelease,
    *,
    actor_id: str,
    audience_urn: str | None,
    personal_data_checked: bool,
) -> None:
    """Move a live release to another audience, without committing.

    The caller has established that ``actor_id`` may manage it.

    Raises:
        PublicationRefusedError: When the audience was not changed.
    """
    from metaseed_hub.models import Dataset

    try:
        audience = await audience_for_publisher(session, actor_id, audience_urn)
    except NotInCollaborationError as refused:
        raise PublicationRefusedError(str(refused)) from refused
    if _widens(release.audience_urn, audience) and not personal_data_checked:
        raise PublicationRefusedError(
            "Confirm that the release contains no personal data its new audience should not see."
        )
    dataset = await session.get(Dataset, release.dataset_id)
    if dataset is not None:
        await _require_readable_specification(session, dataset, audience)
    previous = release.audience_urn
    release.audience_urn = audience
    await record_event(
        session,
        release.dataset_id,
        "audience_changed",
        actor_id,
        {
            "release_id": release.id,
            "release_number": release.release_number,
            "from": previous,
            "to": audience,
        },
    )


async def unpublish(
    session: AsyncSession, release: DatasetRelease, *, actor_id: str, reason: str
) -> None:
    """Withdraw a release, keeping its record, without committing.

    The caller has established that ``actor_id`` may manage it.

    Raises:
        PublicationRefusedError: When no reason is given.
    """
    from datetime import UTC, datetime

    reason = reason.strip()
    if not reason:
        raise PublicationRefusedError(
            "Say why the release is withdrawn; its audience is shown the reason."
        )
    release.withdrawn_at = datetime.now(UTC)
    release.withdrawn_by_id = actor_id
    release.withdrawal_reason = reason
    await record_event(
        session,
        release.dataset_id,
        "unpublished",
        actor_id,
        {"release_id": release.id, "release_number": release.release_number, "reason": reason},
    )


def release_origin(release: DatasetRelease) -> dict[str, Any]:
    """The origin of a dataset copied from ``release``."""
    return {
        "kind": "release",
        "release_id": release.id,
        "dataset_name": release.name,
        "release_number": release.release_number,
        "content_hash": release.content_hash,
        "license": release.license,
        "creators": release.creators,
    }


async def live_release_numbers(session: AsyncSession, dataset_id: str) -> list[int]:
    """The numbers of the dataset's releases that are still published."""
    result = await session.execute(
        select(DatasetRelease.release_number)
        .where(DatasetRelease.dataset_id == dataset_id, DatasetRelease.withdrawn_at.is_(None))
        .order_by(DatasetRelease.release_number)
    )
    return list(result.scalars().all())


class DatasetHasReleasesError(Exception):
    """A dataset with a published release was not deleted."""


async def refuse_deletion_with_releases(session: AsyncSession, dataset_id: str) -> None:
    """Refuse to delete a dataset while any of its releases is published.

    A release without its working dataset would have nobody left who may
    withdraw it. Every delete path calls this: the web interface, the REST
    API and the MCP tool.

    Raises:
        DatasetHasReleasesError: Naming the releases to unpublish first.
    """
    numbers = await live_release_numbers(session, dataset_id)
    if numbers:
        named = ", ".join(f"release {n}" for n in numbers)
        raise DatasetHasReleasesError(
            f"This dataset has published releases ({named}). Unpublish them before deleting it."
        )


async def previous_release(session: AsyncSession, release: DatasetRelease) -> DatasetRelease | None:
    """The latest still-published release of the same dataset before this one."""
    return (
        await session.execute(
            select(DatasetRelease)
            .where(
                DatasetRelease.dataset_id == release.dataset_id,
                DatasetRelease.release_number < release.release_number,
                DatasetRelease.withdrawn_at.is_(None),
            )
            .order_by(DatasetRelease.release_number.desc())
            .limit(1)
        )
    ).scalar_one_or_none()


async def newer_release(
    session: AsyncSession, release: DatasetRelease, user_id: str
) -> DatasetRelease | None:
    """The newest release of the same dataset after this one that ``user_id`` may see."""
    candidates = await session.execute(
        select(DatasetRelease)
        .where(
            DatasetRelease.dataset_id == release.dataset_id,
            DatasetRelease.release_number > release.release_number,
            DatasetRelease.withdrawn_at.is_(None),
            visible_to(await _entitled(session, user_id), DatasetRelease.audience_urn),
        )
        .order_by(DatasetRelease.release_number.desc())
        .limit(1)
    )
    return candidates.scalar_one_or_none()


def release_client(release: DatasetRelease) -> Any:
    """A client holding the release's entities under the specification it kept."""
    from metaseed import MetaseedClient

    client = MetaseedClient.from_spec(release.spec_data)
    client.load(release.data)
    return client
