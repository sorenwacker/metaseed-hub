"""Requests to addresses a user names reach only public https addresses.

The SEEK instance and the BrAPI import address are typed by users, and the
hub's server makes those requests from inside the hosting institution's
network. Outside debug mode they go only to ``https`` addresses whose every
resolved address is public (docs/administration.md, *Addresses the hub
contacts*).

The HTTP client checks at connection time: it resolves the name itself,
checks every address, and dials the address it checked, so a name that changes
what it resolves to between a check and the connection gains nothing. TLS
still verifies the certificate against the name.
"""

from __future__ import annotations

import ipaddress
import socket
from collections.abc import Callable
from typing import Any
from urllib.parse import urlsplit

import httpcore
import httpx

from metaseed_hub.config import get_settings

#: ``socket.getaddrinfo``'s shape; injected in tests.
Resolver = Callable[..., list[tuple[Any, ...]]]


class AddressRefusedError(httpx.ConnectError):
    """The hub does not contact this address."""

    def __init__(self, host: str) -> None:
        """Name the host without saying what was found there.

        Args:
            host: The host as the user gave it.
        """
        super().__init__(
            f"The hub contacts only public addresses over https, and {host} is not one."
        )


def is_public_address(address: str) -> bool:
    """Whether an IP address is globally routable.

    Loopback, private, shared (``100.64.0.0/10``), link-local (which includes
    cloud metadata services), multicast, reserved and unspecified addresses
    are not. An IPv4 address written as IPv6 is judged as IPv4.

    Args:
        address: An IPv4 or IPv6 address.
    """
    ip = ipaddress.ip_address(address.split("%", 1)[0])
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
        ip = ip.ipv4_mapped
    return ip.is_global and not ip.is_multicast


def _public_addresses(host: str, port: int, resolve: Resolver) -> list[str]:
    """Every address ``host`` resolves to, if all of them are public.

    Raises:
        AddressRefusedError: If any is not, or the name has none.
    """
    try:
        ipaddress.ip_address(host.strip("[]"))
        candidates = [host.strip("[]")]
    except ValueError:
        candidates = [str(info[4][0]) for info in resolve(host, port, type=socket.SOCK_STREAM)]
    if not candidates or not all(is_public_address(a) for a in candidates):
        raise AddressRefusedError(host)
    return candidates


def require_public_url(url: str, resolve: Resolver = socket.getaddrinfo) -> list[str]:
    """Refuse a URL the hub will not contact.

    Args:
        url: The address as the user gave it.
        resolve: Name resolution, ``socket.getaddrinfo`` unless a test says otherwise.

    Returns:
        The addresses the host resolves to, every one of them public.

    Raises:
        AddressRefusedError: If it is not ``https``, or its host resolves to
            any address that is not public.
    """
    parts = urlsplit(url.strip())
    host = parts.hostname or url
    if parts.scheme != "https" or not parts.hostname:
        raise AddressRefusedError(host)
    return _public_addresses(parts.hostname, parts.port or 443, resolve)


class _PublicOnlyBackend(httpcore.SyncBackend):
    """Dials only the public address it resolved and checked."""

    def connect_tcp(
        self,
        host: str,
        port: int,
        timeout: float | None = None,
        local_address: str | None = None,
        socket_options: Any = None,
    ) -> httpcore.NetworkStream:
        address = _public_addresses(host, port, socket.getaddrinfo)[0]
        return super().connect_tcp(address, port, timeout, local_address, socket_options)


class _PublicOnlyTransport(httpx.HTTPTransport):
    """An httpx transport that refuses ``http`` and non-public addresses."""

    def __init__(self) -> None:
        super().__init__(trust_env=False)
        # httpx offers no parameter for the backend; the pool reads this
        # attribute for each new connection. Covered by
        # tests/test_only_public_addresses.py, which fails if it stops working.
        self._pool._network_backend = _PublicOnlyBackend()

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        if request.url.scheme != "https":
            raise AddressRefusedError(request.url.host)
        return super().handle_request(request)


def public_only_client(timeout: float) -> httpx.Client:
    """An HTTP client that contacts only public https addresses.

    It follows no redirect and ignores proxy settings from the environment,
    so the address it checks is the one it connects to.

    Args:
        timeout: Seconds to wait for each answer.
    """
    return httpx.Client(
        transport=_PublicOnlyTransport(),
        timeout=timeout,
        follow_redirects=False,
        trust_env=False,
    )


def client_for_user_addresses(timeout: float) -> httpx.Client | None:
    """The HTTP client for requests to an address a user gave.

    The guarded client outside debug mode; None in debug mode, so the caller
    uses its own default and a development hub reaches ``localhost``. The
    caller's client (a SEEK client, say) holds it for as long as it lives.

    Args:
        timeout: Seconds to wait for each answer.
    """
    if get_settings().debug:
        return None
    return public_only_client(timeout)


def refuse_unless_public(url: str) -> None:
    """Refuse an address a user gave, outside debug mode.

    For an importer that makes its own connections: the check runs before it,
    and the importer resolves the name again on its own.

    Args:
        url: The address.

    Raises:
        AddressRefusedError: Outside debug mode, if the hub does not contact it.
    """
    if not get_settings().debug:
        require_public_url(url)
