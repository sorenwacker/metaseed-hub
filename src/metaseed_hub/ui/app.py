"""Hub UI application that extends metaseed's HTMX interface.

Adds authentication, project management, and collaboration features
on top of the base metaseed entity editing UI.
"""

import logging
import sys
from pathlib import Path
from typing import Annotated, Any

from fastapi import Depends, FastAPI, Request
from fastapi.responses import Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from jinja2 import ChoiceLoader, FileSystemLoader
from metaseed.dcat import spdx_license_uri
from metaseed.logging import OneLineFormatter
from metaseed.specs.versioning import PROFILE_VERSION_PATTERN
from metaseed.ui_assets import STATIC_DIR as METASEED_STATIC_DIR
from metaseed.ui_assets import TEMPLATES_DIR as METASEED_TEMPLATES_DIR
from metaseed.web.standards import profile_display_name
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from metaseed_hub.audience import audience_label
from metaseed_hub.collaborations import unanswered
from metaseed_hub.database import get_session
from metaseed_hub.dataset_origin import retrieved_on
from metaseed_hub.dates import day, moment
from metaseed_hub.initials import initials
from metaseed_hub.models import SpecDraft
from metaseed_hub.sharing import accessible_ids, granting_urns, resource_for
from metaseed_hub.ui.dataset_list import (
    VIEW_COOKIE,
    VIEWS,
    DatasetRow,
    ListFilters,
    apply_filters,
    profiles_of,
)
from metaseed_hub.ui.dependencies import (
    AuthRequiredError,
    DuplicateAccountEmailError,
    OptionalUser,
    ensure_tenant_and_user,
    get_current_user_from_cookie,
    handle_auth_required_error,
    handle_duplicate_account_email,
    remember_features,
)
from metaseed_hub.ui.explore_routes import create_explore_router
from metaseed_hub.ui.helpers import (
    escape_pattern_hyphen,
    humanize_field_name,
)
from metaseed_hub.ui.helpers.tree import count_entities_by_type
from metaseed_hub.ui.render import get_metaseed_stars, get_repo_stars, render_template
from metaseed_hub.ui.routes import (
    admin_router,
    auth_router,
    catalogue_router,
    dataset_router,
    entity_router,
    init_admin_templates,
    init_dataset_templates,
    init_entity_templates,
    notifications_router,
    ontology_router,
    people_router,
    releases_router,
    repository_import_router,
    seek_router,
    sharing_router,
    table_router,
)
from metaseed_hub.ui.routes.auth import (
    REFRESH_TOKEN_COOKIE,
    clear_session_cookies,
    refresh_access_token,
    set_session_cookies,
)
from metaseed_hub.ui.routes.releases import published_groups
from metaseed_hub.ui.services.dataset_listing import datasets_visible_to
from metaseed_hub.ui.spec_builder import create_spec_builder_router
from metaseed_hub.ui.spec_builder_helpers import spec_label

# Configure logging. The formatter keeps every record on one line, so a
# request value holding a line break cannot forge a second entry (the same
# formatter metaseed's own logging uses).
_log_handler = logging.StreamHandler(sys.stdout)
_log_handler.setFormatter(
    OneLineFormatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s", datefmt="%H:%M:%S")
)
logging.basicConfig(level=logging.INFO, handlers=[_log_handler])
logger = logging.getLogger("metaseed_hub")

UI_DIR = Path(__file__).parent
TEMPLATES_DIR = UI_DIR / "templates"
STATIC_DIR = UI_DIR / "static"


def register_filters(templates: Jinja2Templates) -> None:
    """Register the hub's template filters.

    One function for the application and the test suite's template loader, so a
    template that renders in the app renders in a test.
    """
    templates.env.filters["escape_pattern"] = escape_pattern_hyphen
    # The builder's Version field checks metaseed's own rule, not a copy of it.
    templates.env.globals["profile_version_pattern"] = PROFILE_VERSION_PATTERN.pattern.strip("^$")
    templates.env.filters["humanize"] = humanize_field_name
    # A profile's slug alone reads as a typo ("jerm"); show its display
    # name when that is the same name, differently cased.
    templates.env.filters["spec_label"] = spec_label
    templates.env.filters["audience_label"] = audience_label
    templates.env.filters["retrieved_on"] = retrieved_on
    # Every date a page shows, in ISO 8601 and UTC.
    templates.env.filters["day"] = day
    templates.env.filters["moment"] = moment
    # An SPDX identifier is linked to its spdx.org page; a terms URL to itself.
    templates.env.filters["license_url"] = spdx_license_uri
    templates.env.filters["initials"] = initials
    # A profile is named as New Dataset names it (*ENA*), not by its codename.
    templates.env.globals["profile_display_name"] = profile_display_name


async def _granted_labels(session: AsyncSession, user_id: str) -> dict[str, str]:
    """Resource id to the collaboration name that reaches it, for the cards.

    Datasets and drafts in one map: their ids are UUIDs, so one lookup serves
    both templates without a collision.
    """
    from metaseed_hub.collaborations import grant_label

    labels: dict[str, str] = {}
    for kind in ("dataset", "draft"):
        for resource_id, urn in (await granting_urns(session, resource_for(kind), user_id)).items():
            labels[resource_id] = grant_label(urn)
    return labels


def create_hub_app() -> FastAPI:
    """Create the Hub FastAPI application with extended UI.

    Returns:
        FastAPI application with hub routes and mounted metaseed UI.
    """
    from fastapi import HTTPException
    from starlette.middleware.base import BaseHTTPMiddleware
    from starlette.requests import Request as StarletteRequest
    from starlette.responses import Response as StarletteResponse

    from metaseed_hub.auth import TokenUser, UserinfoError, get_oidc_auth
    from metaseed_hub.browser_session import (
        DEFAULT_LIFETIME,
        SESSION_COOKIE,
        MissingIdentityError,
        decode_session,
        user_from_claims,
    )
    from metaseed_hub.config import get_settings

    # Apply the Origin-based CSRF guard to every cookie-authenticated hub route,
    # not just the spec builder. The /api surface is token-authenticated and
    # mounted separately, so it is unaffected.
    from metaseed_hub.ui.security import require_same_origin

    # No OpenAPI document, and so no /hub/docs: these routes return HTML to a
    # browser holding a session cookie, and publishing them as an API invites
    # clients to depend on them. The REST API's reference is /docs.
    app = FastAPI(
        title="Metaseed Hub",
        dependencies=[Depends(require_same_origin), Depends(remember_features)],
        openapi_url=None,
    )

    class TokenRefreshMiddleware(BaseHTTPMiddleware):
        """Renews an expired browser session with the refresh token.

        The claims are read from userinfo again, so group memberships are as
        fresh as the provider's access tokens. See
        docs/developer/architecture.md, *Sessions and expiry*.
        """

        async def dispatch(self, request: StarletteRequest, call_next: Any) -> StarletteResponse:
            """Renew the session before the request when it has expired."""
            session_value = request.cookies.get(SESSION_COOKIE)
            refresh_token = request.cookies.get(REFRESH_TOKEN_COOKIE)
            renewed: tuple[TokenUser, dict[str, Any]] | None = None
            session_over = False

            live = bool(session_value) and decode_session(session_value or "") is not None
            if not live and refresh_token:
                result = await refresh_access_token(refresh_token)
                session_over = result.rejected
                if result.tokens and result.tokens.get("access_token"):
                    renewed = await _renewed_user(result.tokens)
                    if renewed:
                        request.state.renewed_user = renewed[0]

            response: StarletteResponse = await call_next(request)

            # The issuer refused the refresh token, so the session is over.
            # Dropping the cookies stops the browser presenting a credential
            # that has been discarded, and stops every later page paying for
            # another doomed refresh call. Only on an explicit refusal: an
            # unreachable issuer means "not checked", and clearing then would
            # sign everyone out for the length of someone else's outage.
            if session_over:
                clear_session_cookies(response)
            if renewed:
                user, tokens = renewed
                set_session_cookies(
                    response,
                    user,
                    lifetime=int(tokens.get("expires_in") or DEFAULT_LIFETIME),
                    refresh_token=tokens.get("refresh_token"),
                )
            return response

    async def _renewed_user(tokens: dict[str, Any]) -> tuple[TokenUser, dict[str, Any]] | None:
        """Who the renewed tokens belong to, or None when userinfo cannot say.

        An unreadable userinfo is not a verdict on the session: the cookies are
        left as they are and the next request tries again.
        """
        try:
            claims = await get_oidc_auth(get_settings()).sign_in_claims(tokens)
            return user_from_claims(claims, get_settings().oidc_user_id_claim), tokens
        except (UserinfoError, MissingIdentityError, HTTPException):
            logger.warning("A session could not be renewed: userinfo gave no usable claims")
            return None

    app.add_middleware(TokenRefreshMiddleware)

    class NoStoreMiddleware(BaseHTTPMiddleware):
        """Keep every hub page out of the browser's caches.

        Without this the sign-in redirects are unreachable. A browser answers
        history navigations -- the back button, a restored tab, a reopened
        window -- from its own cache without asking the server, so the dataset
        list kept drawing itself from a snapshot after the session behind it had
        expired, every link on it leading to a sign-in page. ``no-store`` also
        keeps the page out of the back/forward cache, so the browser re-asks and
        the redirect happens.

        Static assets carry no session and are excluded: marking them no-store
        would re-download every stylesheet and script on every page.
        """

        async def dispatch(self, request: StarletteRequest, call_next: Any) -> StarletteResponse:
            """Add the cache directive to everything but the static mounts."""
            response: StarletteResponse = await call_next(request)
            path = request.scope.get("path", "")
            if "/hub-static/" not in path and "/static/" not in path:
                response.headers["Cache-Control"] = "no-store"
            return response

    app.add_middleware(NoStoreMiddleware)

    # Outermost of the two, so it sees anything the request raises. It records
    # and re-raises, leaving the 500 response and the log line unchanged.
    from metaseed_hub.database import db
    from metaseed_hub.errors import ErrorRecordingMiddleware

    # The composition root supplies the collaborators; the session factory is
    # resolved at call time because the database connects in the lifespan,
    # after the app is built.
    app.add_middleware(
        ErrorRecordingMiddleware,
        session_factory=lambda: db.session_factory(),
        resolve_caller=get_current_user_from_cookie,
    )

    # Register exception handler for auth redirects
    app.add_exception_handler(AuthRequiredError, handle_auth_required_error)

    # One address belongs to one account, so an identity provider that reissues
    # subjects presents a known email under an unknown subject. Reported as a
    # conflict an admin can resolve instead of an IntegrityError on every page.
    app.add_exception_handler(DuplicateAccountEmailError, handle_duplicate_account_email)

    # A spec-builder save that would overwrite someone else's edit is refused
    # rather than reported as a success. Handled centrally so every editing
    # route reports it the same way instead of each remembering to catch it.
    from metaseed_hub.ui.spec_builder.access import (
        DraftConflictError,
        handle_draft_conflict,
    )

    app.add_exception_handler(DraftConflictError, handle_draft_conflict)

    # A stored profile version that predates the MAJOR.MINOR rule cannot be
    # deserialized, and the page the author would fix it from is the page that
    # fails. Handled centrally so every reader of stored spec data reports the
    # same fixable problem instead of a 500.
    from metaseed_hub.ui.spec_builder.versioning import (
        SpecVersionError,
        handle_spec_version_error,
    )

    app.add_exception_handler(SpecVersionError, handle_spec_version_error)

    # Any other rule of the specification format that a stored spec breaks:
    # the page names the entity and field and links to the draft's Repair page,
    # and a dataset on such a draft says why it cannot open (metaseed #540).
    from metaseed_hub.ui.services.exceptions import (
        DatasetDataLoadError,
        handle_dataset_data_load_error,
    )
    from metaseed_hub.ui.spec_builder.state import StoredSpecError, handle_stored_spec_error

    app.add_exception_handler(StoredSpecError, handle_stored_spec_error)

    # A change that would leave a stored specification unloadable is not saved
    # (metaseed #540); the field editor says so in its form, other routes here.
    from metaseed_hub.ui.spec_builder.state import SpecNotSavedError, handle_spec_not_saved

    app.add_exception_handler(SpecNotSavedError, handle_spec_not_saved)
    app.add_exception_handler(DatasetDataLoadError, handle_dataset_data_load_error)

    # Create Jinja2 with multiple template directories (hub first, then
    # metaseed's Explorer templates)
    templates = Jinja2Templates(directory=str(TEMPLATES_DIR))
    templates.env.loader = ChoiceLoader(
        [
            FileSystemLoader(str(TEMPLATES_DIR)),
            FileSystemLoader(str(METASEED_TEMPLATES_DIR)),
        ]
    )

    register_filters(templates)

    # Initialize templates for route modules
    init_dataset_templates(templates)
    init_entity_templates(templates)
    init_admin_templates(templates)

    # Expose the cached GitHub star count to the footer on every page
    templates.env.globals["get_repo_stars"] = get_repo_stars
    templates.env.globals["get_metaseed_stars"] = get_metaseed_stars

    # Mount hub static files
    app.mount("/hub-static", StaticFiles(directory=str(STATIC_DIR)), name="hub-static")

    # Mount metaseed's static files for Explorer template
    app.mount("/static", StaticFiles(directory=str(METASEED_STATIC_DIR)), name="metaseed-static")

    # Include route modules
    app.include_router(auth_router)
    app.include_router(dataset_router)
    app.include_router(entity_router)
    app.include_router(table_router)
    app.include_router(ontology_router)
    app.include_router(admin_router)
    app.include_router(seek_router)
    app.include_router(repository_import_router)
    app.include_router(catalogue_router)
    app.include_router(sharing_router)
    app.include_router(people_router)
    app.include_router(notifications_router)
    app.include_router(releases_router)

    # Add spec builder routes
    spec_builder_router = create_spec_builder_router(templates)
    app.include_router(spec_builder_router)

    # Add explore routes
    explore_router = create_explore_router(templates)
    app.include_router(explore_router)

    @app.get("/", response_class=Response)
    async def home(
        request: Request,
        session: Annotated[AsyncSession, Depends(get_session)],
        user: OptionalUser,
    ) -> Response:
        """Home page - show datasets and specs."""
        if not user:
            return render_template(
                request=request,
                name="login.html",
                context={},
            )

        # Get or create the tenant and the database User record in one place,
        # via the canonical helper, so onboarding stays consistent across routes.
        tenant, db_user = await ensure_tenant_and_user(session, user)

        datasets, owned_ids = await datasets_visible_to(session, tenant.id, db_user.id)

        # Get owned spec drafts from tenant
        spec_result = await session.execute(
            select(SpecDraft)
            .where(SpecDraft.tenant_id == tenant.id)
            .order_by(SpecDraft.updated_at.desc())
        )
        owned_specs = list(spec_result.scalars().all())

        # Drafts shared with this user: by membership or a collaboration grant
        shared_result = await session.execute(
            select(SpecDraft)
            .where(
                SpecDraft.id.in_(await accessible_ids(session, resource_for("draft"), db_user.id))
            )
            .order_by(SpecDraft.updated_at.desc())
        )
        shared_specs = list(shared_result.scalars().all())

        # Combine and deduplicate specs
        seen_ids: set[str] = set()
        specs: list[SpecDraft] = []
        for spec in owned_specs + shared_specs:
            if spec.id not in seen_ids:
                seen_ids.add(spec.id)
                specs.append(spec)

        # Which collaboration reaches each item the person does not own,
        # so a card can say why it is in their list at all.
        granted_by = await _granted_labels(session, db_user.id)
        # What each card says about size: the tree is already loaded with the
        # row, so counting it costs no further query.
        entity_counts = {ds.id: count_entities_by_type(ds.data.get("tree", [])) for ds in datasets}
        rows = [
            DatasetRow(
                dataset=ds,
                entities=sum(entity_counts[ds.id].values()),
                access="mine"
                if ds.id in owned_ids
                else ("collaboration" if granted_by.get(ds.id) else "shared"),
                collaboration=granted_by.get(ds.id),
            )
            for ds in datasets
        ]
        filters = ListFilters.from_query(
            request.query_params, remembered=request.cookies.get(VIEW_COOKIE)
        )
        context = {
            "user": user,
            "tenant": tenant,
            "datasets": datasets,
            "entity_counts": entity_counts,
            "rows": apply_filters(rows, filters),
            "profiles": profiles_of(rows),
            "filters": filters,
            "specs": specs,
            "granted_by": granted_by,
            "nav_active": "home",
            # Asked here, where a signed-in person lands, until answered.
            "unanswered": await unanswered(session, db_user.id),
            "published": await published_groups(session, db_user.id),
        }
        # A search or a filter arrives from the page itself and wants only the
        # list back; a plain visit wants the page.
        is_fragment = request.headers.get("HX-Request") == "true"
        response = render_template(
            request=request,
            name="partials/dataset_list.html" if is_fragment else "home.html",
            context=context,
        )
        if request.query_params.get("view") in VIEWS:
            response.set_cookie(VIEW_COOKIE, filters.view, max_age=365 * 24 * 3600, samesite="lax")
        return response

    @app.get("/people", response_class=Response, include_in_schema=False)
    async def people_moved() -> Response:
        """The page was called People until 0.67.0; a kept link still arrives."""
        from fastapi.responses import RedirectResponse

        return RedirectResponse("/hub/collaborations", status_code=301)

    @app.get("/datasets", response_class=Response, include_in_schema=False)
    async def datasets_list_is_the_front_page() -> Response:
        """The list lives at ``/hub/``; the address a person guesses answered
        Method Not Allowed, because only the create form posts here."""
        from fastapi.responses import RedirectResponse

        return RedirectResponse("/hub/", status_code=301)

    @app.get("/home", response_class=Response)
    async def overview_home(
        request: Request,
        session: Annotated[AsyncSession, Depends(get_session)],
        user: OptionalUser,
    ) -> Response:
        """What the hub is for.

        Its own page rather than a banner on the dataset list: that list is what
        a returning user comes for, and an explanation above it pushes their own
        work down the page every visit. A first sign-in lands here
        (``_after_sign_in``), so it asks the collaboration question the list
        asks, until it is answered.
        """
        if not user:
            from fastapi.responses import RedirectResponse

            return RedirectResponse("/hub/", status_code=302)
        _, db_user = await ensure_tenant_and_user(session, user)
        return render_template(
            request=request,
            name="overview_home.html",
            context={
                "user": user,
                "nav_active": "overview",
                "unanswered": await unanswered(session, db_user.id),
            },
        )

    @app.get("/privacy", response_class=Response)
    async def privacy_policy(request: Request, user: OptionalUser) -> Response:
        """Privacy policy page."""
        return render_template(
            request=request,
            name="privacy.html",
            context={"user": user},
        )

    @app.get("/aup", response_class=Response)
    async def acceptable_use_policy(request: Request, user: OptionalUser) -> Response:
        """Acceptable use policy page."""
        return render_template(
            request=request,
            name="aup.html",
            context={"user": user},
        )

    return app
