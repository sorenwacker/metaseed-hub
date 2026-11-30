"""A browser session: the signed-in person's claims, encrypted into one cookie.

The provider's access token is read once, to fetch the claims from userinfo,
and never stored: SURFconext's are about 4.5 KB, over the 4 KB a browser keeps
for one cookie, and their format is not standardised. The cookie carries the
claims and an expiry instead, encrypted with the key ``SECRET_KEY`` derives.
See docs/developer/architecture.md, *Sessions and expiry*.
"""

from __future__ import annotations

import json
import logging
import time
from typing import Any

from metaseed_hub.auth import TokenUser, entitlement_list
from metaseed_hub.crypto import decrypt_secret, encrypt_secret

logger = logging.getLogger("metaseed_hub")

SESSION_COOKIE = "metaseed_session"

#: A session's lifetime when the provider did not say how long its access
#: token lives.
DEFAULT_LIFETIME = 3600

#: What a browser reliably keeps for one cookie, name and attributes included.
BROWSER_COOKIE_LIMIT = 4096


class MissingIdentityError(Exception):
    """The claims lack the claim that identifies a person on this hub."""


def user_from_claims(claims: dict[str, Any], id_claim: str) -> TokenUser:
    """The person the provider's claims describe.

    Args:
        claims: What the userinfo endpoint released.
        id_claim: The claim that keys accounts, as ``OIDC_USER_ID_CLAIM`` names it.

    Raises:
        MissingIdentityError: When ``id_claim`` is absent, empty, or an array
            of several values, since signing in under another claim or the
            wrong value would open somebody else's account or an empty new one.
    """
    identifier = claims.get(id_claim)
    # SURFconext sends multi-valued attributes as arrays, voperson_id among them.
    if isinstance(identifier, list) and len(identifier) == 1:
        identifier = identifier[0]
    if not isinstance(identifier, str) or not identifier:
        # The names only, never the values: enough to see whether the claim
        # is missing or arrives under another name, without logging a person.
        raise MissingIdentityError(
            f"the provider released no {id_claim!r} claim; it released: "
            + ", ".join(sorted(claims))
        )
    roles = (claims.get("realm_access") or {}).get("roles") or []
    return TokenUser(
        sub=identifier,
        email=str(claims.get("email") or ""),
        name=_display_name(claims),
        roles=[r for r in roles if isinstance(r, str)],
        entitlements=entitlement_list(claims),
    )


def _display_name(claims: dict[str, Any]) -> str:
    """Given and family name when both are released, else ``name``.

    An institution may fill ``name`` in directory form, "Family, G. (username)".
    """
    given, family = claims.get("given_name"), claims.get("family_name")
    if isinstance(given, str) and isinstance(family, str) and given.strip() and family.strip():
        return f"{given.strip()} {family.strip()}"
    return str(claims.get("name") or claims.get("preferred_username") or "")


def encode_session(user: TokenUser, *, lifetime: int, now: float | None = None) -> str:
    """The cookie value for ``user``, valid for ``lifetime`` seconds from ``now``."""
    payload = {
        "sub": user.sub,
        "email": user.email,
        "name": user.name,
        "roles": user.roles,
        "entitlements": user.entitlements,
        "exp": (time.time() if now is None else now) + lifetime,
    }
    value = encrypt_secret(json.dumps(payload, separators=(",", ":")))
    if len(value) > BROWSER_COOKIE_LIMIT - 200:
        # Named so the cause is found: a browser drops the cookie silently and
        # the person looks signed out right after signing in.
        logger.warning(
            "The session cookie for %s is %d bytes; browsers drop cookies over %d",
            user.sub,
            len(value),
            BROWSER_COOKIE_LIMIT,
        )
    return value


def decode_session(value: str, now: float | None = None) -> TokenUser | None:
    """The person a session cookie names, or None when it is altered or expired."""
    plain = decrypt_secret(value)
    if plain is None:
        return None
    try:
        payload = json.loads(plain)
        if float(payload["exp"]) <= (time.time() if now is None else now):
            return None
        return TokenUser(
            sub=str(payload["sub"]),
            email=str(payload["email"]),
            name=str(payload["name"]),
            roles=list(payload["roles"]),
            entitlements=list(payload["entitlements"]),
        )
    except (ValueError, KeyError, TypeError):
        return None
