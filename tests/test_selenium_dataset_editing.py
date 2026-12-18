"""Browser E2E: edit a record of a dataset, see the change in its history, validate, comment.

The routes behind each step have their own tests; these follow the path a
person takes through the dataset page, where the steps meet: the entity tree
opens a form in the editor, Save Changes stores it, the overview's History tab
lists the save and its Diff names the changed value, Validate reports on the
dataset, and the Comments tab posts a comment. See docs/datasets/.

Marked ``selenium``. Needs the docker stack (``make up``), the hub on
http://localhost:7001 (``make dev`` or ``make next``), and Chrome.
"""

from __future__ import annotations

import uuid

import pytest

pytest.importorskip("selenium")
from selenium.common.exceptions import (  # noqa: E402
    ElementClickInterceptedException,
    StaleElementReferenceException,
)
from selenium.webdriver.common.by import By  # noqa: E402
from selenium.webdriver.support import expected_conditions as EC  # noqa: E402, N812
from selenium.webdriver.support.ui import WebDriverWait  # noqa: E402

from tests.test_selenium_export import BASE, driver  # noqa: E402, F401
from tests.test_selenium_graph import _dataset_with_example_data  # noqa: E402

pytestmark = pytest.mark.selenium

#: The PRIDE example's root record, as the tree labels it, and its title.
ROOT_ID = "PXD-EXAMPLE-HELA-HEATSHOCK"
ROOT_TITLE = "Phosphoproteomic dynamics of HeLa cells during acute heat shock"

_SWAPPED = (StaleElementReferenceException, ElementClickInterceptedException)


def _wait(browser, timeout: float = 20) -> WebDriverWait:
    return WebDriverWait(browser, timeout, ignored_exceptions=_SWAPPED)


def _visible(browser, css: str):
    return _wait(browser).until(EC.visibility_of_element_located((By.CSS_SELECTOR, css)))


def _click(browser, css: str) -> None:
    """Click ``css`` once htmx has stopped swapping it out."""

    def clicked(d) -> bool:
        element = d.find_element(By.CSS_SELECTOR, css)
        if not element.is_displayed():
            return False
        d.execute_script(
            "arguments[0].scrollIntoView({block: 'center', behavior: 'instant'});", element
        )
        element.click()
        return True

    _wait(browser).until(clicked)


def _click_text(browser, xpath: str) -> None:
    def clicked(d) -> bool:
        element = d.find_element(By.XPATH, xpath)
        if not element.is_displayed():
            return False
        d.execute_script(
            "arguments[0].scrollIntoView({block: 'center', behavior: 'instant'});", element
        )
        element.click()
        return True

    _wait(browser).until(clicked)


def _open_root_record(browser, dataset_id: str) -> None:
    browser.get(f"{BASE}/hub/datasets/{dataset_id}")
    _click_text(browser, f"//*[@id='entity-tree']//a[normalize-space()='{ROOT_ID}']")
    _visible(browser, "#entity-edit-form [name='title']")


def _open_overview_tab(browser, tab: str) -> None:
    _click_text(browser, "//button[contains(@class, 'back-btn') and contains(., 'Overview')]")
    _click(browser, f'.overview-tab[data-tab="{tab}"]')
    _visible(browser, f"#tab-{tab}")


def test_an_edited_record_is_saved_and_its_change_is_in_the_history(driver) -> None:  # noqa: F811
    dataset_id = _dataset_with_example_data(driver)
    _open_root_record(driver, dataset_id)
    new_title = f"Edited in the browser {uuid.uuid4().hex[:8]}"

    title = driver.find_element(By.CSS_SELECTOR, "#entity-edit-form [name='title']")
    title.clear()
    title.send_keys(new_title)
    _click_text(
        driver, "//div[@class='entity-form-actions']/button[normalize-space()='Save Changes']"
    )
    _visible(driver, "#editor .success-message")

    # Stored, not only shown: a fresh page reads it back.
    _open_root_record(driver, dataset_id)
    assert _visible(driver, "#entity-edit-form [name='title']").get_attribute("value") == new_title

    _open_overview_tab(driver, "history")
    _click_text(
        driver, "(//*[@data-testid='timeline-version'])[1]//button[normalize-space()='Diff']"
    )
    diff = _visible(driver, ".version-diff-detail")
    field = diff.find_element(
        By.XPATH, ".//div[@class='diff-field'][span[@class='diff-field-name']='title:']"
    )
    assert field.find_element(By.CLASS_NAME, "diff-old").text == ROOT_TITLE
    assert field.find_element(By.CLASS_NAME, "diff-new").text == new_title


def test_validate_reports_a_required_value_that_is_missing(driver) -> None:  # noqa: F811
    dataset_id = _dataset_with_example_data(driver)
    driver.get(f"{BASE}/hub/datasets/{dataset_id}")
    _click_text(driver, "//div[@class='sidebar-actions-row']/button[normalize-space()='Validate']")
    assert "entities are valid" in _visible(driver, "#editor .validation-summary").text

    # The form's own Validate checks what is typed, before it is saved.
    _open_root_record(driver, dataset_id)
    driver.find_element(By.CSS_SELECTOR, "#entity-edit-form [name='title']").clear()
    _click_text(driver, "//div[@class='entity-form-actions']/button[normalize-space()='Validate']")
    _wait(driver).until(
        lambda d: "title" in d.find_element(By.ID, "validation-result").text.lower()
    )


def test_a_posted_comment_is_listed_on_the_dataset(driver) -> None:  # noqa: F811
    dataset_id = _dataset_with_example_data(driver)
    _open_root_record(driver, dataset_id)
    _open_overview_tab(driver, "comments")
    text = f"A comment from the browser test {uuid.uuid4().hex[:8]}"

    box = _visible(driver, "#tab-comments textarea[name='content']")
    box.send_keys(text)
    _click(driver, "#tab-comments .comment-add-form button[type='submit']")

    _wait(driver).until(
        lambda d: (
            text
            in [c.text for c in d.find_elements(By.CSS_SELECTOR, "#comments-list .comment-content")]
        )
    )


#: metaseed's unsaved-form.js asks this before a typed form is replaced (#410).
LEAVE_QUESTION = "This form has changes that are not saved. Leave it and lose them?"


def test_leaving_a_typed_form_asks_first(driver) -> None:  # noqa: F811
    """#410: ← Overview replaced the form and dropped what was typed, without a word."""
    dataset_id = _dataset_with_example_data(driver)
    _open_root_record(driver, dataset_id)
    typed = f"Typed and not saved {uuid.uuid4().hex[:8]}"
    title = driver.find_element(By.CSS_SELECTOR, "#entity-edit-form [name='title']")
    title.clear()
    title.send_keys(typed)
    overview = "//button[contains(@class, 'back-btn') and contains(., 'Overview')]"

    _click_text(driver, overview)
    alert = _wait(driver, 10).until(EC.alert_is_present())
    assert alert.text == LEAVE_QUESTION
    alert.dismiss()
    assert _visible(driver, "#entity-edit-form [name='title']").get_attribute("value") == typed

    _click_text(driver, overview)
    _wait(driver, 10).until(EC.alert_is_present()).accept()
    _visible(driver, '.overview-tab[data-tab="history"]')
    assert not driver.find_elements(By.ID, "entity-edit-form")
