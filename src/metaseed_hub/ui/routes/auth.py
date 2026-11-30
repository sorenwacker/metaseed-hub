"""Authentication routes for Hub UI."""

import logging
import secrets
from dataclasses import dataclass
from typing import TYPE_CHECKING, Annotated, Any
from urllib.parse import urlencode

import httpx
from fastapi import APIRouter, Form, HTTPException, Request
from fastapi.responses import RedirectResponse, Response

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

    from metaseed_hub.auth import TokenUser

from metaseed_hub.auth import get_oidc_auth
from metaseed_hub.browser_session import (
    DEFAULT_LIFETIME,
    SESSION_COOKIE,
    MissingIdentityError,
    encode_session,
    user_from_claims,
)
from metaseed_hub.config import get_settings
from metaseed_hub.models import ApiToken
from metaseed_hub.tokens import active_tokens
from metaseed_hub.ui.dependencies import DbSession

logger = logging.getLogger("metaseed_hub")

router = APIRouter(prefix="/auth", tags=["auth"])

# Cookie names (SESSION_COOKIE is single-sourced in metaseed_hub.browser_session)
REFRESH_TOKEN_COOKIE = "metaseed_refresh_token"
STATE_COOKIE = "metaseed_oauth_state"

# Refresh token lifetime (30 days)
REFRESH_TOKEN_MAX_AGE = 30 * 24 * 60 * 60

NEXT_COOKIE = "metaseed_oauth_next"
"""Carries the page a refused request was headed for across the sign-in.

A query parameter cannot do it: the callback URL is registered with the
identity provider and has to match exactly. Lives as long as the state cookie,
and is deleted by the callback that reads it.
"""

NEXT_COOKIE_MAX_AGE = 600


def _next_after_login(candidate: str | None, *, default: str) -> str:
    """The page to land on after signing in, or ``default`` if it is not ours.

    ``candidate`` originates in a query parameter, so it is attacker-writable:
    accepted only as an absolute path on this hub, which rules out an absolute
    URL, a protocol-relative ``//host`` (which a browser reads as another
    origin), and a traversal out of the mount.

    Args:
        candidate: The requested destination, as received.
        default: Where to go when the request named nowhere usable.

    Returns:
        A path on this hub.
    """
    if not candidate or not candidate.startswith("/hub"):
        return default
    # A backslash too: browsers read ``/\\evil`` as ``//evil``, another origin.
    if candidate.startswith("//") or ".." in candidate or "\\" in candidate:
        return default
    return candidate


async def get_oidc_config() -> dict[str, Any]:
    """The provider's discovery document, through the one cache.

    A delegation, not an implementation: ``OIDCAuth.get_oidc_config`` fetches,
    caches and maps failures to 503. This module once carried a second copy
    with a module-global cache of its own.

    Raises:
        HTTPException: 503 if the provider is unreachable or misconfigured.
    """
    return await get_oidc_auth(get_settings()).get_oidc_config()


@router.get("/login")
async def auth_login(request: Request, next: str | None = None) -> RedirectResponse:
    """Redirect to OIDC provider login page.

    Args:
        request: The incoming request.
        next: The page the user was refused, remembered across the sign-in so
            an expired session does not also cost them their place. Ignored
            unless it is a path on this hub.
    """
    settings = get_settings()
    hub_base_url = f"{settings.app_url}/hub"
    oidc_config = await get_oidc_config()
    state = secrets.token_urlsafe(32)
    redirect_uri = f"{hub_base_url}/auth/callback"

    params = {
        "client_id": settings.effective_client_id,
        "response_type": "code",
        "scope": settings.oidc_scope,
        "redirect_uri": redirect_uri,
        "state": state,
    }

    auth_url = f"{oidc_config['authorization_endpoint']}?{urlencode(params)}"

    response = RedirectResponse(url=auth_url, status_code=302)
    response.set_cookie(
        key=STATE_COOKIE,
        value=state,
        httponly=True,
        secure=not settings.debug,
        samesite="lax",
        max_age=600,
    )
    destination = _next_after_login(next, default="")
    if destination:
        response.set_cookie(
            key=NEXT_COOKIE,
            value=destination,
            httponly=True,
            secure=not settings.debug,
            samesite="lax",
            max_age=NEXT_COOKIE_MAX_AGE,
            path="/hub",
        )
    return response


async def _post_login_landing(session: "AsyncSession", token_user: "TokenUser") -> str:
    """Where to send a user after sign-in.

    A user with no datasets or specifications lands on the Home guide, which
    explains what to do; a returning user with work lands on their datasets. The
    guide is otherwise reached only from the logo, so the person who most needs
    it -- someone signing in for the first time -- would never see it.
    """
    from sqlalchemy import func, select

    from metaseed_hub.models import Dataset, Spec, Tenant
    from metaseed_hub.ui.dependencies import tenant_slug_for

    slug = tenant_slug_for(token_user.sub)
    tenant = (await session.execute(select(Tenant).where(Tenant.slug == slug))).scalar_one_or_none()
    if tenant is None:
        return "/hub/home"  # brand new: no account yet, so no content

    datasets = await session.scalar(
        select(func.count(Dataset.id)).where(
            Dataset.tenant_id == tenant.id, Dataset.deleted_at.is_(None)
        )
    )
    specs = await session.scalar(
        select(func.count(Spec.id)).where(Spec.tenant_id == tenant.id, Spec.deleted_at.is_(None))
    )
    return "/hub/" if (datasets or specs) else "/hub/home"


async def _after_sign_in(session: "AsyncSession", token_user: "TokenUser") -> str:
    """Record the sign-in, make sure the account exists, and say where to go.

    Provisioning belongs here rather than on whichever page the user reaches
    first. A newcomer is sent to the Home guide precisely because they have no
    account yet, and that page renders without creating one — so someone could
    sign in, read it, and remain unresolvable to sharing, which finds people by
    the address on their account.

    Args:
        session: Database session.
        token_user: The person who just signed in.

    Returns:
        The path to redirect them to.
    """
    from metaseed_hub.collaborations import record_memberships
    from metaseed_hub.ui.dependencies import ensure_tenant_and_user
    from metaseed_hub.ui.routes.admin import record_login

    # Provision before stamping: record_login needs a row to write to, and for
    # a first-time user there is none until this runs, so their very first
    # sign-in went unrecorded and the admin directory read "Never".
    _, db_user = await ensure_tenant_and_user(session, token_user)
    await record_login(session, token_user)
    # The identity provider states group membership here and nowhere else;
    # the snapshot is what People and collaboration grants read until the
    # next sign-in.
    await record_memberships(session, db_user.id, token_user.entitlements)
    await session.commit()
    return await _post_login_landing(session, token_user)


@router.get("/callback")
async def auth_callback(
    request: Request,
    session: DbSession,
    code: str | None = None,
    state: str | None = None,
    error: str | None = None,
) -> RedirectResponse:
    """Handle OAuth callback from OIDC provider."""
    if error:
        return RedirectResponse(url="/hub/?error=auth_failed", status_code=302)

    stored_state = request.cookies.get(STATE_COOKIE)
    if not state or state != stored_state:
        return RedirectResponse(url="/hub/?error=invalid_state", status_code=302)

    if not code:
        return RedirectResponse(url="/hub/?error=no_code", status_code=302)

    # Exchange code for tokens
    settings = get_settings()
    hub_base_url = f"{settings.app_url}/hub"
    oidc_config = await get_oidc_config()
    redirect_uri = f"{hub_base_url}/auth/callback"

    try:
        async with httpx.AsyncClient() as client:
            token_response = await client.post(
                oidc_config["token_endpoint"],
                data={
                    "grant_type": "authorization_code",
                    "client_id": settings.effective_client_id,
                    "client_secret": settings.effective_client_secret,
                    "code": code,
                    "redirect_uri": redirect_uri,
                },
                timeout=10.0,
            )
    except httpx.HTTPError:
        # An IdP outage mid sign-in must produce the same friendly redirect as
        # a non-200 response, not an unhandled 500.
        logger.exception("Token exchange with the OIDC provider failed")
        return RedirectResponse(url="/hub/?error=token_exchange_failed", status_code=302)

    if token_response.status_code != 200:
        return RedirectResponse(url="/hub/?error=token_exchange_failed", status_code=302)

    tokens = token_response.json()
    access_token = tokens.get("access_token")
    if not access_token:
        # A 200 response without an access token (malformed/non-compliant IdP)
        # would otherwise set a cookie of literal "None" and a broken session.
        return RedirectResponse(url="/hub/?error=token_exchange_failed", status_code=302)
    refresh_token = tokens.get("refresh_token")

    # Who signed in is what userinfo says, read with the token just received;
    # the token itself is not kept (see metaseed_hub.browser_session).
    from metaseed_hub.auth import UserinfoError

    try:
        claims = await get_oidc_auth(settings).sign_in_claims(tokens)
        token_user = user_from_claims(claims, settings.oidc_user_id_claim)
    except (UserinfoError, MissingIdentityError, HTTPException):
        logger.exception("Could not read who signed in from the provider's userinfo")
        return RedirectResponse(url="/hub/?error=sign_in_failed", status_code=302)

    # A returning user with work lands on it; a user with nothing lands on the
    # Home guide. Defaulted here so a failure below still redirects.
    landing = "/hub/"

    # Record the sign-in for the admin dashboard. Here rather than on each
    # request, so the column means "last signed in" and not "last seen"; it
    # never blocks the redirect, so a bookkeeping failure cannot lock a user out.
    try:
        landing = await _after_sign_in(session, token_user)
    except Exception:
        # Never block the redirect: a bookkeeping or provisioning failure must
        # not lock a user out, and the next authenticated page retries both.
        logger.exception("Could not complete the sign-in bookkeeping")

    # Where the user was going when the session ran out beats the default
    # landing: they clicked a dataset, not the dataset list.
    landing = _next_after_login(request.cookies.get(NEXT_COOKIE), default=landing)

    lifetime = int(tokens.get("expires_in") or DEFAULT_LIFETIME)
    response = RedirectResponse(url=landing, status_code=302)
    response.delete_cookie(key=STATE_COOKIE)
    response.delete_cookie(key=NEXT_COOKIE, path="/hub")
    set_session_cookies(response, token_user, lifetime=lifetime, refresh_token=refresh_token)
    return response


def set_session_cookies(
    response: Response, user: "TokenUser", *, lifetime: int, refresh_token: str | None
) -> None:
    """Write the session for ``user``, and the refresh token when one was issued.

    The one writer of both cookies, for the callback and the middleware that
    renews a session, so their attributes cannot drift apart.
    """
    settings = get_settings()
    response.set_cookie(
        key=SESSION_COOKIE,
        value=encode_session(user, lifetime=lifetime),
        httponly=True,
        secure=not settings.debug,
        samesite="lax",
        max_age=lifetime,
        path="/",
    )
    if refresh_token:
        response.set_cookie(
            key=REFRESH_TOKEN_COOKIE,
            value=refresh_token,
            httponly=True,
            secure=not settings.debug,
            samesite="lax",
            max_age=REFRESH_TOKEN_MAX_AGE,
            path="/",
        )


def clear_session_cookies(response: Response) -> None:
    """Delete the session and the refresh token from the browser."""
    response.delete_cookie(key=SESSION_COOKIE, path="/")
    response.delete_cookie(key=REFRESH_TOKEN_COOKIE, path="/")


@dataclass(frozen=True)
class RefreshResult:
    """What the issuer said when asked to renew a session.

    ``rejected`` separates a verdict from an outage: the issuer answering "this
    refresh token is no good" ends the session and clears the cookies, while an
    unreachable issuer is not checked at all and leaves them alone. Conflating
    the two would sign every user out for the length of someone else's downtime.

    Attributes:
        tokens: The new token set, or None if none was issued.
        rejected: True only when the issuer explicitly refused the token.
    """

    tokens: dict[str, Any] | None
    rejected: bool


async def refresh_access_token(refresh_token: str) -> RefreshResult:
    """Use refresh token to get new access token.

    Args:
        refresh_token: The refresh token from cookie.

    Returns:
        The new tokens, and whether the issuer refused the refresh token.
    """
    settings = get_settings()
    try:
        oidc_config = await get_oidc_config()
    except HTTPException:
        return RefreshResult(tokens=None, rejected=False)

    try:
        async with httpx.AsyncClient() as client:
            token_response = await client.post(
                oidc_config["token_endpoint"],
                data={
                    "grant_type": "refresh_token",
                    "client_id": settings.effective_client_id,
                    "client_secret": settings.effective_client_secret,
                    "refresh_token": refresh_token,
                },
                timeout=10.0,
            )

        if token_response.status_code == 200:
            tokens: dict[str, Any] = token_response.json()
            return RefreshResult(tokens=tokens, rejected=False)
        # 400/401 is the issuer saying the token is expired, revoked, or
        # already used (OAuth 2.0 ``invalid_grant``). Anything else -- a 500,
        # a gateway error -- is the issuer having a bad day, not a verdict.
        if token_response.status_code in (400, 401):
            return RefreshResult(tokens=None, rejected=True)
    except Exception as e:
        # Best-effort refresh: on any failure the caller falls back to re-login.
        # Log it so a persistently failing refresh is diagnosable.
        logger.debug(f"Token refresh failed: {e}")

    return RefreshResult(tokens=None, rejected=False)


@router.get("/profile")
async def auth_profile(request: Request, session: DbSession) -> Response:
    """Show the profile page with SRAM/OIDC info and account controls."""

    from metaseed_hub.repositories.account import (
        datasets_needing_new_owner,
        specs_needing_new_owner,
    )
    from metaseed_hub.ui.dependencies import (
        AuthRequiredError,
        ensure_tenant_and_user,
        get_current_user_from_cookie,
    )
    from metaseed_hub.ui.helpers import get_or_create_csrf_token
    from metaseed_hub.ui.render import render_template

    user = await get_current_user_from_cookie(request)
    if not user:
        raise AuthRequiredError()

    from metaseed_hub.collaborations import collaborations_of, membership_state
    from metaseed_hub.ui.services.seek_connection import connection_for_user

    _, db_user = await ensure_tenant_and_user(session, user)
    blocking_datasets = await datasets_needing_new_owner(session, db_user)
    blocking_specs = await specs_needing_new_owner(session, db_user)

    # The one-shot cookie set by auth_create_token. Expiry is the cookie's
    # max_age; a decrypt failure (rotated SECRET_KEY) just shows no token.
    from metaseed_hub.crypto import decrypt_secret

    stored = request.cookies.get(NEW_TOKEN_COOKIE)
    new_token = decrypt_secret(stored) if stored else None

    response = render_template(
        request=request,
        name="profile.html",
        context={
            "user": user,
            "nav_active": "profile",
            # Its standing only; the connection is edited on the SEEK page.
            "connection": (await connection_for_user(session, user)),
            "csrf_token": get_or_create_csrf_token(request),
            "datasets_needing_new_owner": blocking_datasets,
            "specs_needing_new_owner": blocking_specs,
            "delete_error": request.query_params.get("error"),
            "api_tokens": await active_tokens(session, db_user),
            "collaborations": await collaborations_of(session, db_user.id),
            # Never asked is not the same as asked and told nothing.
            "membership_state": await membership_state(session, db_user.id),
            "integrations": await _integrations(session, db_user.id),
            # Shown once, immediately after minting, and never retrievable
            # again: read from the one-shot cookie and expired below.
            "new_token": new_token,
        },
    )
    response.delete_cookie(NEW_TOKEN_COOKIE, path="/hub/auth/profile")
    return response


NEW_TOKEN_COOKIE = "hub_new_token"
"""One-shot cookie carrying a freshly minted token secret to the profile page.

A redirect query parameter would put the live credential into the access log
and the browser history. The cookie is Fernet-encrypted, its ``max_age`` is a
minute, and the profile page deletes it on first read.
"""

NEW_TOKEN_TTL_SECONDS = 60


async def _integrations(session: "AsyncSession", user_id: str) -> list[dict[str, object]]:
    """Every repository integration with its name and whether the user switched it on."""
    from metaseed import adapters

    from metaseed_hub.features import FEATURES, features_of

    names = {info.key: info.name for info in adapters.all_adapters()}
    on = await features_of(session, user_id)
    return [
        {"key": key, "name": names.get(key, key), "enabled": key in on} for key in sorted(FEATURES)
    ]


@router.post("/profile/features")
async def auth_set_feature(
    request: Request,
    session: DbSession,
    feature: Annotated[str, Form()],
    enabled: Annotated[str | None, Form()] = None,
) -> Response:
    """Switch one repository integration on or off for the signed-in user.

    A checkbox posts ``enabled`` only when ticked, so its absence means off.
    From the page the switch is an htmx request, answered with the
    integrations section alone so the page does not reload; a plain form post
    is redirected back to the profile.
    """
    from metaseed_hub.features import FEATURES, set_feature
    from metaseed_hub.ui.dependencies import (
        AuthRequiredError,
        ensure_tenant_and_user,
        get_current_user_from_cookie,
    )
    from metaseed_hub.ui.helpers import validate_csrf_token

    user = await get_current_user_from_cookie(request)
    if not user:
        raise AuthRequiredError()
    submitted = (await request.form()).get("_csrf_token")
    if not validate_csrf_token(request, submitted if isinstance(submitted, str) else None):
        return RedirectResponse(url="/hub/auth/profile?error=csrf", status_code=302)
    if feature not in FEATURES:
        raise HTTPException(status_code=400, detail=f"Unknown integration: {feature}")

    _, db_user = await ensure_tenant_and_user(session, user)
    await set_feature(session, db_user.id, feature, enabled=enabled is not None)
    await session.commit()
    if request.headers.get("HX-Request") == "true":
        from metaseed_hub.ui.helpers import get_or_create_csrf_token
        from metaseed_hub.ui.render import render_template

        integrations = await _integrations(session, db_user.id)
        return render_template(
            request=request,
            name="partials/integrations.html",
            context={
                "integrations": integrations,
                "csrf_token": get_or_create_csrf_token(request),
                # Says what changed and that open pages need a reload: the
                # header and other pages are not part of this swap.
                "saved": next(i for i in integrations if i["key"] == feature),
            },
        )
    return RedirectResponse(url="/hub/auth/profile#integrations", status_code=303)


@router.post("/profile/tokens")
async def auth_create_token(
    request: Request,
    session: DbSession,
    name: Annotated[str, Form()] = "",
) -> Response:
    """Mint a personal access token for the signed-in user."""
    from metaseed_hub.tokens import issue_token
    from metaseed_hub.ui.dependencies import (
        AuthRequiredError,
        ensure_tenant_and_user,
        get_current_user_from_cookie,
    )
    from metaseed_hub.ui.helpers import validate_csrf_token

    user = await get_current_user_from_cookie(request)
    if not user:
        raise AuthRequiredError()
    submitted = (await request.form()).get("_csrf_token")
    if not validate_csrf_token(request, submitted if isinstance(submitted, str) else None):
        return RedirectResponse(url="/hub/auth/profile?error=csrf", status_code=302)

    _, db_user = await ensure_tenant_and_user(session, user)
    secret, _token = await issue_token(session, db_user, name=name.strip() or "token")

    # Carried back once so the page can show it — in a short-lived encrypted
    # cookie, never in the URL, which lands in access logs and history.
    from metaseed_hub.crypto import encrypt_secret

    response = RedirectResponse(url="/hub/auth/profile", status_code=303)
    response.set_cookie(
        NEW_TOKEN_COOKIE,
        encrypt_secret(secret),
        max_age=NEW_TOKEN_TTL_SECONDS,
        httponly=True,
        secure=not get_settings().debug,
        samesite="lax",
        path="/hub/auth/profile",
    )
    return response


@router.post("/profile/tokens/{token_id}/revoke")
async def auth_revoke_token(
    request: Request,
    token_id: str,
    session: DbSession,
) -> Response:
    """Withdraw one of the signed-in user's tokens."""
    from metaseed_hub.tokens import revoke_token
    from metaseed_hub.ui.dependencies import (
        AuthRequiredError,
        ensure_tenant_and_user,
        get_current_user_from_cookie,
    )
    from metaseed_hub.ui.helpers import validate_csrf_token

    user = await get_current_user_from_cookie(request)
    if not user:
        raise AuthRequiredError()
    submitted = (await request.form()).get("_csrf_token")
    if not validate_csrf_token(request, submitted if isinstance(submitted, str) else None):
        return RedirectResponse(url="/hub/auth/profile?error=csrf", status_code=302)

    _, db_user = await ensure_tenant_and_user(session, user)
    token = await session.get(ApiToken, token_id)
    # Scoped to the caller: a token id is guessable, and revoking someone else's
    # would be a denial of service against them.
    if token is not None and token.user_id == db_user.id:
        await revoke_token(session, token)

    return RedirectResponse(url="/hub/auth/profile", status_code=303)


@router.post("/profile/delete")
async def auth_delete_account(request: Request, session: DbSession) -> Response:
    """Permanently delete the signed-in user's account (GDPR right to erasure).

    Refuses while the user solely owns a dataset -- those must first be
    reassigned to a new owner or deleted. Requires the CSRF token and a typed
    email confirmation to guard against accidental deletion.
    """
    from metaseed_hub.repositories.account import (
        AccountDeletionBlockedError,
        delete_account,
    )
    from metaseed_hub.ui.dependencies import (
        AuthRequiredError,
        ensure_tenant_and_user,
        get_current_user_from_cookie,
    )
    from metaseed_hub.ui.security import (
        CSRFValidationError,
        csrf_error_response,
        validate_csrf_or_error,
    )

    user = await get_current_user_from_cookie(request)
    if not user:
        raise AuthRequiredError()

    form = await request.form()
    csrf_token = form.get("_csrf_token")
    try:
        validate_csrf_or_error(request, csrf_token if isinstance(csrf_token, str) else None)
    except CSRFValidationError:
        return csrf_error_response()

    if (str(form.get("confirm_email") or "")).strip() != user.email:
        return RedirectResponse(url="/hub/auth/profile?error=confirm", status_code=302)

    _, db_user = await ensure_tenant_and_user(session, user)
    try:
        await delete_account(session, db_user)
    except AccountDeletionBlockedError:
        await session.rollback()
        return RedirectResponse(url="/hub/auth/profile?error=owned_datasets", status_code=302)
    await session.commit()

    response = RedirectResponse(url="/hub/", status_code=302)
    clear_session_cookies(response)
    return response


@router.get("/logout")
async def auth_logout(request: Request) -> RedirectResponse:
    """Logout and redirect to OIDC provider logout."""
    settings = get_settings()
    hub_base_url = f"{settings.app_url}/hub"
    try:
        oidc_config = await get_oidc_config()
    except HTTPException:
        # An outage at the provider is not a verdict on the session: the
        # hub's own cookies go regardless, and only the provider-side sign-out
        # is skipped. Failing here left users unable to sign out at all.
        oidc_config = {}
    logout_url = oidc_config.get("end_session_endpoint")

    response = RedirectResponse(url="/hub/", status_code=302)
    clear_session_cookies(response)

    if logout_url:
        params = {
            "client_id": settings.effective_client_id,
            "post_logout_redirect_uri": hub_base_url,
        }
        response = RedirectResponse(url=f"{logout_url}?{urlencode(params)}", status_code=302)
        clear_session_cookies(response)

    return response
