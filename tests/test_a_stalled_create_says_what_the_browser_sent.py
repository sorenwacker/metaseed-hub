"""A stalled create says whether the browser sent its request and what came back.

The waits for a created record's page time out on CI now and then (#203). The
page's own resource list holds only the fetches it completed, so it could not
tell a form the browser never submitted from a request the hub received and
never answered. Chrome's network log can: ``sent_requests`` reads it.
"""

from __future__ import annotations

import json
from typing import Any

from tests.selenium_waits import browser_options, sent_requests

BASE = "http://localhost:7001"


def _entry(method: str, **params: Any) -> dict[str, Any]:
    """One entry of Chrome's performance log, as ``driver.get_log`` returns it."""
    return {"message": json.dumps({"message": {"method": method, "params": params}})}


def _sent(request_id: str, method: str, url: str, **extra: Any) -> dict[str, Any]:
    return _entry(
        "Network.requestWillBeSent",
        requestId=request_id,
        request={"method": method, "url": url},
        **extra,
    )


def test_a_post_with_no_answer_is_reported_as_waiting() -> None:
    log = [
        _sent("1", "GET", f"{BASE}/hub/datasets/new"),
        _entry("Network.responseReceived", requestId="1", response={"status": 200}),
        _sent("2", "POST", f"{BASE}/hub/datasets"),
    ]

    assert sent_requests(log, BASE) == [f"POST {BASE}/hub/datasets: no answer yet"]


def test_a_redirect_is_the_answer_to_the_post_that_caused_it() -> None:
    log = [
        _sent("2", "POST", f"{BASE}/hub/datasets"),
        _sent(
            "2",
            "GET",
            f"{BASE}/hub/datasets/0b0b0b0b-0000-0000-0000-000000000000",
            redirectResponse={"status": 303},
        ),
        _entry("Network.responseReceived", requestId="2", response={"status": 200}),
    ]

    assert sent_requests(log, BASE) == [f"POST {BASE}/hub/datasets: 303"]


def test_a_request_the_network_dropped_names_the_error() -> None:
    log = [
        _sent("3", "POST", f"{BASE}/hub/spec-builder/new"),
        _entry("Network.loadingFailed", requestId="3", errorText="net::ERR_CONNECTION_RESET"),
    ]

    assert sent_requests(log, BASE) == [
        f"POST {BASE}/hub/spec-builder/new: failed, net::ERR_CONNECTION_RESET"
    ]


def test_requests_to_other_hosts_are_left_out() -> None:
    log = [_sent("4", "POST", "http://localhost:7080/realms/metaseed/login-actions")]

    assert sent_requests(log, BASE) == []


def test_a_browser_records_its_console() -> None:
    """A stall in a create dialog reports the console (#203).

    Two stalls on 2027-01-01 reported no request and an empty console, but
    with only the network log turned on Chrome kept no console log, so an
    error thrown by the dialog's script could not have shown.
    """
    prefs = browser_options().to_capabilities()["goog:loggingPrefs"]

    assert prefs.get("browser") == "ALL"
