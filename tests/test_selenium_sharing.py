"""Browser E2E: a spec draft can actually be shared with another person.

The Sharing tab reported "User not found. They must log in first before you can
share." at collaborators who were already signed in, because the invitee lookup
was scoped to the sharer's tenant and every account has a tenant of its own. The
route-level tests cover the lookup; this covers the thing the user does -- type a
colleague's address into the Sharing tab and see them appear in the member list.

Marked ``selenium`` and skipped by the default suite. Needs the docker stack
(``make up``), the app on http://localhost:7001, and Chrome.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

pytest.importorskip("selenium")
from selenium import webdriver  # noqa: E402
from selenium.common.exceptions import StaleElementReferenceException  # noqa: E402
from selenium.webdriver.common.by import By  # noqa: E402
from selenium.webdriver.common.keys import Keys  # noqa: E402
from selenium.webdriver.support import expected_conditions as EC  # noqa: E402, N812
from selenium.webdriver.support.ui import WebDriverWait  # noqa: E402

from tests.selenium_records import delete_records, record_name  # noqa: E402
from tests.selenium_waits import browser_options, wait_for_created  # noqa: E402

pytestmark = pytest.mark.selenium

_REALM = Path(__file__).resolve().parent.parent / "docker" / "keycloak-realm.json"
BASE = os.environ.get("HUB_BASE_URL", "http://localhost:7001")


def _realm_user(username: str) -> tuple[str, str, str]:
    """Return (username, password, email) for a realm user.

    Read from the realm the stack imports so the test stays in step with it and
    no credential literal lives in this file.

    Args:
        username: The realm username to look up.

    Returns:
        The username, its password, and its email address.
    """
    realm = json.loads(_REALM.read_text())
    for entry in realm.get("users", []):
        if entry.get("username") == username:
            password = next(
                c["value"] for c in entry.get("credentials", []) if c.get("type") == "password"
            )
            return entry["username"], password, entry["email"]
    raise LookupError(f"user {username!r} not found in {_REALM}")


def _driver() -> webdriver.Chrome:
    """A headless Chrome sized for the spec-builder layout."""
    driver = webdriver.Chrome(options=browser_options())
    driver.set_page_load_timeout(60)
    return driver


@pytest.fixture
def driver():
    """The sharer's browser session."""
    d = _driver()
    try:
        yield d
        delete_records(d)
    finally:
        d.quit()


def _login(driver, username: str, password: str) -> None:
    """Sign in through Keycloak and return to the hub."""
    driver.get(f"{BASE}/hub/auth/login")
    WebDriverWait(driver, 30).until(EC.presence_of_element_located((By.ID, "username")))
    driver.find_element(By.ID, "username").send_keys(username)
    driver.find_element(By.ID, "password").send_keys(password)
    driver.find_element(By.ID, "kc-login").click()
    WebDriverWait(driver, 45).until(lambda d: "/hub" in d.current_url)


def _ensure_account_exists(username: str, password: str) -> None:
    """Sign the invitee in once, because sharing only resolves existing accounts.

    An account row is created lazily on the first authenticated page, so a
    collaborator who has never opened the hub cannot be shared with.
    """
    d = _driver()
    try:
        _login(d, username, password)
    finally:
        d.quit()


def test_a_spec_draft_can_be_shared_with_a_colleague(driver) -> None:
    demo_user, demo_password, _ = _realm_user("demo")
    invitee_user, invitee_password, invitee_email = _realm_user("admin")
    _ensure_account_exists(invitee_user, invitee_password)

    _login(driver, demo_user, demo_password)

    # Create a draft to share. Draft names are unique per user.
    driver.get(f"{BASE}/hub/spec-builder/new")
    # The way to start is chosen first; the name is asked in the dialog after.
    create = WebDriverWait(driver, 20).until(
        lambda d: next(
            b
            for b in d.find_elements(By.CSS_SELECTOR, "button.btn-primary")
            if "createEmptySpec" in (b.get_attribute("onclick") or "")
        )
    )
    driver.execute_script("arguments[0].click();", create)
    name_field = WebDriverWait(driver, 20).until(
        EC.visibility_of_element_located((By.ID, "spec-name"))
    )
    name_field.send_keys(record_name("sharing"))
    driver.find_element(By.CSS_SELECTOR, '[data-testid="name-dialog-create"]').click()
    wait_for_created(driver, "spec")

    # Open the Share dialog and add the colleague by the address on their profile.
    share_button = WebDriverWait(driver, 20).until(
        EC.element_to_be_clickable((By.CSS_SELECTOR, '[data-testid="share-button"]'))
    )
    share_button.click()
    WebDriverWait(driver, 10).until(
        EC.visibility_of_element_located((By.CSS_SELECTOR, '[data-testid="share-dialog"]'))
    )
    email_field = WebDriverWait(driver, 20).until(
        EC.visibility_of_element_located(
            (By.CSS_SELECTOR, '[data-testid="share-form"] input[name="email"]')
        )
    )
    # Typed in a casing of the sharer's choosing, as a person would.
    email_field.send_keys(invitee_email.upper())
    driver.find_element(By.CSS_SELECTOR, "[data-testid='share-form'] button[type='submit']").click()

    # The collaborator must appear in the member list, not a "log in first" toast.
    # htmx swaps the list after the submit, so the element found one moment is
    # stale the next: the wait must tolerate that and look again, or a swap
    # landing between find and read fails the test (it did, on main and on tags).
    def member_list_text(d: webdriver.Chrome) -> str:
        return str(d.find_element(By.ID, "member-list").text)

    settled = WebDriverWait(driver, 20, ignored_exceptions=(StaleElementReferenceException,))
    settled.until(lambda d: invitee_email.split("@")[0] in member_list_text(d).lower())
    member_list = settled.until(member_list_text)
    assert "log in" not in member_list.lower(), member_list


# The text a control needs room for, measured with the control's own font.
# A select also draws its arrow inside the padding box, so it gets that width on
# top of its text.
_TEXT_FITS = """
const el = arguments[0];
const style = getComputedStyle(el);
const ctx = document.createElement('canvas').getContext('2d');
ctx.font = style.font;
const text = el.tagName === 'SELECT'
    ? el.options[el.selectedIndex].text.trim()
    : (el.placeholder || el.textContent.trim());
const arrow = el.tagName === 'SELECT' ? 16 : 0;
const padding = parseFloat(style.paddingLeft) + parseFloat(style.paddingRight);
const room = el.clientWidth - padding - arrow;
return {text: text, needed: ctx.measureText(text).width, room: room};
"""


def test_the_share_form_shows_its_text_in_full(driver) -> None:
    """Reported: in the dataset sidebar the email field read "Email c" and the
    role read "View", because the field, the role and the button were squeezed
    onto one row."""
    from tests.test_selenium_graph import _dataset_with_example_data

    dataset_id = _dataset_with_example_data(driver)
    driver.get(f"{BASE}/hub/datasets/{dataset_id}")
    share_button = WebDriverWait(driver, 20).until(
        EC.element_to_be_clickable((By.CSS_SELECTOR, '[data-testid="share-button"]'))
    )
    share_button.click()
    WebDriverWait(driver, 10).until(
        EC.visibility_of_element_located((By.CSS_SELECTOR, '[data-testid="share-dialog"]'))
    )

    form = '[data-testid="share-form"]'
    for selector in (
        f"{form} input[name='email']",
        f"{form} select[name='role']",
        f"{form} button",
    ):
        control = WebDriverWait(driver, 20).until(
            EC.visibility_of_element_located((By.CSS_SELECTOR, selector))
        )
        fit = driver.execute_script(_TEXT_FITS, control)
        assert fit["needed"] <= fit["room"], f"{selector}: {fit}"


def test_the_share_dialog_opens_in_the_middle_of_the_window(driver) -> None:
    """Reported (261127): the dialog sat squeezed into the top-left corner.
    The stylesheet's reset sets margin 0 on every element, which overrides the
    browser's centring of a modal dialog."""
    from tests.test_selenium_graph import _dataset_with_example_data

    dataset_id = _dataset_with_example_data(driver)
    driver.get(f"{BASE}/hub/datasets/{dataset_id}")
    WebDriverWait(driver, 20).until(
        EC.element_to_be_clickable((By.CSS_SELECTOR, '[data-testid="share-button"]'))
    ).click()
    dialog = WebDriverWait(driver, 10).until(
        EC.visibility_of_element_located((By.CSS_SELECTOR, '[data-testid="share-dialog"]'))
    )

    box = driver.execute_script(
        "const r = arguments[0].getBoundingClientRect();"
        "return {left: r.left, right: window.innerWidth - r.right, top: r.top, width: r.width};",
        dialog,
    )
    assert abs(box["left"] - box["right"]) <= 2, f"not centred horizontally: {box}"
    assert box["top"] >= 40, f"pressed against the top: {box}"
    assert box["width"] >= 480, f"too narrow to read: {box}"


def _open_share_dialog(driver):
    """A fresh dataset of the driver's own, with its Share dialog open; its email box."""
    from tests.test_selenium_graph import _dataset_with_example_data

    dataset_id = _dataset_with_example_data(driver)
    driver.get(f"{BASE}/hub/datasets/{dataset_id}")
    WebDriverWait(driver, 20).until(
        EC.element_to_be_clickable((By.CSS_SELECTOR, '[data-testid="share-button"]'))
    ).click()
    # The members panel, the form with it, arrives after the dialog opens.
    return WebDriverWait(driver, 20).until(
        EC.visibility_of_element_located(
            (By.CSS_SELECTOR, '[data-testid="share-form"] input[name="email"]')
        )
    )


#: The box's background once it has settled: focus changes its border, an
#: invalid value its background, and the box eases into either (``transition:
#: all``), so a style read at once is the one it is leaving. Two frames let the
#: change start its transition before waiting for it.
_LOOK = """
const [box, done] = arguments;
requestAnimationFrame(() => requestAnimationFrame(() =>
    Promise.all(box.getAnimations().map(a => a.finished))
        .then(() => done(getComputedStyle(box).backgroundColor))));
"""


def test_the_email_box_is_not_red_while_an_address_is_typed(driver) -> None:
    """Found walking the collaboration tutorial: the box turned red at the first
    letter, since a part of an address is not a valid one, and read as a refusal
    before anything was sent. It turns red once the person leaves it."""
    box = _open_share_dialog(driver)
    box.click()
    plain = driver.execute_async_script(_LOOK, box)

    box.send_keys("rob")

    assert driver.execute_async_script(_LOOK, box) == plain
    box.send_keys(Keys.TAB)
    assert driver.execute_async_script(_LOOK, box) != plain, "a left box with no address says so"


def test_the_sidebar_does_not_slide_sideways_after_a_share(driver) -> None:
    """Found walking the collaboration tutorial: after **Share** the whole dataset
    sidebar sat 12 px to the left, the dataset's name cut at the edge, until the
    page was reloaded. The collapse toggle reaches 12 px past the sidebar, so the
    sidebar could scroll sideways, and the swap after the share scrolled it."""
    box = _open_share_dialog(driver)
    sidebar = driver.find_element(By.CLASS_NAME, "dataset-sidebar")
    name = sidebar.find_element(By.CLASS_NAME, "sidebar-dataset-name")
    where = (
        "return arguments[0].getBoundingClientRect().left"
        " - arguments[1].getBoundingClientRect().left;"
    )
    before = driver.execute_script(where, name, sidebar)
    user, password, email = _realm_user("admin")
    _ensure_account_exists(user, password)

    box.send_keys(email)
    driver.find_element(By.CSS_SELECTOR, "[data-testid='share-form'] button[type='submit']").click()
    WebDriverWait(driver, 20).until(
        lambda d: "person" in d.find_element(By.ID, "share-summary").text
    )

    assert driver.execute_script(where, name, sidebar) == before
    assert driver.execute_script("return arguments[0].scrollLeft;", sidebar) == 0
