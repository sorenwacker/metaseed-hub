"""Where a dataset came from, as stored on ``Dataset.origin``.

One builder per origin, so every creation path writes the same shape and the
overview and a release read one vocabulary. The license of a repository origin
is the one metaseed's importer attached; the hub never chooses it.
See docs/datasets/publishing.md, *Imported datasets*.
"""

from __future__ import annotations

import datetime as dt
from typing import TYPE_CHECKING, Any

from metaseed_hub.dates import day

if TYPE_CHECKING:
    from metaseed import MetaseedClient

#: A dataset created empty in the web interface.
EMPTY: dict[str, Any] = {"kind": "empty"}
#: A dataset created through the REST API or by an agent, whose client does not
#: say where its data came from.
API: dict[str, Any] = {"kind": "api"}


def repository_origin(client: MetaseedClient, repository: str, identifier: str) -> dict[str, Any]:
    """The origin of a dataset imported from a public repository.

    Args:
        client: What the importer returned; its ``origin`` is used when set.
        repository: The repository to name when the importer reported no origin,
            as an importer from outside metaseed may not.
        identifier: What was imported.
    """
    if client.origin is not None:
        return {"kind": "repository", **client.origin.to_dict()}
    return {
        "kind": "repository",
        "repository": repository,
        "identifier": identifier,
        "record_url": None,
        "license": None,
        "retrieved_at": dt.datetime.now(dt.UTC).isoformat(),
    }


def file_origin(file_name: str | None) -> dict[str, Any]:
    """The origin of a dataset created from an uploaded file."""
    return {"kind": "file", "file_name": file_name or ""}


def example_origin(profile: str, version: str) -> dict[str, Any]:
    """The origin of a dataset filled from its profile's worked example."""
    return {"kind": "example", "profile": profile, "version": version}


def license_of(origin: dict[str, Any] | None) -> str | None:
    """The license an origin fixes for every release, or None when it fixes none."""
    if not origin or origin.get("kind") not in {"repository", "release"}:
        return None
    value = origin.get("license")
    return str(value) if value else None


def creators_of(origin: dict[str, Any] | None) -> list[dict[str, str]] | None:
    """Whom an origin fixes as the creators of every release, or None when it fixes none.

    An import is cited by the creators its record credits, or by its repository
    when the record names nobody; a copy by the creators of the release copied.
    """
    if not origin or origin.get("kind") not in {"repository", "release"}:
        return None
    creators = [
        {"name": str(c["name"]), "orcid": str(c.get("orcid") or "")}
        for c in origin.get("creators") or []
        if c.get("name")
    ]
    if not creators and origin.get("kind") == "repository":
        creators = [{"name": str(origin.get("repository") or ""), "orcid": ""}]
    return creators


def retrieved_on(origin: dict[str, Any]) -> str:
    """The retrieval date of a repository origin, as the pages write a day."""
    try:
        return day(dt.datetime.fromisoformat(origin["retrieved_at"]))
    except (KeyError, TypeError, ValueError):
        return ""
