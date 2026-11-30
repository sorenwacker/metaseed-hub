"""The DCAT catalogue of releases published to Everyone, readable without signing in.

See docs/datasets/publishing.md, *The catalogue*.
"""

from __future__ import annotations

from fastapi import APIRouter, Request
from starlette.responses import Response

from metaseed_hub.public_records import catalogue_page, serialized
from metaseed_hub.ui.dependencies import DbSession

router = APIRouter(tags=["catalogue"])


@router.get("/catalog")
async def catalogue(request: Request, session: DbSession, after: str | None = None) -> Response:
    """One page of the catalogue, in Turtle, or in JSON-LD on request."""
    media_type = (
        "application/ld+json"
        if "application/ld+json" in request.headers.get("accept", "")
        else "text/turtle"
    )
    page = await catalogue_page(
        session,
        after=after,
        catalog_url=str(request.url_for("catalogue")),
        homepage=str(request.url_for("catalogue")).removesuffix("catalog"),
        link_for=lambda release_id: str(request.url_for("release_page", release_id=release_id)),
    )
    return Response(serialized(page, media_type), media_type=media_type)
