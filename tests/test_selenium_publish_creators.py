"""Browser: the Publish dialog takes as many creators as a release needs.

See docs/datasets/publishing.md, *Publishing*. Marked ``selenium``: needs the
docker stack (``make up``), the app on http://localhost:7001, and Chrome.
"""

from __future__ import annotations

import pytest

pytest.importorskip("selenium")
from selenium.webdriver.common.by import By  # noqa: E402
from selenium.webdriver.support import expected_conditions as EC  # noqa: E402, N812
from selenium.webdriver.support.ui import WebDriverWait  # noqa: E402

from tests.test_selenium_export import BASE, driver  # noqa: E402, F401
from tests.test_selenium_graph import _dataset_with_example_data  # noqa: E402

pytestmark = pytest.mark.selenium

_ROW = '#publish-dialog .publish-creator-list [data-testid="publish-creator"]'


def _rows(browser) -> list:
    return [r for r in browser.find_elements(By.CSS_SELECTOR, _ROW) if r.is_displayed()]


def test_creators_are_added_and_removed(driver) -> None:  # noqa: F811
    dataset_id = _dataset_with_example_data(driver)
    driver.get(f"{BASE}/hub/datasets/{dataset_id}")
    WebDriverWait(driver, 20).until(
        EC.visibility_of_element_located((By.CSS_SELECTOR, '[data-testid="publish-button"]'))
    ).click()
    add = WebDriverWait(driver, 10).until(
        EC.visibility_of_element_located((By.CSS_SELECTOR, '[data-testid="add-creator"]'))
    )
    assert len(_rows(driver)) == 1

    for _ in range(4):
        add.click()
    WebDriverWait(driver, 10).until(lambda d: len(_rows(d)) == 5)

    _rows(driver)[2].find_element(By.CSS_SELECTOR, "[data-remove-creator]").click()
    WebDriverWait(driver, 10).until(lambda d: len(_rows(d)) == 4)
    assert not _rows(driver)[0].find_elements(By.CSS_SELECTOR, "[data-remove-creator]"), (
        "the first row is the publisher and stays"
    )
