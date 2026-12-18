"""Browser E2E: publish a release to everyone, read its public record, unpublish it.

The routes have their own tests; this follows the path through the pages,
where the steps meet: the dataset's Publish dialog makes a release and opens
its page, the release has a public record that anyone reads without signing in
and the catalogue lists, and Unpublish withdraws it, takes it out of the
catalogue and leaves the record saying why. See docs/datasets/publishing.md.

The test ends by unpublishing, so the developer's catalogue keeps no entry of
it. Marked ``selenium``. Needs the docker stack (``make up``), the hub on
http://localhost:7001 (``make dev`` or ``make next``), and Chrome.
"""

from __future__ import annotations

import re

import pytest

pytest.importorskip("selenium")
from selenium.common.exceptions import (  # noqa: E402
    ElementClickInterceptedException,
    StaleElementReferenceException,
)
from selenium.webdriver.common.by import By  # noqa: E402
from selenium.webdriver.support import expected_conditions as EC  # noqa: E402, N812
from selenium.webdriver.support.ui import Select, WebDriverWait  # noqa: E402

from tests.test_selenium_export import BASE, driver  # noqa: E402, F401
from tests.test_selenium_graph import _dataset_with_example_data  # noqa: E402

pytestmark = pytest.mark.selenium

_RELEASE_PAGE = re.compile(r"/hub/releases/([0-9a-f-]{36})$")

#: What anyone reads: the request carries no session cookie.
_ANONYMOUS = """
const done = arguments[arguments.length - 1];
fetch(arguments[0], {credentials: 'omit', headers: {Accept: arguments[1]}})
    .then(r => r.text().then(body => done([r.status, body])))
    .catch(error => done([0, String(error)]));
"""

REASON = "Published by a browser test"

_SWAPPED = (StaleElementReferenceException, ElementClickInterceptedException)


def _anonymous(browser, path: str, accept: str = "*/*") -> tuple[int, str]:
    status, body = browser.execute_async_script(_ANONYMOUS, f"{BASE}{path}", accept)
    return status, body


def _catalogued(browser) -> str:
    status, body = _anonymous(browser, "/hub/catalog", "application/ld+json")
    assert status == 200, body
    return body


def _unpublish(browser, release_id: str, wait: WebDriverWait) -> None:
    browser.get(f"{BASE}/hub/releases/{release_id}")
    wait.until(
        EC.element_to_be_clickable((By.CSS_SELECTOR, '[data-testid="manage-release"] summary'))
    ).click()
    unpublish = browser.find_element(By.CSS_SELECTOR, '[data-testid="unpublish-release"]')
    unpublish.find_element(By.NAME, "reason").send_keys(REASON)
    unpublish.find_element(By.CSS_SELECTOR, "button[type='submit']").click()
    wait.until(EC.alert_is_present()).accept()
    wait.until(
        EC.visibility_of_element_located((By.CSS_SELECTOR, '[data-testid="release-withdrawn"]'))
    )


def test_a_release_to_everyone_is_catalogued_until_it_is_unpublished(driver) -> None:  # noqa: F811
    wait = WebDriverWait(driver, 30, ignored_exceptions=_SWAPPED)
    dataset_id = _dataset_with_example_data(driver)
    driver.get(f"{BASE}/hub/datasets/{dataset_id}")
    name = wait.until(
        EC.visibility_of_element_located((By.CSS_SELECTOR, ".sidebar-dataset-name"))
    ).text

    wait.until(
        EC.element_to_be_clickable((By.CSS_SELECTOR, '[data-testid="publish-button"]'))
    ).click()
    dialog = wait.until(EC.visibility_of_element_located((By.ID, "publish-dialog")))
    Select(dialog.find_element(By.ID, "publish-audience")).select_by_value("")
    dialog.find_element(By.NAME, "personal_data_checked").click()
    dialog.find_element(By.CSS_SELECTOR, ".publish-dataset-form button[type='submit']").click()
    wait.until(lambda d: _RELEASE_PAGE.search(d.current_url))
    release_id = _RELEASE_PAGE.search(driver.current_url)[1]

    withdrawn = False
    try:
        citation = wait.until(
            EC.visibility_of_element_located((By.CSS_SELECTOR, '[data-testid="release-citation"]'))
        )
        assert f"{name}, release 1" in citation.text

        status, record = _anonymous(driver, f"/hub/releases/{release_id}/record.jsonld")
        assert status == 200, record
        assert name in record
        assert release_id in _catalogued(driver)

        _unpublish(driver, release_id, wait)
        withdrawn = True
        assert release_id not in _catalogued(driver)
        status, page = _anonymous(driver, f"/hub/releases/{release_id}", "text/html")
        assert status == 200, page
        assert 'data-testid="public-record-withdrawn"' in page
        assert REASON in page
    finally:
        # A release published to everyone is public: never leave one behind,
        # and the dataset cannot be deleted while it is live.
        if not withdrawn:
            _unpublish(driver, release_id, wait)
