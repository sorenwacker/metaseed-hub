"""Public DCAT records of releases published to Everyone, and the paged catalogue.

A record describes a release so that it can be found outside the hub; the data
stays behind the sign-in. It holds the release's identity, citation, license and
provenance, the operator as publisher and contact, and from the data only the
values of the fields the specification marks as description, keyword or theme.
See docs/datasets/publishing.md, *Public record* and *The catalogue*.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from typing import TYPE_CHECKING, Any

from sqlalchemy import and_, func, or_, select

from metaseed_hub.audience import EVERYONE
from metaseed_hub.config import get_settings
from metaseed_hub.models import DatasetRelease

if TYPE_CHECKING:
    from metaseed.dcat import DcatAgent, DcatCatalog, DcatContactPoint, DcatDataset
    from sqlalchemy.ext.asyncio import AsyncSession

#: Records per catalogue page.
PAGE_SIZE = 100

#: ``dct:accessRights`` of every record: the data needs a hub account.
RESTRICTED = "http://publications.europa.eu/resource/authority/access-right/RESTRICTED"

#: A release's link from its id.
LinkFor = Callable[[str], str]


def has_public_record(release: DatasetRelease) -> bool:
    """Whether the release is published to Everyone, withdrawn or not."""
    return release.audience_urn is EVERYONE


def record_fields(release: DatasetRelease) -> dict[str, Any]:
    """The part of the record taken from the release's data.

    Resolved under the specification the release kept, so a release of a
    specification published in the hub resolves as well as a built-in one.
    """
    from metaseed.dcat.resolver import build_dcat_dataset_from_entities
    from metaseed.specs.schema import ProfileSpec

    from metaseed_hub.releases import release_client

    spec = ProfileSpec.model_validate(release.spec_data)
    root = spec.entities.get(spec.root_entity)
    card = build_dcat_dataset_from_entities(
        root_fields=root.fields if root else [],
        root_entity_type=spec.root_entity,
        entities=release_client(release).serialize()["entities"],
    )
    return {
        "description": card.description,
        "keywords": list(card.keywords),
        "themes": list(card.themes),
    }


def _agent(person: dict[str, str]) -> DcatAgent:
    from metaseed.dcat import DcatAgent

    orcid = (person.get("orcid") or "").strip()
    uri = None
    if orcid:
        uri = orcid if orcid.startswith("http") else f"https://orcid.org/{orcid}"
    return DcatAgent(name=person.get("name") or None, uri=uri)


def _operator() -> tuple[DcatAgent | None, DcatContactPoint | None]:
    from metaseed.dcat import DcatAgent, DcatContactPoint

    settings = get_settings()
    publisher = None
    if settings.publisher_name or settings.publisher_url:
        publisher = DcatAgent(
            name=settings.publisher_name or None, uri=settings.publisher_url or None
        )
    contact = None
    if settings.contact_email:
        contact = DcatContactPoint(
            name=settings.publisher_name or None, email=settings.contact_email
        )
    return publisher, contact


def _source(release: DatasetRelease, link_for: LinkFor) -> list[str]:
    origin = release.origin or {}
    if origin.get("kind") == "release" and origin.get("release_id"):
        return [link_for(origin["release_id"])]
    if origin.get("kind") == "repository" and origin.get("record_url"):
        return [origin["record_url"]]
    return []


async def previous_public_release(
    session: AsyncSession, release: DatasetRelease
) -> DatasetRelease | None:
    """The latest release of the same dataset before this one still public."""
    return (
        await session.execute(
            select(DatasetRelease)
            .where(
                DatasetRelease.dataset_id == release.dataset_id,
                DatasetRelease.release_number < release.release_number,
                DatasetRelease.withdrawn_at.is_(None),
                DatasetRelease.audience_urn.is_(EVERYONE),
            )
            .order_by(DatasetRelease.release_number.desc())
            .limit(1)
        )
    ).scalar_one_or_none()


def build_record(
    release: DatasetRelease, link_for: LinkFor, previous: DatasetRelease | None = None
) -> DcatDataset:
    """The release's public record.

    Args:
        release: A release published to Everyone.
        link_for: The release link of a release id.
        previous: The previous release still public, if any.
    """
    from metaseed.dcat import DcatDataset, PublicationContext, build_published_dataset

    fields = release.record if release.record is not None else record_fields(release)
    publisher, contact = _operator()
    card = DcatDataset(
        title=f"{release.name}, release {release.release_number}",
        description=fields.get("description"),
        keywords=fields.get("keywords") or [],
        themes=fields.get("themes") or [],
    )
    modified = release.withdrawn_at or release.updated_at
    return build_published_dataset(
        card,
        PublicationContext(
            landing_page=link_for(release.id),
            license=release.license,
            version=f"Release {release.release_number}",
            previous_version=link_for(previous.id) if previous is not None else None,
            creators=[_agent(p) for p in release.creators or []],
            contributors=[_agent(p) for p in release.curators or []],
            status="withdrawn" if release.withdrawn_at is not None else None,
            publisher=publisher,
            contact_point=contact,
            access_rights=RESTRICTED,
            source=_source(release, link_for),
            issued=release.created_at.date().isoformat(),
            modified=modified.isoformat() if modified else None,
        ),
    )


async def record_of(
    session: AsyncSession, release: DatasetRelease, link_for: LinkFor
) -> DcatDataset:
    """The release's public record, with its previous public release looked up."""
    return build_record(release, link_for, await previous_public_release(session, release))


def script_safe_json(document: str) -> str:
    """Escape a JSON document for embedding inside a ``<script>`` element.

    An HTML parser ends a script block at the first ``</script``, whatever the
    JSON quoting around it, so a dataset name containing one would close the
    block and have the rest parsed as markup. The escapes are valid JSON, so a
    harvester reads the same document either way.
    """
    return document.replace("&", "\\u0026").replace("<", "\\u003c").replace(">", "\\u003e")


def serialized(obj: DcatDataset | DcatCatalog, media_type: str) -> str:
    """``obj`` as Turtle, or as JSON-LD when ``media_type`` asks for it."""
    from metaseed.dcat.serialize import to_jsonld, to_turtle

    document = to_jsonld(obj) if media_type == "application/ld+json" else to_turtle(obj)
    return str(document)


async def _previous_public_releases(
    session: AsyncSession, releases: Sequence[DatasetRelease]
) -> dict[str, DatasetRelease]:
    """The previous public release of each of ``releases``, in one query."""
    if not releases:
        return {}
    siblings = (
        (
            await session.execute(
                select(DatasetRelease)
                .where(
                    DatasetRelease.dataset_id.in_({r.dataset_id for r in releases}),
                    _in_catalogue(),
                )
                .order_by(DatasetRelease.release_number)
            )
        )
        .scalars()
        .all()
    )
    found: dict[str, DatasetRelease] = {}
    for release in releases:
        earlier = [
            s
            for s in siblings
            if s.dataset_id == release.dataset_id and s.release_number < release.release_number
        ]
        if earlier:
            found[release.id] = earlier[-1]
    return found


def _in_catalogue() -> Any:
    return and_(DatasetRelease.audience_urn.is_(EVERYONE), DatasetRelease.withdrawn_at.is_(None))


async def catalogue_page(
    session: AsyncSession,
    *,
    after: str | None,
    catalog_url: str,
    homepage: str,
    link_for: LinkFor,
) -> DcatCatalog:
    """One page of the catalogue: public live releases, oldest first.

    Args:
        session: Database session.
        after: The id of the last release of the previous page, or None for
            the first page. Paging continues after it rather than counting an
            offset, so releases published or withdrawn meanwhile neither skip
            nor repeat a record.
        catalog_url: The catalogue's own address; it serves the first page.
        homepage: The hub's home page.
        link_for: The release link of a release id.
    """
    from metaseed.dcat import DcatCatalog, DcatCatalogPage

    query = select(DatasetRelease).where(_in_catalogue())
    if after:
        anchor = await session.get(DatasetRelease, after)
        if anchor is not None:
            query = query.where(
                or_(
                    DatasetRelease.created_at > anchor.created_at,
                    and_(
                        DatasetRelease.created_at == anchor.created_at,
                        DatasetRelease.id > anchor.id,
                    ),
                )
            )
    rows = (
        (
            await session.execute(
                query.order_by(DatasetRelease.created_at, DatasetRelease.id).limit(PAGE_SIZE + 1)
            )
        )
        .scalars()
        .all()
    )
    page, more = rows[:PAGE_SIZE], len(rows) > PAGE_SIZE
    total = int(
        await session.scalar(
            select(func.count()).select_from(DatasetRelease).where(_in_catalogue())
        )
        or 0
    )
    previous = await _previous_public_releases(session, page)
    publisher, _contact = _operator()
    # A page has an address of its own, never the catalogue's: the first
    # page is ?page=1, which the route reads like no cursor at all.
    first = f"{catalog_url}?page=1"
    view = f"{catalog_url}?after={after}" if after else first
    return DcatCatalog(
        identifier=catalog_url,
        title=f"{get_settings().publisher_name or 'Metaseed Hub'}: published datasets",
        description="Releases of datasets published to everyone on this Metaseed Hub.",
        publisher=publisher,
        homepage=homepage,
        datasets=[build_record(r, link_for, previous.get(r.id)) for r in page],
        page=DcatCatalogPage(
            view=view,
            total_items=total,
            first=first,
            next=f"{catalog_url}?after={page[-1].id}" if more else None,
        ),
    )
