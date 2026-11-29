"""Tests for OIDC route error handling in metaseed_hub.ui.routes.auth.

Covers the failure modes a user can hit mid sign-in: an unreachable or slow
OIDC provider during discovery must surface as the documented 503, and a
transport failure during the token exchange must produce the same friendly
redirect as any other exchange failure instead of an unhandled 500.
"""

from collections.abc import Generator
from typing import Any
from unittest.mock import AsyncMock, Mock, patch

import httpx
import pytest
from fastapi import HTTPException
from fastapi.responses import RedirectResponse

import metaseed_hub.ui.routes.auth as auth_routes


@pytest.fixture(autouse=True)
def _reset_oidc_config_cache() -> Generator[None, None, None]:
    """Each test starts and ends with a fresh OIDCAuth, so no discovery cache leaks."""
    import metaseed_hub.auth as auth_module

    auth_module._auth_instance = None
    yield
    auth_module._auth_instance = None


class _FakeResponse:
    """Minimal stand-in for an httpx.Response."""

    def __init__(self, payload: dict[str, Any], status_code: int = 200) -> None:
        self._payload = payload
        self.status_code = status_code

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            raise httpx.HTTPStatusError(
                "error", request=Mock(), response=Mock(status_code=self.status_code)
            )

    def json(self) -> dict[str, Any]:
        return self._payload


def _fake_async_client(
    handler: Any,
) -> tuple[type, dict[str, Any]]:
    """Build an httpx.AsyncClient replacement delegating get/post to ``handler``.

    Returns:
        The client class and a dict recording the keyword arguments of the last
        request.
    """
    recorded: dict[str, Any] = {}

    class _Client:
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            pass

        async def __aenter__(self) -> "_Client":
            return self

        async def __aexit__(self, *exc: Any) -> None:
            return None

        async def get(self, url: str, **kwargs: Any) -> Any:
            recorded.update(kwargs)
            return handler(url)

        async def post(self, url: str, **kwargs: Any) -> Any:
            recorded.update(kwargs)
            return handler(url)

    return _Client, recorded


class TestAuthCallbackTokenExchange:
    """auth_callback turns token-exchange failures into user-facing redirects."""

    @staticmethod
    def _request_with_state(state: str) -> Mock:
        request = Mock()
        request.cookies = {auth_routes.STATE_COOKIE: state}
        return request

    @staticmethod
    def _settings() -> Mock:
        settings = Mock()
        settings.app_url = "https://hub.example.org"
        settings.effective_client_id = "hub"
        settings.effective_client_secret = "secret"
        settings.debug = False
        return settings

    @pytest.mark.asyncio
    async def test_transport_error_redirects_instead_of_500(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """An IdP blip during the exchange redirects with token_exchange_failed."""

        def _raise(_url: str) -> Any:
            raise httpx.ConnectError("idp down")

        client_cls, _ = _fake_async_client(_raise)
        monkeypatch.setattr(auth_routes.httpx, "AsyncClient", client_cls)

        with (
            patch.object(auth_routes, "get_settings", return_value=self._settings()),
            patch.object(
                auth_routes,
                "get_oidc_config",
                new=AsyncMock(return_value={"token_endpoint": "https://idp.example.org/token"}),
            ),
        ):
            response = await auth_routes.auth_callback(
                self._request_with_state("state-1"),
                session=Mock(),
                code="the-code",
                state="state-1",
            )

        assert isinstance(response, RedirectResponse)
        assert response.status_code == 302
        assert response.headers["location"] == "/hub/?error=token_exchange_failed"

    @pytest.mark.asyncio
    async def test_timeout_error_redirects_instead_of_500(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """A token-endpoint timeout redirects with token_exchange_failed."""

        def _raise(_url: str) -> Any:
            raise httpx.ReadTimeout("idp too slow")

        client_cls, _ = _fake_async_client(_raise)
        monkeypatch.setattr(auth_routes.httpx, "AsyncClient", client_cls)

        with (
            patch.object(auth_routes, "get_settings", return_value=self._settings()),
            patch.object(
                auth_routes,
                "get_oidc_config",
                new=AsyncMock(return_value={"token_endpoint": "https://idp.example.org/token"}),
            ),
        ):
            response = await auth_routes.auth_callback(
                self._request_with_state("state-1"),
                session=Mock(),
                code="the-code",
                state="state-1",
            )

        assert isinstance(response, RedirectResponse)
        assert response.headers["location"] == "/hub/?error=token_exchange_failed"

    @pytest.mark.asyncio
    async def test_token_exchange_sets_explicit_timeout(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """The token-exchange POST carries an explicit timeout."""
        client_cls, recorded = _fake_async_client(
            lambda _url: _FakeResponse({"error": "invalid_grant"}, status_code=400)
        )
        monkeypatch.setattr(auth_routes.httpx, "AsyncClient", client_cls)

        with (
            patch.object(auth_routes, "get_settings", return_value=self._settings()),
            patch.object(
                auth_routes,
                "get_oidc_config",
                new=AsyncMock(return_value={"token_endpoint": "https://idp.example.org/token"}),
            ),
        ):
            response = await auth_routes.auth_callback(
                self._request_with_state("state-1"),
                session=Mock(),
                code="the-code",
                state="state-1",
            )

        assert recorded["timeout"] == 10.0
        assert response.headers["location"] == "/hub/?error=token_exchange_failed"


def test_the_session_cookie_is_single_sourced() -> None:
    """Readers and writers of the session cookie share one constant.

    The reader (ui.dependencies) and the writers (routes.auth, which the
    middleware calls) must not silently diverge.
    """
    from metaseed_hub import browser_session
    from metaseed_hub.ui import dependencies

    assert auth_routes.SESSION_COOKIE is browser_session.SESSION_COOKIE
    assert dependencies.SESSION_COOKIE is browser_session.SESSION_COOKIE


class TestLogout:
    """Logout ends the hub session whether or not the identity provider answers."""

    @staticmethod
    def _settings() -> Any:
        from types import SimpleNamespace

        return SimpleNamespace(app_url="https://hub.example.org", effective_client_id="hub")

    @staticmethod
    def _cookies_cleared(response: Any) -> bool:
        cleared = [h for h in response.headers.getlist("set-cookie") if "max-age=0" in h.lower()]
        return any(auth_routes.SESSION_COOKIE in h for h in cleared) and any(
            auth_routes.REFRESH_TOKEN_COOKIE in h for h in cleared
        )

    @pytest.mark.asyncio
    async def test_logout_ends_the_provider_session_when_it_answers(self) -> None:
        with (
            patch.object(auth_routes, "get_settings", return_value=self._settings()),
            patch.object(
                auth_routes,
                "get_oidc_config",
                new=AsyncMock(
                    return_value={"end_session_endpoint": "https://idp.example.org/logout"}
                ),
            ),
        ):
            response = await auth_routes.auth_logout(Mock())
        assert response.status_code == 302
        assert response.headers["location"].startswith("https://idp.example.org/logout?")
        assert self._cookies_cleared(response)

    @pytest.mark.asyncio
    async def test_logout_still_clears_the_session_when_the_provider_is_unreachable(
        self,
    ) -> None:
        """get_oidc_config raises the documented 503 on any transport failure;
        logout then failed outright and the cookies stayed, so nobody could
        sign out during a provider outage. An outside outage must not
        invalidate the user's action."""

        with (
            patch.object(auth_routes, "get_settings", return_value=self._settings()),
            patch.object(
                auth_routes,
                "get_oidc_config",
                new=AsyncMock(side_effect=HTTPException(status_code=503, detail="idp down")),
            ),
        ):
            response = await auth_routes.auth_logout(Mock())
        assert response.status_code == 302
        assert response.headers["location"] == "/hub/"
        assert self._cookies_cleared(response)
