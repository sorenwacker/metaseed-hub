"""Browser E2E: build a specification past its name: entity, field, preview, checks.

`test_selenium_create_specification.py` stops once the draft is named. This
follows on through the builder: Add Entity opens the entity in the editor, the
add-field form adds a field to it, Preview shows both in the YAML, and the
Checks tab reports on the draft. See docs/specifications/.

Marked ``selenium``. Needs the docker stack (``make up``), the hub on
http://localhost:7001 (``make dev`` or ``make next``), and Chrome.
"""

from __future__ import annotations

import pytest

pytest.importorskip("selenium")
from selenium.common.exceptions import (  # noqa: E402
    ElementClickInterceptedException,
    StaleElementReferenceException,
)
from selenium.webdriver.common.actions.action_builder import ActionBuilder  # noqa: E402
from selenium.webdriver.common.by import By  # noqa: E402
from selenium.webdriver.support import expected_conditions as EC  # noqa: E402, N812
from selenium.webdriver.support.ui import Select, WebDriverWait  # noqa: E402

from tests.selenium_records import record_name  # noqa: E402
from tests.selenium_waits import wait_for_created  # noqa: E402
from tests.test_selenium_export import BASE, _login, driver  # noqa: E402, F401

pytestmark = pytest.mark.selenium

ENTITY = "TestSample"
FIELD = "test_weight"
LIST_FIELD = "test_parts"

_SWAPPED = (StaleElementReferenceException, ElementClickInterceptedException)


def _wait(browser, timeout: float = 20) -> WebDriverWait:
    return WebDriverWait(browser, timeout, ignored_exceptions=_SWAPPED)


def _visible(browser, css: str):
    return _wait(browser).until(EC.visibility_of_element_located((By.CSS_SELECTOR, css)))


def _click(browser, css: str) -> None:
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


_NODE_ON_SCREEN = """
const network = ERD.getNetwork();
const id = arguments[0];
if (!network || !ERD.getNodes().get(id)) return null;
const at = network.canvasToDOM(network.getPositions([id])[id]);
const box = network.body.container.getBoundingClientRect();
return [box.left + at.x, box.top + at.y];
"""


def _click_node(browser, name: str) -> None:
    """Click the entity's node on the graph, as a person opens an entity.

    Adding an entity rebuilds the graph, whose layout then settles; the click
    waits for the node to stand still where it is drawn.
    """
    seen: list = []

    def settled(d) -> bool:
        seen.append(d.execute_script(_NODE_ON_SCREEN, name))
        return seen[-1] is not None and len(seen) > 1 and seen[-1] == seen[-2]

    WebDriverWait(browser, 20, poll_frequency=0.5).until(settled)
    x, y = seen[-1]
    actions = ActionBuilder(browser)
    actions.pointer_action.move_to_location(int(x), int(y)).click()
    actions.perform()


def _add_field(browser, name: str, field_type: str) -> None:
    _visible(browser, ".add-field-inline input[name='name']").send_keys(name)
    Select(
        browser.find_element(By.CSS_SELECTOR, ".add-field-inline select[name='field_type']")
    ).select_by_value(field_type)
    _click(browser, ".add-field-inline button[type='submit']")
    _wait(browser).until(
        lambda d: name in d.find_element(By.ID, "editor-content").get_attribute("textContent")
    )


def _checks(browser) -> tuple[str, list[str]]:
    """Open the Checks tab afresh; its summary line and the problems it lists."""
    for panel in browser.find_elements(By.CSS_SELECTOR, "#checks-panel .validation-results"):
        browser.execute_script("arguments[0].remove();", panel)
    _click(browser, ".sidebar-tab[data-tab='checks']")
    summary = _visible(browser, "#checks-panel .validation-summary strong").text
    problems = [
        li.text
        for li in browser.find_elements(By.CSS_SELECTOR, "#checks-panel .validation-error-list li")
    ]
    return summary, problems


def _empty_draft(browser) -> None:
    _login(browser)
    browser.get(f"{BASE}/hub/spec-builder/new")
    create = next(
        b
        for b in browser.find_elements(By.CSS_SELECTOR, "button.btn-primary")
        if "createEmptySpec" in (b.get_attribute("onclick") or "")
    )
    browser.execute_script("arguments[0].click();", create)
    _visible(browser, "#spec-name").send_keys(record_name("built"))
    browser.find_element(By.CSS_SELECTOR, '[data-testid="name-dialog-create"]').click()
    wait_for_created(browser, "spec")


def test_an_entity_and_its_field_are_built_previewed_and_checked(driver) -> None:  # noqa: F811
    _empty_draft(driver)

    _click(driver, "button[onclick='showAddEntityModal()']")
    _visible(driver, "#new-entity-name").send_keys(ENTITY)
    _click(driver, "#add-entity-modal .modal-footer button[type='submit']")
    _click_node(driver, ENTITY)
    _wait(driver).until(lambda d: d.find_element(By.ID, "editor-title").text == ENTITY)

    _add_field(driver, FIELD, "float")

    _click(driver, "button[onclick='showPreview()']")
    _wait(driver).until(lambda d: FIELD in d.find_element(By.ID, "preview-content").text)
    preview = driver.find_element(By.ID, "preview-content").text
    assert f"{ENTITY}:" in preview
    assert "float" in preview
    _click(driver, "#preview-overlay button[onclick='hidePreview()']")

    assert _checks(driver) == ("The specification is valid", [])

    # A list that names no type of item cannot build, and the checks say so.
    _add_field(driver, LIST_FIELD, "list")
    summary, problems = _checks(driver)
    assert summary.endswith("problem")
    assert any(LIST_FIELD in problem for problem in problems), problems
