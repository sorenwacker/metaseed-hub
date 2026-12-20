"""Ontology lookup tools for the hub's MCP endpoint.

Read-only lookups through metaseed's term router
(:func:`~metaseed.services.terms.get_term_source`), the configured vocabularies
and OLS4, the sources the web UI's ontology routes ask, so MCP callers share
their cache and rate limiting. Nothing here
touches a dataset, so the tools are scoped to authentication only — but they
are authenticated: an open endpoint would let an unauthenticated caller drive
traffic through the hub (the same reasoning as ``ui/routes/ontology_api.py``).

The registrar takes the shared caller helper as an argument rather than
importing it from the package, so the package can import this module without a
cycle.
"""

from __future__ import annotations

import json
from typing import TYPE_CHECKING, Any

from metaseed.services.ontology import OntologyServiceError
from metaseed.services.term_check import TermSourceUnavailableError
from metaseed.services.terms import get_term_source
from starlette.concurrency import run_in_threadpool

if TYPE_CHECKING:
    from collections.abc import Callable
    from contextlib import AbstractAsyncContextManager

    from mcp.server.fastmcp import FastMCP
    from sqlalchemy.ext.asyncio import AsyncSession

    from metaseed_hub.models import User

    Caller = Callable[[], AbstractAsyncContextManager[tuple[AsyncSession, User]]]


def register_ontology_tools(mcp: FastMCP, *, caller: Caller) -> None:
    """Register the ontology lookup tools with the hub's MCP server.

    Args:
        mcp: The FastMCP server to add the tools to.
        caller: Async context manager resolving the current call's token to a
            ``(session, user)`` pair; used here for authentication only.
    """

    @mcp.tool()
    async def search_ontology(query: str, ontology: str | None = None, rows: int = 10) -> str:
        """Search the configured ontology sources for terms matching a query.

        Searches term labels and, where the source offers it, synonyms and
        descriptions. Use this to find a term for a concept you can name but
        cannot yet identify. OLS is one source; vocabularies configured locally
        are searched first.

        Args:
            query: What to search for, e.g. "drought" or "plant height".
            ontology: Restrict to one ontology id, e.g. "pato" or "go".
                Omit to search across all of them.
            rows: Maximum number of results (1-100).
        """
        rows = min(max(1, rows), 100)
        async with caller():
            pass  # Authentication only; a lookup touches nobody's data.

        hits = await get_term_source().search(query, ontology, rows)
        reported = []
        for hit in hits:
            item: dict[str, Any] = {
                "id": hit.id,
                "label": hit.label,
                "ontology": hit.ontology,
                "source": hit.source,
            }
            if hit.description:
                item["description"] = hit.description
            reported.append(item)
        return json.dumps(
            {
                "query": query,
                "ontology": ontology,
                "total_found": len(reported),
                "results": reported,
            }
        )

    @mcp.tool()
    async def get_ontology_term(term_id: str) -> str:
        """Return one ontology term's definition and synonyms.

        Args:
            term_id: The term in CURIE form, e.g. "PATO:0000015" or
                "GO:0008150".
        """
        async with caller():
            pass  # Authentication only; a lookup touches nobody's data.

        source = get_term_source()
        try:
            term = await source.get_term(term_id)
        except OntologyServiceError as e:
            raise ValueError(f"The ontology service could not be reached: {e}") from e
        if term is None:
            # The router swallows a failing source and answers None — the same
            # answer as a genuinely missing term. Before calling the term
            # nonexistent, ask whether any source could actually see its
            # ontology: an outage must read as "could not check", never as
            # "does not exist".
            from metaseed.services.term_check import ontology_of

            prefix = ontology_of(term_id)
            carried = source.has_ontology_sync(prefix) if prefix else None
            if carried is not True:
                raise ValueError(
                    f"{term_id!r} could not be checked: no configured source "
                    f"could answer for its ontology just now. This says nothing "
                    f"about whether the term exists."
                )
            raise ValueError(
                f"No ontology term {term_id!r}. Term ids look like 'PATO:0000015'; "
                "find one with search_ontology."
            )

        # What a term carries depends on which source answered: a local
        # vocabulary has an id and a label, OLS adds an IRI and synonyms.
        result: dict[str, Any] = {
            "id": getattr(term, "term_id", None) or getattr(term, "id", term_id),
            "label": getattr(term, "label", ""),
        }
        for name, key in (
            ("ontology", "ontology"),
            ("iri", "iri"),
            ("description", "definition"),
            ("synonyms", "synonyms"),
            ("source", "source"),
        ):
            value = getattr(term, name, None)
            if value:
                result[key] = value
        return json.dumps(result)

    @mcp.tool()
    async def list_ontologies(rows: int = 50) -> str:
        """List the ontologies the configured term sources can search.

        Asks the first source that lists ontologies (OLS4, unless the server
        configured another), so the list matches what search_ontology asks. Use
        this to discover which ontology ids search_ontology accepts.

        Args:
            rows: Maximum number of ontologies to return (1-500).
        """
        rows = min(max(1, rows), 500)
        async with caller():
            pass  # Authentication only; a lookup touches nobody's data.

        try:
            # Off the event loop: the source may be blocking HTTP.
            listed = await run_in_threadpool(get_term_source().list_ontologies_sync, limit=rows)
        except TermSourceUnavailableError as e:
            raise ValueError(
                f"The ontology list was not checked: the source did not answer ({e}). "
                "Try again later."
            ) from e
        except LookupError as e:
            raise ValueError(str(e)) from e

        reported = []
        for entry in listed:
            item: dict[str, Any] = {
                "id": entry.get("id"),
                "name": entry.get("title") or entry.get("prefix"),
                "prefix": entry.get("prefix"),
            }
            for key in ("description", "homepage"):
                if entry.get(key):
                    item[key] = entry[key]
            reported.append(item)
        return json.dumps({"total": len(reported), "ontologies": reported})

    @mcp.tool()
    async def suggest_ontology_term(query: str, ontology: str | None = None) -> str:
        """Suggest ontology terms for a partial query, with ids and labels only.

        A lighter answer than search_ontology, for completing a term you have
        already partly typed.

        Args:
            query: The partial term, e.g. "drou" for drought.
            ontology: Restrict to one ontology id, e.g. "pato" or "go".
        """
        async with caller():
            pass  # Authentication only; a lookup touches nobody's data.

        hits = await get_term_source().search(query, ontology, 10)
        suggestions = [
            {"id": hit.id, "label": hit.label, "ontology": hit.ontology, "source": hit.source}
            for hit in hits
        ]
        return json.dumps({"query": query, "ontology": ontology, "suggestions": suggestions})
