"""Browser E2E: the entity editor's Apply and Delete reach the draft (#429).

The draft editor is metaseed's (#395), but the page's own script published only
some of metaseed's editor functions and rewrote the entity form's body for the
hub's old routes. Apply called a function the page never defined, so the form
fell back to a plain browser submit and nothing was saved, and Delete did
nothing. These tests do what an author does and read the result back from the
preview. See docs/spec-builder/index.md.

Marked ``selenium``. Needs the docker stack (``make up``), the hub on
http://localhost:7001 (``make dev`` or ``make next``), and Chrome.
"""

from __future__ import annotations

import pytest

pytest.importorskip("selenium")
from selenium.webdriver.common.by import By  # noqa: E402
from selenium.webdriver.support import expected_conditions as EC  # noqa: E402, N812
from selenium.webdriver.support.ui import Select  # noqa: E402

from tests.test_selenium_build_specification import (  # noqa: E402
    _click,
    _click_node,
    _empty_draft,
    _visible,
    _wait,
)
from tests.test_selenium_export import driver  # noqa: E402, F401

pytestmark = pytest.mark.selenium

ENTITY = "TestSample"
RENAMED = "TestSpecimen"


def _add_entity(browser, name: str) -> None:
    _click(browser, "[onclick='showAddEntityModal()']")
    _visible(browser, "#new-entity-name").send_keys(name)
    _click(browser, "#add-entity-modal .modal-footer button[type='submit']")
    _click_node(browser, name)
    _wait(browser).until(lambda d: d.find_element(By.ID, "editor-title").text == name)


_ON_THE_GRAPH = """
return typeof ERD !== 'undefined' && !!ERD.getNodes() && ERD.getNodes().get(arguments[0]) != null;
"""


def _on_the_graph(browser, name: str) -> bool:
    """Whether the graph draws ``name``; it is rebuilt from the saved draft
    when the page reloads after an entity changes."""
    return bool(browser.execute_script(_ON_THE_GRAPH, name))


def _preview(browser) -> str:
    _click(browser, "button[onclick='showPreview()']")
    _visible(browser, "#preview-content pre, #preview-content code")
    text = browser.find_element(By.ID, "preview-content").text
    _click(browser, "#preview-overlay button[onclick='hidePreview()']")
    return text


def test_apply_renames_the_entity_and_sets_its_seek_role(driver) -> None:  # noqa: F811
    _empty_draft(driver)
    _add_entity(driver, ENTITY)

    name = _visible(driver, "#entity-details-form input[name='name']")
    name.clear()
    name.send_keys(RENAMED)
    Select(_visible(driver, "[data-testid='entity-seek-role']")).select_by_value("Study")
    _click(driver, "#entity-details-form button[type='submit']")

    _wait(driver).until(lambda d: _on_the_graph(d, RENAMED) and not _on_the_graph(d, ENTITY))
    preview = _preview(driver)
    assert f"{RENAMED}:" in preview
    assert f"{ENTITY}:" not in preview, "the old name is still in the specification"
    assert "role: Study" in preview, "the SEEK role was not saved"


def test_delete_removes_the_entity(driver) -> None:  # noqa: F811
    _empty_draft(driver)
    _add_entity(driver, ENTITY)

    _click(driver, f"#editor-content [onclick*='deleteEntity'][data-entity='{ENTITY}']")
    _wait(driver).until(EC.alert_is_present()).accept()

    _wait(driver).until(lambda d: not _on_the_graph(d, ENTITY))
    assert f"{ENTITY}:" not in _preview(driver)


_CLIPPED = """
const bar = document.querySelector('.erd-canvas-toolbar').getBoundingClientRect();
return [...document.querySelectorAll(
        '.erd-canvas-toolbar button, .erd-canvas-toolbar a, .erd-canvas-toolbar select')]
    .filter(control => control.offsetParent !== null)
    .filter(control => {
        const box = control.getBoundingClientRect();
        return box.right > Math.min(bar.right, window.innerWidth) + 1
            || box.bottom > bar.bottom + 1;
    })
    .map(control => control.textContent.trim() || control.getAttribute('name'));
"""


def test_every_toolbar_control_is_in_view(driver) -> None:  # noqa: F811
    """The page fills metaseed's editor frame with the hub's New, Save, audience
    and Publish beside metaseed's toolbar (#426). The toolbar did not wrap, and
    the canvas clips what overflows it, so on a 1280-pixel window Save and
    Publish were cut off and could not be clicked."""
    driver.set_window_size(1280, 900)
    _empty_draft(driver)

    assert driver.execute_script(_CLIPPED) == []
