"""Waits for a page a create redirects to, which say why when it never comes.

Browser tests that create a record wait for the redirect to its page. On CI
these waits time out now and then, with no server error and a green rerun
(#203), and a bare ``TimeoutException`` says nothing about the cause. On a
timeout this reports where the browser is, any open alert, the page's
notifications, the browser console, the state of a create page's name dialog,
the requests the page completed, the requests other than GET the browser sent
to the hub with what came back, and the database sessions that are waiting
on a lock or holding a transaction open, taken at the moment of the stall.

The sent requests come from Chrome's network log, which ``browser_options``
turns on for every browser test. They tell a form the browser never submitted
from a request the hub received and has not answered.
"""

from __future__ import annotations

import asyncio
import json
import re
from typing import Any

from selenium.common.exceptions import NoAlertPresentException, TimeoutException
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.support.ui import WebDriverWait

#: The page of one created record: ``/hub/datasets/<uuid>`` or ``/hub/spec-builder/<uuid>``.
_CREATED = {
    "dataset": re.compile(r"/hub/datasets/[0-9a-f-]{36}"),
    "spec": re.compile(r"/hub/spec-builder/[0-9a-f-]{36}"),
}

_SESSIONS = """
SELECT pid, state, wait_event_type, wait_event,
       round(extract(epoch FROM now() - xact_start)::numeric, 1) AS xact_seconds,
       pg_blocking_pids(pid) AS blocked_by, left(query, 200) AS query
FROM pg_stat_activity
WHERE datname = current_database() AND pid <> pg_backend_pid()
  AND (state <> 'idle' OR wait_event_type = 'Lock')
"""


def browser_options() -> Options:
    """Headless Chrome sized for the hub's layouts, with its network log on.

    ``wait_for_created`` reads the log on a stall; a driver built from other
    options cannot say what it sent.
    """
    options = Options()
    options.add_argument("--headless=new")
    options.add_argument("--window-size=1400,1000")
    options.add_argument("--no-sandbox")
    # The console as well: with only the network log turned on Chrome keeps no
    # console log, and a stalled create reported an empty one (#203).
    options.set_capability("goog:loggingPrefs", {"performance": "ALL", "browser": "ALL"})
    return options


def sent_requests(log: list[dict[str, Any]], base: str) -> list[str]:
    """The requests other than GET the browser sent to ``base``, with what came back.

    Args:
        log: Chrome's performance log, as ``driver.get_log("performance")`` returns it.
        base: The hub's address; requests to other hosts are left out.

    Returns:
        One line per request: ``POST <url>: 303``, ``...: failed, <error>`` or
        ``...: no answer yet``. A redirect arrives as the next request under the
        same id, so its status is the answer to the request before it.
    """
    sent: dict[str, list[dict[str, str]]] = {}
    for entry in log:
        event = json.loads(entry["message"])["message"]
        params = event.get("params", {})
        requests = sent.setdefault(params.get("requestId", ""), [])
        if event["method"] == "Network.requestWillBeSent":
            if "redirectResponse" in params and requests:
                requests[-1]["answer"] = str(params["redirectResponse"]["status"])
            request = params["request"]
            requests.append({"method": request["method"], "url": request["url"]})
        elif event["method"] == "Network.responseReceived" and requests:
            requests[-1]["answer"] = str(params["response"]["status"])
        elif event["method"] == "Network.loadingFailed" and requests:
            requests[-1]["answer"] = f"failed, {params.get('errorText', '')}"
    return [
        f"{request['method']} {request['url']}: {request.get('answer', 'no answer yet')}"
        for requests in sent.values()
        for request in requests
        if request["method"] != "GET" and request["url"].startswith(base)
    ]


def wait_for_created(driver: Any, kind: str, timeout: float = 45) -> str:
    """Wait for the browser to reach the page of the record it just created.

    Args:
        driver: The browser session.
        kind: ``"dataset"`` or ``"spec"``.
        timeout: Seconds to wait.

    Returns:
        The record's id, read from the address.

    Raises:
        AssertionError: When the page is not reached in time, with what the
            browser and the database showed at that moment.
    """
    pattern = _CREATED[kind]
    try:
        WebDriverWait(driver, timeout).until(lambda d: pattern.search(d.current_url))
    except TimeoutException:
        raise AssertionError(
            f"the created {kind}'s page was not reached in {timeout:g} s\n" + _diagnosis(driver)
        ) from None
    match = pattern.search(driver.current_url)
    assert match is not None, driver.current_url
    return match.group(0).rsplit("/", 1)[1]


def _diagnosis(driver: Any) -> str:
    """What the browser and the database show, each part reported even if another fails."""
    parts: list[str] = []
    try:
        parts.append(f"alert open: {driver.switch_to.alert.text!r}")
    except NoAlertPresentException:
        pass
    for label, read in (
        ("address", lambda: driver.current_url),
        ("notifications", lambda: driver.execute_script(_NOTIFICATIONS)),
        ("completed requests", lambda: driver.execute_script(_REQUESTS)),
        ("sent requests", lambda: sent_requests(driver.get_log("performance"), _base(driver))),
        ("console", lambda: [e["message"][:300] for e in driver.get_log("browser")]),
        ("name dialog", lambda: driver.execute_script(_NAME_DIALOG)),
        ("database sessions", _database_sessions),
    ):
        try:
            parts.append(f"{label}: {json.dumps(read(), default=str, indent=1)}")
        # A diagnosis that fails on one part still reports the others.
        except Exception as exc:  # noqa: BLE001
            parts.append(f"{label}: could not be read ({type(exc).__name__}: {exc})")
    return "\n".join(parts)


def _base(driver: Any) -> str:
    """The scheme and host of the page the browser is on."""
    match = re.match(r"[a-z]+://[^/]+", driver.current_url)
    return match.group(0) if match else driver.current_url


_NOTIFICATIONS = """
return [...document.querySelectorAll('.notification, .alert, [role=alert]')]
    .filter(e => e.offsetParent !== null && e.innerText.trim())
    .map(e => e.innerText.trim().slice(0, 300));
"""

#: The state of a create page's name dialog: both stalls of 2027-01-01 sat on
#: one and sent nothing (#203). Its Create submits only when a name is typed
#: and a way to start is pending, so these say which of the two was missing.
_NAME_DIALOG = """
const dialog = document.getElementById('name-dialog');
if (!dialog) return null;
const field = dialog.querySelector('input[type=text]');
const submit = dialog.querySelector('[type=submit]');
return {
    open: !dialog.classList.contains('hidden'),
    name: field ? field.value : null,
    create_button: submit ? submit.textContent.trim() : null,
    create_disabled: submit ? submit.disabled : null,
    pending: typeof pendingCreate === 'undefined' ? 'no script' : pendingCreate !== null,
};
"""

#: Requests the page has completed; one still in flight is not listed.
_REQUESTS = """
return performance.getEntriesByType('resource')
    .filter(e => ['fetch', 'xmlhttprequest'].includes(e.initiatorType))
    .map(e => `${e.name} ${e.responseStatus || ''} ${Math.round(e.duration)} ms`);
"""


def _database_sessions() -> list[dict[str, Any]]:
    """Sessions of the hub's database that are busy, waiting on a lock, or holding a transaction."""
    from sqlalchemy import text
    from sqlalchemy.ext.asyncio import create_async_engine

    from metaseed_hub.config import get_settings

    async def _read() -> list[dict[str, Any]]:
        engine = create_async_engine(get_settings().database_url)
        try:
            async with engine.connect() as connection:
                rows = await connection.execute(text(_SESSIONS))
                return [dict(row._mapping) for row in rows]
        finally:
            await engine.dispose()

    return asyncio.run(_read())
