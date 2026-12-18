"""Browser E2E: the explorer's MD, CSV and HTML buttons give the comparison report (#408).

The route has its own tests; this follows the path a person takes: choose two
versions, Compare, press a download button. MD and CSV download, so the
browser saves them to a directory the test reads; HTML opens a page in a new
tab, whose address the test records and reads.

Marked ``selenium``. Needs the docker stack (``make up``), the hub on
http://localhost:7001 (``make dev`` or ``make next``), and Chrome.
"""

from __future__ import annotations

import time

import pytest

pytest.importorskip("selenium")
from selenium.webdriver.common.by import By  # noqa: E402
from selenium.webdriver.support import expected_conditions as EC  # noqa: E402, N812
from selenium.webdriver.support.ui import Select, WebDriverWait  # noqa: E402

from tests.test_selenium_export import BASE, _login, driver  # noqa: E402, F401

pytestmark = pytest.mark.selenium

PAIR = "miappe-1.1-vs-miappe-1.2"

_RECORD_OPENED = """
window.openedReports = [];
window.open = function (url) { window.openedReports.push(url); return null; };
"""

_FETCH = """
const done = arguments[arguments.length - 1];
fetch(arguments[0]).then(r => r.text()).then(done, e => done('fetch failed: ' + e));
"""


def _choose(browser, side: str, version: str) -> None:
    wait = WebDriverWait(browser, 20)
    Select(
        wait.until(EC.visibility_of_element_located((By.ID, f"{side}-profile")))
    ).select_by_value("miappe")
    wait.until(
        lambda d: (
            version
            in [
                o.get_attribute("value")
                for o in Select(d.find_element(By.ID, f"{side}-version")).options
            ]
        )
    )
    Select(browser.find_element(By.ID, f"{side}-version")).select_by_value(version)


def _downloaded(directory, name: str) -> str:
    """The text of a finished download, once Chrome has renamed it into place."""
    deadline = time.monotonic() + 20
    path = directory / name
    while not path.is_file():
        assert time.monotonic() < deadline, sorted(p.name for p in directory.iterdir())
        time.sleep(0.2)
    return path.read_text(encoding="utf-8")


def test_the_report_buttons_give_the_change_report(driver, tmp_path) -> None:  # noqa: F811
    driver.execute_cdp_cmd(
        "Browser.setDownloadBehavior", {"behavior": "allow", "downloadPath": str(tmp_path)}
    )
    _login(driver)
    driver.get(f"{BASE}/hub/explore/")
    _choose(driver, "base", "1.1")
    _choose(driver, "compare", "1.2")
    driver.find_element(By.ID, "compare-btn").click()
    wait = WebDriverWait(driver, 30)
    html_button = wait.until(
        EC.visibility_of_element_located((By.CSS_SELECTOR, '[data-testid="export-html"]'))
    )
    assert not driver.find_element(By.ID, "export-xlsx").is_displayed()

    driver.find_element(By.CSS_SELECTOR, '[data-testid="export-markdown"]').click()
    markdown = _downloaded(tmp_path, f"{PAIR}.md")
    assert "## Version bump" in markdown
    assert "## Breaking changes (" in markdown

    driver.find_element(By.CSS_SELECTOR, '[data-testid="export-csv"]').click()
    header, *rows = _downloaded(tmp_path, f"{PAIR}.csv").strip().splitlines()
    assert header == "target,kind,compatibility,attribute,old,new"
    assert any(",breaking," in row for row in rows)

    driver.execute_script(_RECORD_OPENED)
    html_button.click()
    (url,) = driver.execute_script("return window.openedReports.splice(0);")
    assert url.endswith("/hub/explore/report/html/miappe/1.1,miappe/1.2")
    assert "<h2>Version bump</h2>" in driver.execute_async_script(_FETCH, url)
