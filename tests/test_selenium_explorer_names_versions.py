"""Browser E2E: the explorer names each compared version and hides by state.

Comparing MIAPPE 1.1 with 1.2, the *Show/Hide* switches read *miappe* and
*miappe*, and unticking *Common* hid every entity present in both profiles,
changed ones included, so the canvas of differences went empty. The page now
calls metaseed's nameProfiles/profileName and nodeIsVisible (docs/explorer.md,
*Filtering*).

Marked ``selenium``. Needs the docker stack (``make up``), the hub on
http://localhost:7001 (``make dev`` or ``make next``), and Chrome.
"""

from __future__ import annotations

import pytest

pytest.importorskip("selenium")
from selenium.webdriver.common.by import By  # noqa: E402
from selenium.webdriver.support import expected_conditions as EC  # noqa: E402, N812
from selenium.webdriver.support.ui import WebDriverWait  # noqa: E402

from tests.test_selenium_explorer_report import _choose  # noqa: E402
from tests.test_selenium_export import BASE, _login, driver  # noqa: E402, F401

pytestmark = pytest.mark.selenium

_STATES = "return ERD.getNodes().get().map(n => n.data.diff_type);"


def _compare(driver) -> None:  # noqa: F811
    _login(driver)
    driver.get(f"{BASE}/hub/explore/")
    _choose(driver, "base", "1.1")
    _choose(driver, "compare", "1.2")
    driver.find_element(By.ID, "compare-btn").click()
    WebDriverWait(driver, 30).until(EC.visibility_of_element_located((By.ID, "filter-section")))


def test_the_switches_name_each_version(driver) -> None:  # noqa: F811
    _compare(driver)

    labels = [
        e.text for e in driver.find_elements(By.CSS_SELECTOR, "#filter-section .filter-label")
    ]
    assert labels == ["Only in MIAPPE 1.1", "Only in MIAPPE 1.2", "Unchanged"]


def test_hiding_the_unchanged_leaves_the_changes(driver) -> None:  # noqa: F811
    _compare(driver)
    assert "modified" in driver.execute_script(_STATES), "the pair needs a changed entity"

    driver.find_element(By.ID, "show-common").click()

    states = driver.execute_script(_STATES)
    assert "modified" in states
    assert "unchanged" not in states
