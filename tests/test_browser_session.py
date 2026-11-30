"""A browser session holds the person's claims, never the provider's access token.

SURFconext EngineBlock issues access tokens of about 4.5 KB, over the 4 KB a
browser keeps for one cookie: a session stored as the token is dropped by the
browser and the person appears signed out straight after signing in. The claims
come from the userinfo endpoint, so the token's format does not matter either.
See docs/developer/architecture.md, *Sessions and expiry*.
"""

from __future__ import annotations

import time
from typing import Any
from unittest.mock import AsyncMock, patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import AsyncSession

from metaseed_hub.auth import TokenUser
from metaseed_hub.browser_session import (
    SESSION_COOKIE,
    MissingIdentityError,
    decode_session,
    encode_session,
    user_from_claims,
)
from metaseed_hub.main import create_app
from metaseed_hub.ui.routes.auth import REFRESH_TOKEN_COOKIE, RefreshResult
from tests.conftest import _test_database_url
from tests.factories import make_dataset, make_tenant, make_user

#: An access token the size SURFconext issues.
LARGE_ACCESS_TOKEN = "x" * 4600

CLAIMS = {
    "sub": "engineblock-pairwise-value",
    "voperson_id": "0a1b2c@sram.surf.nl",
    "email": "member@example.org",
    "name": "A Member",
    "eduperson_entitlement": ["urn:mace:surf.nl:sram:group:org:co"],
}


@pytest.fixture
async def app_db(session):
    from metaseed_hub.database import db

    await db.connect(_test_database_url())
    yield
    await db.disconnect()


def _user(**overrides: Any) -> TokenUser:
    fields: dict[str, Any] = {
        "sub": "0a1b2c@sram.surf.nl",
        "email": "member@example.org",
        "name": "A Member",
        "roles": [],
        "entitlements": ["urn:mace:surf.nl:sram:group:org:co"],
    }
    fields.update(overrides)
    return TokenUser(**fields)


class TestTheCookie:
    def test_it_reads_back_as_the_same_person(self) -> None:
        user = _user()
        assert decode_session(encode_session(user, lifetime=300)) == user

    def test_it_ends_when_its_lifetime_does(self) -> None:
        value = encode_session(_user(), lifetime=300, now=time.time() - 301)
        assert decode_session(value) is None

    def test_an_altered_cookie_is_no_session(self) -> None:
        value = encode_session(_user(), lifetime=300)
        assert decode_session(value[:-4] + "AAAA") is None
        assert decode_session("not a session") is None


class TestTheIdentifier:
    def test_it_is_the_claim_the_deployment_names(self) -> None:
        assert user_from_claims(CLAIMS, "voperson_id").sub == "0a1b2c@sram.surf.nl"
        assert user_from_claims(CLAIMS, "sub").sub == "engineblock-pairwise-value"

    def test_claims_without_it_sign_nobody_in(self) -> None:
        claims = {k: v for k, v in CLAIMS.items() if k != "voperson_id"}
        with pytest.raises(MissingIdentityError):
            user_from_claims(claims, "voperson_id")

    def test_an_identifier_sent_as_a_one_value_array_is_read(self) -> None:
        """SURFconext sends multi-valued attributes, voperson_id among them, as arrays."""
        claims = {**CLAIMS, "voperson_id": ["0a1b2c@sram.surf.nl"]}
        assert user_from_claims(claims, "voperson_id").sub == "0a1b2c@sram.surf.nl"

    def test_an_array_of_several_identifiers_signs_nobody_in(self) -> None:
        claims = {**CLAIMS, "voperson_id": ["0a1b2c@sram.surf.nl", "3d4e5f@sram.surf.nl"]}
        with pytest.raises(MissingIdentityError) as refused:
            user_from_claims(claims, "voperson_id")
        assert "0a1b2c" not in str(refused.value)

    def test_an_empty_array_signs_nobody_in(self) -> None:
        for value in ([], [""], [None]):
            with pytest.raises(MissingIdentityError):
                user_from_claims({**CLAIMS, "voperson_id": value}, "voperson_id")

    def test_the_name_is_given_and_family_name_when_both_are_released(self) -> None:
        """An institution may fill ``name`` in directory form."""
        claims = {
            **CLAIMS,
            "name": "Member, A. (amember)",
            "given_name": "A",
            "family_name": "Member",
        }
        assert user_from_claims(claims, "sub").name == "A Member"

    def test_without_both_parts_the_name_claim_is_used(self) -> None:
        assert user_from_claims({**CLAIMS, "given_name": "A"}, "sub").name == "A Member"

    def test_the_groups_are_read_whatever_their_shape(self) -> None:
        single = {**CLAIMS, "eduperson_entitlement": "urn:mace:surf.nl:sram:group:org:co"}
        assert user_from_claims(single, "sub").entitlements == [
            "urn:mace:surf.nl:sram:group:org:co"
        ]


def _fake_oidc_config() -> dict[str, Any]:
    return {
        "authorization_endpoint": "https://idp.example/auth",
        "token_endpoint": "https://idp.example/token",
        "userinfo_endpoint": "https://idp.example/userinfo",
        "issuer": "https://idp.example",
    }


class _TokenEndpoint:
    """Answers the code exchange with a SURFconext-sized access token."""

    posted: dict[str, Any] = {}

    def __init__(self, *_args: Any, **_kwargs: Any) -> None:
        pass

    async def __aenter__(self) -> _TokenEndpoint:
        return self

    async def __aexit__(self, *_exc: Any) -> None:
        return None

    async def post(self, _url: str, **kwargs: Any) -> Any:
        type(self).posted = kwargs

        class _Answer:
            status_code = 200

            @staticmethod
            def json() -> dict[str, Any]:
                return {
                    "access_token": LARGE_ACCESS_TOKEN,
                    "refresh_token": "refresh-1",
                    "expires_in": 900,
                }

        return _Answer()


def _sign_in(claim: str = "voperson_id") -> Any:
    settings_patch = patch(
        "metaseed_hub.ui.routes.auth.get_settings",
        return_value=_settings(oidc_user_id_claim=claim),
    )
    with (
        settings_patch,
        patch(
            "metaseed_hub.ui.routes.auth.get_oidc_config",
            AsyncMock(return_value=_fake_oidc_config()),
        ),
        patch("metaseed_hub.ui.routes.auth.httpx.AsyncClient", _TokenEndpoint),
        patch("metaseed_hub.auth.OIDCAuth.userinfo", AsyncMock(return_value=CLAIMS)),
    ):
        client = TestClient(create_app())
        client.cookies.set("metaseed_oauth_state", "state-1")
        return client.get(
            "/hub/auth/callback",
            params={"code": "good-code", "state": "state-1"},
            follow_redirects=False,
        )


def _settings(**overrides: Any) -> Any:
    from metaseed_hub.config import get_settings

    return get_settings().model_copy(update=overrides)


class TestSigningIn:
    async def test_the_session_cookie_holds_the_claims_and_fits_a_browser(self, app_db) -> None:
        response = _sign_in()

        session_value = response.cookies[SESSION_COOKIE]
        assert len(session_value) < 4000
        assert LARGE_ACCESS_TOKEN not in response.headers.get("set-cookie", "")
        assert decode_session(session_value).sub == "0a1b2c@sram.surf.nl"

    async def test_no_cookie_carries_the_access_token(self, app_db) -> None:
        response = _sign_in()

        for header in response.headers.get_list("set-cookie"):
            assert LARGE_ACCESS_TOKEN not in header
            assert not header.startswith("metaseed_access_token=")

    async def test_the_account_is_keyed_by_the_configured_claim(
        self, session: AsyncSession, app_db
    ) -> None:
        from sqlalchemy import select

        from metaseed_hub.models import User

        _sign_in("voperson_id")

        keys = (await session.execute(select(User.keycloak_id))).scalars().all()
        assert "0a1b2c@sram.surf.nl" in keys
        assert "engineblock-pairwise-value" not in keys

    async def test_the_client_secret_travels_in_the_request_body(self, app_db) -> None:
        _sign_in()

        assert _TokenEndpoint.posted["data"]["client_secret"]
        assert "auth" not in _TokenEndpoint.posted

    async def test_unreadable_claims_end_in_a_redirect_not_a_session(self, app_db) -> None:
        from metaseed_hub.auth import UserinfoError

        with (
            patch(
                "metaseed_hub.ui.routes.auth.get_oidc_config",
                AsyncMock(return_value=_fake_oidc_config()),
            ),
            patch("metaseed_hub.ui.routes.auth.httpx.AsyncClient", _TokenEndpoint),
            patch(
                "metaseed_hub.auth.OIDCAuth.userinfo",
                AsyncMock(side_effect=UserinfoError("down")),
            ),
        ):
            client = TestClient(create_app())
            client.cookies.set("metaseed_oauth_state", "state-1")
            response = client.get(
                "/hub/auth/callback",
                params={"code": "good-code", "state": "state-1"},
                follow_redirects=False,
            )

        assert response.headers["location"] == "/hub/?error=sign_in_failed"
        assert SESSION_COOKIE not in response.cookies

    async def test_the_sign_in_request_does_not_force_the_consent_screen(self, app_db) -> None:
        with patch(
            "metaseed_hub.ui.routes.auth.get_oidc_config",
            AsyncMock(return_value=_fake_oidc_config()),
        ):
            login = TestClient(create_app()).get("/hub/auth/login", follow_redirects=False)

        assert "prompt=" not in login.headers["location"]


@pytest.fixture
async def dataset(session: AsyncSession):
    from metaseed_hub.ui.dependencies import tenant_slug_for

    tenant = make_tenant(slug=tenant_slug_for("0a1b2c@sram.surf.nl"))
    session.add(tenant)
    await session.flush()
    session.add(make_user(tenant=tenant, keycloak_id="0a1b2c@sram.surf.nl", email="m@example.org"))
    owned = make_dataset(tenant=tenant, profile="ena", version="1.0")
    session.add(owned)
    await session.commit()
    return owned


class TestRenewing:
    async def test_an_expired_session_is_renewed_with_the_groups_read_again(
        self, dataset, app_db
    ) -> None:
        client = TestClient(create_app())
        stale = encode_session(_user(entitlements=[]), lifetime=300, now=time.time() - 400)
        client.cookies.set(SESSION_COOKIE, stale)
        client.cookies.set(REFRESH_TOKEN_COOKIE, "refresh-1")
        tokens = {"access_token": LARGE_ACCESS_TOKEN, "refresh_token": "refresh-2"}
        with (
            patch(
                "metaseed_hub.ui.app.refresh_access_token",
                AsyncMock(return_value=RefreshResult(tokens=tokens, rejected=False)),
            ),
            # The deployment default keys by ``sub``; here it is the owner's.
            patch(
                "metaseed_hub.auth.OIDCAuth.userinfo",
                AsyncMock(return_value={**CLAIMS, "sub": "0a1b2c@sram.surf.nl"}),
            ),
        ):
            response = client.get(f"/hub/datasets/{dataset.id}", follow_redirects=False)

        assert response.status_code == 200
        renewed = decode_session(response.cookies[SESSION_COOKIE])
        assert renewed.entitlements == CLAIMS["eduperson_entitlement"]
        assert response.cookies[REFRESH_TOKEN_COOKIE] == "refresh-2"

    async def test_a_live_session_is_not_renewed(self, dataset, app_db) -> None:
        client = TestClient(create_app())
        client.cookies.set(SESSION_COOKIE, encode_session(_user(), lifetime=300))
        client.cookies.set(REFRESH_TOKEN_COOKIE, "refresh-1")
        refresh = AsyncMock()
        with patch("metaseed_hub.ui.app.refresh_access_token", refresh):
            response = client.get(f"/hub/datasets/{dataset.id}", follow_redirects=False)

        assert response.status_code == 200
        refresh.assert_not_called()


class TestClaimsFromTheIdToken:
    """EngineBlock may state the identifier in the signed ID token rather than
    in userinfo; the hub reads both."""

    async def test_the_identifier_is_read_from_the_verified_id_token(self) -> None:
        from metaseed_hub.auth import OIDCAuth
        from metaseed_hub.config import get_settings

        auth = OIDCAuth(get_settings())
        with (
            patch.object(
                auth, "decode_jwt", AsyncMock(return_value={"voperson_id": "0a1b2c@sram.surf.nl"})
            ),
            patch.object(auth, "userinfo", AsyncMock(return_value={"sub": "pairwise"})),
        ):
            claims = await auth.sign_in_claims({"access_token": "a", "id_token": "i.d.t"})

        assert user_from_claims(claims, "voperson_id").sub == "0a1b2c@sram.surf.nl"

    async def test_an_id_token_that_does_not_verify_is_not_trusted(self) -> None:
        from jwt import InvalidSignatureError

        from metaseed_hub.auth import OIDCAuth
        from metaseed_hub.config import get_settings

        auth = OIDCAuth(get_settings())
        with (
            patch.object(auth, "decode_jwt", AsyncMock(side_effect=InvalidSignatureError("bad"))),
            patch.object(auth, "userinfo", AsyncMock(return_value={"sub": "pairwise"})),
        ):
            claims = await auth.sign_in_claims({"access_token": "a", "id_token": "forged"})

        assert "voperson_id" not in claims

    def test_a_missing_identifier_names_the_claims_that_came_but_not_their_values(
        self,
    ) -> None:
        claims = {"sub": "pairwise-value", "email": "member@example.org"}
        with pytest.raises(MissingIdentityError) as missing:
            user_from_claims(claims, "voperson_id")

        assert "email" in str(missing.value) and "sub" in str(missing.value)
        assert "member@example.org" not in str(missing.value)
        assert "pairwise-value" not in str(missing.value)
