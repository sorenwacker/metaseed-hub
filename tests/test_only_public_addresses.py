"""Outside debug mode the hub contacts only public https addresses a user names.

The SEEK instance and the BrAPI import address are typed by users, and the
hub's server makes the requests from inside the hosting institution's network
(docs/administration.md, *Addresses the hub contacts*).
"""

from __future__ import annotations

import socket
from contextlib import contextmanager
from unittest.mock import AsyncMock, patch

import httpcore
import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from metaseed_hub.auth import TokenUser
from metaseed_hub.config import get_settings
from metaseed_hub.main import create_app
from metaseed_hub.models import SeekConnection
from metaseed_hub.outbound import (
    AddressRefusedError,
    client_for_user_addresses,
    is_public_address,
    public_only_client,
    require_public_url,
)
from tests.conftest import _test_database_url, enable_every_feature
from tests.factories import make_tenant, make_user

_INTERNAL = ["http://127.0.0.1:8081", "https://127.0.0.1:8081", "https://169.254.169.254"]


@pytest.mark.parametrize(
    "address",
    [
        "127.0.0.1",
        "::1",
        "10.1.2.3",
        "172.16.0.1",
        "192.168.1.1",
        "fc00::1",
        "169.254.169.254",
        "fe80::1",
        "100.64.0.1",
        "224.0.0.1",
        "0.0.0.0",  # noqa: S104
        "::ffff:127.0.0.1",
        "240.0.0.1",
    ],
)
def test_an_internal_address_is_not_public(address: str) -> None:
    assert not is_public_address(address)


@pytest.mark.parametrize("address", ["8.8.8.8", "2001:4860:4860::8888"])
def test_a_global_address_is_public(address: str) -> None:
    assert is_public_address(address)


def _resolving_to(*addresses: str):
    def resolve(host, port, *args, **kwargs):
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (a, port or 443)) for a in addresses]

    return resolve


def test_http_is_refused_before_resolution() -> None:
    def resolve(*args, **kwargs):
        raise AssertionError("an http address was resolved")

    with pytest.raises(AddressRefusedError):
        require_public_url("http://seek.example.org", resolve=resolve)


def test_a_name_resolving_to_an_internal_address_is_refused() -> None:
    with pytest.raises(AddressRefusedError):
        require_public_url("https://seek.example.org", resolve=_resolving_to("10.0.0.5"))


def test_one_internal_address_among_public_ones_is_refused() -> None:
    resolve = _resolving_to("8.8.8.8", "127.0.0.1")
    with pytest.raises(AddressRefusedError):
        require_public_url("https://seek.example.org", resolve=resolve)


def test_a_name_resolving_to_public_addresses_is_accepted() -> None:
    checked = require_public_url("https://seek.example.org", resolve=_resolving_to("8.8.8.8"))
    assert checked == ["8.8.8.8"]


@contextmanager
def _connections_recorded():
    """Every TCP connection httpcore opens, by the address it dials."""
    dialled: list[str] = []
    original = httpcore.SyncBackend.connect_tcp

    def record(self, host, port, *args, **kwargs):
        dialled.append(host)
        return original(self, host, port, *args, **kwargs)

    with patch.object(httpcore.SyncBackend, "connect_tcp", record):
        yield dialled


def test_the_client_checks_the_address_it_connects_to(monkeypatch: pytest.MonkeyPatch) -> None:
    """A public-looking name that resolves to loopback at connection time is
    refused there, before any connection is opened."""
    monkeypatch.setattr("metaseed_hub.outbound.socket.getaddrinfo", _resolving_to("127.0.0.1"))
    with _connections_recorded() as dialled, public_only_client(timeout=2) as client:
        with pytest.raises(AddressRefusedError):
            client.get("https://seek.example.org/projects")
    assert dialled == []


def test_the_client_refuses_http() -> None:
    with _connections_recorded() as dialled, public_only_client(timeout=2) as client:
        with pytest.raises(AddressRefusedError):
            client.get("http://127.0.0.1:8081/")
    assert dialled == []


def test_the_client_follows_no_redirect_and_ignores_proxy_settings() -> None:
    with public_only_client(timeout=2) as client:
        assert client.follow_redirects is False
        assert client._trust_env is False


@pytest.fixture
def _deployed(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("DEBUG", "false")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


@pytest.fixture
def _debugging(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("DEBUG", "true")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


@pytest.mark.usefixtures("_deployed")
def test_a_deployment_gets_the_guarded_client() -> None:
    client = client_for_user_addresses(timeout=2)
    assert isinstance(client, httpx.Client)
    with client, pytest.raises(AddressRefusedError):
        client.get("http://127.0.0.1:8081/")


@pytest.mark.usefixtures("_debugging")
def test_debug_mode_gets_no_guard() -> None:
    """A development hub reaches the SEEK on localhost:3333."""
    assert client_for_user_addresses(timeout=2) is None


# --- SEEK ------------------------------------------------------------------


@pytest.fixture
async def seek_user(session: AsyncSession):
    from metaseed_hub.database import db
    from metaseed_hub.ui.dependencies import tenant_slug_for

    tenant = make_tenant(slug=tenant_slug_for("kc-1"))
    session.add(tenant)
    await session.flush()
    user = make_user(tenant=tenant, keycloak_id="kc-1", email="u@example.org")
    session.add(user)
    await session.flush()
    await enable_every_feature(session, user.id)
    await session.commit()
    await db.connect(_test_database_url())
    yield
    await db.disconnect()


async def _save_seek_url(url: str) -> httpx.Response:
    user = TokenUser(sub="kc-1", email="u@example.org", name="U", roles=[], entitlements=[])
    with patch(
        "metaseed_hub.ui.dependencies.get_current_user_from_cookie",
        AsyncMock(return_value=user),
    ):
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=create_app()), base_url="https://test"
        ) as client:
            page = await client.get("/hub/seek")
            csrf = page.text.split('name="csrf_token" value="')[1].split('"')[0]
            return await client.post(
                "/hub/seek/settings",
                data={"url": url, "api_key": "k", "csrf_token": csrf},
                cookies=page.cookies,
            )


@pytest.mark.asyncio
@pytest.mark.usefixtures("_deployed", "seek_user")
@pytest.mark.parametrize("url", _INTERNAL)
async def test_an_internal_seek_address_is_never_contacted(url: str, session: AsyncSession) -> None:
    with _connections_recorded() as dialled:
        response = await _save_seek_url(url)

    assert response.status_code == 303
    assert dialled == []
    stored = (await session.execute(select(SeekConnection))).scalar_one()
    assert "only public addresses over https" in (stored.last_error or "")
    assert "Nothing answered" not in (stored.last_error or "")


# --- BrAPI -----------------------------------------------------------------


@pytest.fixture
async def import_tenant(session: AsyncSession):
    from metaseed_hub.ui.dependencies import tenant_slug_for

    tenant = make_tenant(slug=tenant_slug_for("kc-import"))
    session.add(tenant)
    await session.flush()
    session.add(make_user(tenant=tenant, keycloak_id="kc-import", email="importer@example.org"))
    await session.commit()
    return tenant


@pytest.mark.asyncio
@pytest.mark.usefixtures("_deployed")
@pytest.mark.parametrize("address", [f"{url}/brapi/v2" for url in _INTERNAL])
async def test_an_internal_brapi_address_is_not_imported(
    address: str, session: AsyncSession, import_tenant
) -> None:
    from metaseed_hub.ui.services.repository_import import import_record

    def importer(*args, **kwargs):
        raise AssertionError("the importer ran against an internal address")

    token = TokenUser(sub="kc-import", email="importer@example.org", name="I", roles=[])
    with patch("metaseed.brapi.import_brapi", importer):
        outcome = await import_record(session, import_tenant.id, "miappe", address, token)

    assert outcome.status == "failed"
    assert "only public addresses over https" in outcome.detail
