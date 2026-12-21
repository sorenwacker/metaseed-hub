"""Spec builder routes package.

Splits the spec builder router into focused sub-modules for maintainability.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends
from fastapi.templating import Jinja2Templates
from metaseed.web.spec_editor import create_spec_editor_router

from ..store import EDITOR_PREFIX, DraftTableStore, bind_session
from .check_routes import register_check_routes
from .comment_routes import register_comment_routes
from .draft_routes import register_draft_routes
from .list_routes import register_list_routes

__all__ = ["create_spec_builder_router"]


def create_spec_builder_router(templates: Jinja2Templates) -> APIRouter:
    """Create the spec builder router: the hub's draft routes and metaseed's editor.

    The editor is mounted at the draft (``/spec-builder/{draft_id}``) beside the
    hub's router rather than inside it, so its prefix is the whole path and the
    ``editor_url`` it gives its partials names the draft (#395).

    Args:
        templates: Jinja2Templates instance.

    Returns:
        Configured APIRouter.
    """
    # The Origin-based CSRF guard is applied app-wide on the hub app (see
    # create_hub_app), so it is not repeated at the router level here.
    router = APIRouter(prefix="/spec-builder", tags=["spec-builder"])
    register_list_routes(router, templates)
    register_draft_routes(router, templates)
    register_check_routes(router, templates)
    register_comment_routes(router, templates)

    composed = APIRouter()
    composed.include_router(router)
    composed.include_router(
        create_spec_editor_router(templates, DraftTableStore(), prefix=EDITOR_PREFIX),
        tags=["spec-builder"],
        dependencies=[Depends(bind_session)],
    )
    return composed
