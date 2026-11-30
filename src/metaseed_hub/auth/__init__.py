"""OIDC authentication integration (supports Keycloak, SRAM, and other providers)."""

import logging
from dataclasses import dataclass
from dataclasses import field as dc_field
from typing import Annotated, Any

import httpx
import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jwt import PyJWK, PyJWTError
from sqlalchemy.ext.asyncio import AsyncSession

from metaseed_hub.config import Settings, get_settings
from metaseed_hub.database import get_session

security = HTTPBearer()
logger = logging.getLogger("metaseed_hub")

ALLOWED_SIGNING_ALGORITHMS: tuple[str, ...] = (
    "RS256",
    "RS384",
    "RS512",
    "ES256",
    "ES384",
    "ES512",
    "PS256",
    "PS384",
    "PS512",
)
"""The JWT algorithms token verification accepts. Ours, not the IdP's.

The discovery document's ``id_token_signing_alg_values_supported`` is the
issuer describing itself, and it was passed straight into ``jwt.decode`` — so
an IdP advertising ``HS256`` would have verification treat the public RSA key,
a public value, as a shared secret, letting anyone mint valid tokens. The
allowed set is fixed and asymmetric only.
"""


@dataclass
class TokenUser:
    """User information extracted from JWT token."""

    sub: str  # Subject ID (provider-agnostic)
    email: str
    name: str
    roles: list[str]
    # Group membership as the identity provider states it, always from
    # ``eduperson_entitlement`` and never from ``roles`` -- ``roles`` means a
    # Keycloak realm role in development and a SRAM group URN in production, so
    # anything reading it behaves differently per issuer. Read per request from
    # the verified token rather than stored, so it cannot go stale.
    entitlements: list[str] = dc_field(default_factory=list)

    @property
    def keycloak_id(self) -> str:
        """Alias for backwards compatibility."""
        return self.sub


class UserinfoError(Exception):
    """The provider's userinfo endpoint gave no claims."""


def entitlement_list(payload: dict[str, Any]) -> list[str]:
    """``eduperson_entitlement`` as a list, whatever shape the IdP sent.

    A single-valued claim arrives as a bare string rather than a list, and an
    IdP may omit it entirely.
    """
    from metaseed_hub.entitlements import ENTITLEMENT_CLAIM

    raw = payload.get(ENTITLEMENT_CLAIM) or []
    if isinstance(raw, str):
        return [raw]
    return [value for value in raw if isinstance(value, str)]


class OIDCAuth:
    """OIDC authentication handler using discovery."""

    def __init__(self, settings: Settings) -> None:
        """Initialize with settings.

        Args:
            settings: Application settings containing OIDC configuration.
        """
        self._settings = settings
        self._jwks: dict[str, list[dict[str, str]]] | None = None
        self._oidc_config: dict[str, Any] | None = None
        self._userinfo_cache: dict[str, tuple[float, list[str]]] = {}

    async def get_oidc_config(self) -> dict[str, Any]:
        """Fetch OIDC discovery document.

        Returns:
            OIDC configuration dictionary.

        Raises:
            HTTPException: If discovery document cannot be fetched.
        """
        if self._oidc_config is not None:
            return self._oidc_config

        # The one fetch of the discovery document: the route module kept a
        # second implementation with its own cache, which is how the two came
        # to differ on the timeout and the wording of the failure.
        discovery_url = self._settings.oidc_discovery_url
        async with httpx.AsyncClient() as client:
            try:
                response = await client.get(discovery_url, timeout=10.0)
                response.raise_for_status()
                self._oidc_config = response.json()
                return self._oidc_config
            except httpx.HTTPStatusError as e:
                raise HTTPException(
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    detail=(
                        f"OIDC discovery failed: {e.response.status_code} from {discovery_url}"
                    ),
                ) from e
            except httpx.HTTPError as e:
                # Covers connect errors, timeouts, and all other transport failures.
                raise HTTPException(
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    detail=f"OIDC provider not reachable at {self._settings.effective_issuer}",
                ) from e

    async def get_jwks(self) -> dict[str, list[dict[str, str]]]:
        """Fetch JWKS from OIDC provider.

        Returns:
            JWKS dictionary containing public keys.

        Raises:
            HTTPException: If JWKS cannot be fetched.
        """
        if self._jwks is not None:
            return self._jwks

        oidc_config = await self.get_oidc_config()
        jwks_uri = oidc_config.get("jwks_uri")
        if not jwks_uri:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="OIDC provider does not provide jwks_uri",
            )

        async with httpx.AsyncClient() as client:
            try:
                response = await client.get(jwks_uri)
                response.raise_for_status()
                self._jwks = response.json()
                return self._jwks
            except httpx.HTTPError as e:
                raise HTTPException(
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    detail=f"Failed to fetch JWKS: {e}",
                ) from e

    @staticmethod
    def _find_key(jwks: dict[str, list[dict[str, str]]], kid: str | None) -> dict[str, str] | None:
        """Find the signing key matching ``kid`` in a JWKS document."""
        for key in jwks.get("keys", []):
            if key.get("kid") == kid:
                return key
        return None

    async def _get_signing_key(self, kid: str | None) -> dict[str, str]:
        """Resolve the signing key for ``kid``, refreshing the JWKS if needed.

        If no key matches (e.g. after the provider rotated signing keys), the
        cached JWKS is invalidated and fetched once more before giving up, so a
        long-lived process does not reject valid tokens until restart.

        Raises:
            HTTPException: 401 if no matching key is found after a refresh.
        """
        jwks = await self.get_jwks()
        rsa_key = self._find_key(jwks, kid)
        if rsa_key is None:
            self._jwks = None
            jwks = await self.get_jwks()
            rsa_key = self._find_key(jwks, kid)
        if rsa_key is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Unable to find appropriate key",
            )
        return rsa_key

    async def userinfo(self, token: str) -> dict[str, Any]:
        """The claims the provider's userinfo endpoint releases for ``token``.

        Raises:
            UserinfoError: When the provider names no endpoint, cannot be
                reached, or does not answer 200 with a JSON object.
        """
        config = await self.get_oidc_config()
        endpoint = config.get("userinfo_endpoint")
        if not endpoint:
            raise UserinfoError("the provider names no userinfo endpoint")
        try:
            async with httpx.AsyncClient() as client:
                response = await client.get(
                    endpoint, headers={"Authorization": f"Bearer {token}"}, timeout=10.0
                )
        except (httpx.HTTPError, OSError) as exc:
            raise UserinfoError(f"userinfo not reachable: {exc}") from exc
        if response.status_code != 200:
            raise UserinfoError(f"userinfo answered {response.status_code}")
        try:
            claims = response.json()
        except ValueError as exc:
            raise UserinfoError("userinfo did not answer with JSON") from exc
        if not isinstance(claims, dict):
            raise UserinfoError("userinfo did not answer with claims")
        return claims

    async def _userinfo_entitlements(self, token: str) -> list[str]:
        """Entitlements from the userinfo endpoint, cached for the token's life.

        Returns an empty list rather than raising when the endpoint is
        unreachable: entitlements gate optional features, and a hiccup there
        must not turn into a failed request.
        """
        import hashlib
        import time

        key = hashlib.sha256(token.encode()).hexdigest()
        cached = self._userinfo_cache.get(key)
        if cached and cached[0] > time.monotonic():
            return cached[1]
        try:
            entitlements = entitlement_list(await self.userinfo(token))
        except (UserinfoError, HTTPException):
            return []
        # Bounded cache: userinfo is one network call per unseen token, and a
        # token is presented on every request for its whole lifetime.
        if len(self._userinfo_cache) > 512:
            self._userinfo_cache.clear()
        self._userinfo_cache[key] = (time.monotonic() + 300, entitlements)
        return entitlements

    async def decode_jwt(self, token: str) -> dict[str, Any]:
        """The claims of a JWT this provider signed for this hub.

        Checks the signature against the provider's keys, the audience (this
        hub's client ID), the issuer and the expiry. Used for access tokens
        presented as bearers and for the ID token at sign-in.

        Raises:
            PyJWTError: When any check fails.
            HTTPException: When the provider's keys cannot be fetched.
        """
        oidc_config = await self.get_oidc_config()
        kid = jwt.get_unverified_header(token).get("kid")
        rsa_key = await self._get_signing_key(kid)
        # The algorithm list is OURS (asymmetric only), never the discovery
        # document's -- see ALLOWED_SIGNING_ALGORITHMS for why trusting the
        # issuer's own list would let it downgrade verification to symmetric.
        payload: dict[str, Any] = jwt.decode(
            token,
            PyJWK(rsa_key).key,
            algorithms=list(ALLOWED_SIGNING_ALGORITHMS),
            audience=self._settings.effective_client_id,
            issuer=oidc_config.get("issuer", self._settings.effective_issuer),
        )
        return payload

    async def sign_in_claims(self, tokens: dict[str, Any]) -> dict[str, Any]:
        """Who signed in: the verified ID token's claims, completed by userinfo.

        The ID token is where an OpenID provider states the identity, signed
        for this hub; userinfo adds what the provider releases there. Where
        both carry a claim, userinfo's value is kept. An ID token that does
        not verify is left out, not trusted.

        Raises:
            UserinfoError: When userinfo gives no claims.
        """
        claims: dict[str, Any] = {}
        id_token = tokens.get("id_token")
        if isinstance(id_token, str) and id_token:
            try:
                claims.update(await self.decode_jwt(id_token))
            except (PyJWTError, HTTPException) as exc:
                logger.warning("The ID token did not verify and was ignored: %s", exc)
        claims.update(await self.userinfo(str(tokens["access_token"])))
        return claims

    async def verify_token(self, token: str) -> TokenUser:
        """Verify JWT token and extract user information.

        Args:
            token: JWT access token from OIDC provider.

        Returns:
            TokenUser with extracted user information.

        Raises:
            HTTPException: If token is invalid or expired.
        """
        try:
            payload = await self.decode_jwt(token)

            # Roles are Keycloak realm roles and nothing else. Group
            # membership has its own field below; the old fallback that poured
            # entitlements into roles made the list mean a different thing per
            # issuer, and admin checks inherited the ambiguity.
            roles = payload.get("realm_access", {}).get("roles", [])

            entitlements = entitlement_list(payload)
            if not entitlements:
                # SRAM does not put eduperson_entitlement in the access token —
                # only the userinfo endpoint carries the full claims. Falling
                # back (cached per token) keeps one code path for both issuers
                # instead of a dev-only feature that dies on deployment.
                entitlements = await self._userinfo_entitlements(token)

            return TokenUser(
                sub=payload.get("sub", ""),
                email=payload.get("email", ""),
                name=payload.get("name", payload.get("preferred_username", "")),
                roles=roles,
                entitlements=entitlements,
            )

        except PyJWTError as e:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail=f"Invalid token: {e}",
            ) from e


_auth_instance: OIDCAuth | None = None


def get_oidc_auth(settings: Settings = Depends(get_settings)) -> OIDCAuth:
    """Get or create OIDCAuth instance.

    Args:
        settings: Application settings.

    Returns:
        OIDCAuth instance.
    """
    global _auth_instance
    if _auth_instance is None:
        _auth_instance = OIDCAuth(settings)
    return _auth_instance


async def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials, Depends(security)],
    auth: Annotated[OIDCAuth, Depends(get_oidc_auth)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> TokenUser:
    """FastAPI dependency to get the current authenticated user.

    Accepts either an OIDC access token or a personal access token. A browser
    presents the first; a script or an agent cannot obtain one, because getting
    it requires the interactive sign-in flow. Without the second the REST API is
    reachable only from a browser session, which is why pushing a dataset from
    the ``metaseed`` library had no usable credential.

    Args:
        credentials: HTTP Bearer credentials from request.
        auth: OIDCAuth instance.
        session: Database session, for personal access tokens.

    Returns:
        The authenticated user, whichever credential was presented.

    Raises:
        HTTPException: If neither form authenticates.
    """
    presented = credentials.credentials
    # One resolver for every credential, shared with the MCP endpoint.
    from metaseed_hub.bearers import BearerError, resolve_bearer

    try:
        bearer = await resolve_bearer(session, presented, verify_oidc=auth.verify_token)
    except BearerError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail=exc.detail,
            headers={"WWW-Authenticate": "Bearer"} if exc.status_code == 401 else None,
        ) from exc
    return bearer.token_user


async def verify_token(token: str) -> TokenUser:
    """Standalone function to verify a token against the application settings.

    Args:
        token: JWT access token.

    Returns:
        TokenUser extracted from the JWT token.
    """
    # Reuse the shared singleton so the OIDC discovery and JWKS caches are
    # shared across requests instead of refetched on every call. The singleton
    # keeps the settings it was constructed with, so alternate settings cannot
    # be honored here; callers needing a different issuer must construct their
    # own OIDCAuth.
    auth = get_oidc_auth(get_settings())
    return await auth.verify_token(token)


__all__ = [
    "OIDCAuth",
    "TokenUser",
    "UserinfoError",
    "entitlement_list",
    "get_current_user",
    "get_oidc_auth",
    "verify_token",
]
