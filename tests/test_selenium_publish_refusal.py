"""Browser: a publish the hub refuses says why, inside the Publish dialog.

The refusal answered 400, which htmx discards, so the dialog did not change and
the reason was never read. metaseed's notifications.js now shows such an
answer where the request would have put it. See docs/datasets/publishing.md.
Marked ``selenium``: needs the docker stack (``make up``), the app on
http://localhost:7001, and Chrome.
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


def test_a_refused_publish_says_why_in_the_dialog(driver) -> None:  # noqa: F811
    dataset_id = _dataset_with_example_data(driver)
    driver.get(f"{BASE}/hub/datasets/{dataset_id}")
    WebDriverWait(driver, 20).until(
        EC.visibility_of_element_located((By.CSS_SELECTOR, '[data-testid="publish-button"]'))
    ).click()
    dialog = WebDriverWait(driver, 10).until(
        EC.visibility_of_element_located((By.ID, "publish-dialog"))
    )
    dialog.find_element(By.CSS_SELECTOR, 'input[name="curator_orcid"]').send_keys("123")
    dialog.find_element(By.CSS_SELECTOR, 'input[name="personal_data_checked"]').click()
    dialog.find_element(By.CSS_SELECTOR, 'button[type="submit"]').click()

    refusal = WebDriverWait(driver, 15).until(
        EC.visibility_of_element_located(
            (By.CSS_SELECTOR, '#publish-dialog [data-testid="publish-refused"]')
        )
    )
    assert "123 is not an ORCID iD" in refusal.text
    assert f"/hub/datasets/{dataset_id}" in driver.current_url, "nothing was released"
