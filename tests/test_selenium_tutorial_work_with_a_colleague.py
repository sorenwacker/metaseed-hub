"""Walk the tutorial *Work on a dataset with a colleague* in two browsers.

``docs/tutorials/work-with-a-colleague.md`` has two people of one collaboration
share a dataset, change it, discuss it and open it to the collaboration. This
does each step as written, with clicks and keystrokes, and checks what the page
says it will show. With ``HUB_TUTORIAL_SCREENSHOTS`` set it saves the page's
screenshots (``make tutorial-screenshots``); ``tests/test_tutorials_run.py``
fails when the page shows other ones.

It signs in as the two people it creates in Keycloak (``tests/tutorial_people.py``),
so it needs the Keycloak admin of a throwaway stack: CI's browser job, or
``scripts/tutorial_stack.py``.
"""

from __future__ import annotations

import os
import re
from pathlib import Path

import pytest

pytest.importorskip("selenium")
from selenium import webdriver  # noqa: E402
from selenium.common.exceptions import StaleElementReferenceException  # noqa: E402
from selenium.webdriver.common.by import By  # noqa: E402
from selenium.webdriver.support import expected_conditions as EC  # noqa: E402, N812
from selenium.webdriver.support.ui import Select, WebDriverWait  # noqa: E402

from tests.selenium_records import _DELETE  # noqa: E402
from tests.selenium_waits import browser_options, wait_for_created  # noqa: E402
from tests.test_selenium_sharing import _login  # noqa: E402
from tests.tutorial_people import create_people, keycloak_admin  # noqa: E402

pytestmark = [
    pytest.mark.selenium,
    pytest.mark.skipif(
        keycloak_admin() is None,
        reason="creates its people in Keycloak: needs KEYCLOAK_URL and the admin of a "
        "throwaway stack (CI's browser job, or make tutorial-screenshots)",
    ),
]

SLUG = "work-with-a-colleague"
SHOTS = (
    "01-question",
    "02-collaborations",
    "03-share",
    "04-notification",
    "05-shared-with-me",
    "06-saved",
    "07-comment",
    "08-history",
    "09-reply",
    "10-collaboration",
)
DATASET = "Wheat drought trial"
INVESTIGATION = "INV-2024-WHEAT-001"
NEW_TITLE = "Wheat drought response trial 2024"
QUESTION = (
    "I renamed the investigation to say what the trial tests. "
    "Is the sowing date in the study right?"
)
ANSWER = "Yes, it is the date of the first sowing. The second one is in the events."

#: What the page names and the walk does not reach, with the reason.
UNWALKED = {
    "Owner": "the walk gives Editor and Viewer; handing a dataset over is not walked",
}

#: Every animation on the page has ended, two frames after the last change.
_SETTLED = """
const done = arguments[arguments.length - 1];
requestAnimationFrame(() => requestAnimationFrame(() =>
    Promise.all(document.getAnimations().map(a => a.finished)).then(() => done(true))));
"""

#: The lines each child of an element takes, by its height over its line height.
_LINES = """
return [...arguments[0].children].map(child => {
    const style = getComputedStyle(child);
    const line = parseFloat(style.lineHeight) || parseFloat(style.fontSize) * 1.2;
    const box = child.getBoundingClientRect().height
        - parseFloat(style.paddingTop) - parseFloat(style.paddingBottom);
    return [child.textContent.trim(), Math.round(box / line)];
});
"""


def _browser() -> webdriver.Chrome:
    driver = webdriver.Chrome(options=browser_options())
    driver.set_window_size(1400, 1000)
    driver.set_page_load_timeout(60)
    return driver


def _shot(driver: webdriver.Chrome, name: str) -> None:
    """Save the screenshot the page shows as ``name``, when asked to."""
    assert name in SHOTS, name
    folder = os.environ.get("HUB_TUTORIAL_SCREENSHOTS")
    if not folder:
        return
    driver.execute_async_script(_SETTLED)
    path = Path(folder) / SLUG / f"{name}.png"
    path.parent.mkdir(parents=True, exist_ok=True)
    driver.save_screenshot(str(path))


def _visible(driver: webdriver.Chrome, css: str, timeout: int = 20):
    return WebDriverWait(driver, timeout).until(
        EC.visibility_of_element_located((By.CSS_SELECTOR, css))
    )


def _click_text(driver: webdriver.Chrome, xpath: str) -> None:
    """Click the element ``xpath`` finds once it can take the click."""
    WebDriverWait(driver, 20).until(EC.element_to_be_clickable((By.XPATH, xpath))).click()


def _named(driver: webdriver.Chrome, css: str, name: str):
    """The control ``css`` finds, once it shows ``name``, as the tutorial calls it.

    A control found by its test id alone passed while it read otherwise than
    the page tells the reader to look for. The name stands as whole words in
    what the control shows, which may also hold a count.
    """
    element = _visible(driver, css)
    shown = " ".join((element.text or element.get_attribute("value") or "").split())
    assert re.search(rf"(?<!\w){re.escape(name)}(?!\w)", shown), (
        f"{css} reads {shown!r}; the tutorial says {name!r}"
    )
    return element


def _press(driver: webdriver.Chrome, css: str, name: str) -> None:
    """Click the control ``css`` finds, once it shows ``name`` and can take the click."""
    WebDriverWait(driver, 20).until(EC.element_to_be_clickable(_named(driver, css, name))).click()


def _text_of(driver: webdriver.Chrome, css: str) -> str:
    """The text of ``css``, read again when a swap replaces it mid-read."""
    return WebDriverWait(driver, 20, ignored_exceptions=(StaleElementReferenceException,)).until(
        lambda d: d.find_element(By.CSS_SELECTOR, css).text
    )


def _click(driver: webdriver.Chrome, css: str) -> None:
    """Click the element ``css`` finds once it can take the click."""
    WebDriverWait(driver, 20).until(EC.element_to_be_clickable((By.CSS_SELECTOR, css))).click()


def _open_notifications(driver: webdriver.Chrome) -> str:
    """Go to Datasets, see the bell's number, and click the bell; the list it opens.

    The bell counts again on each page and once a minute, so a page opened
    after the event shows it at once.
    """
    _click_text(driver, "//nav//a[normalize-space()='Datasets']")
    WebDriverWait(driver, 20).until(
        lambda d: _text_of(d, '[data-testid="notification-count"]').strip().isdigit()
    )
    _click(driver, '[data-testid="notification-bell"]')
    return _visible(driver, "main").text


def _say_yes(driver: webdriver.Chrome) -> None:
    """Answer the collaboration question on the page a first sign-in opens."""
    _visible(driver, '[data-testid="consent-prompt-example:metaseed"]')
    _press(driver, '[data-testid="consent-yes"]', "Yes, share")
    WebDriverWait(driver, 20).until(
        lambda d: not d.find_elements(By.CSS_SELECTOR, '[data-testid="consent-yes"]')
    )


@pytest.fixture
def two_people():
    """You and your colleague, each in a browser of their own, and what you made."""
    you, colleague = create_people(*keycloak_admin())
    mine, theirs = _browser(), _browser()
    made: dict[str, str] = {}
    try:
        yield (you, mine), (colleague, theirs), made
    finally:
        # The dataset goes, so that the walk runs again on the same stack.
        if "dataset" in made:
            mine.execute_async_script(_DELETE, made["dataset"])
        mine.quit()
        theirs.quit()


def test_the_tutorial_runs_as_written(two_people) -> None:
    (you, mine), (colleague, theirs), made = two_people

    # 1. Each answers the question the first page asks.
    _login(theirs, colleague.username, colleague.password)
    _say_yes(theirs)
    _login(mine, you.username, you.password)
    assert "Welcome" in _visible(mine, "main").text
    _shot(mine, "01-question")
    _say_yes(mine)

    # 2. The collaboration lists both.
    _press(mine, '[data-testid="nav-collaborations"]', "Collaborations")
    card = _visible(mine, '[data-testid="collaboration-example:metaseed"]')
    assert colleague.name in card.text and colleague.email in card.text
    _shot(mine, "02-collaborations")

    # 3. A dataset from the MIAPPE example.
    _click_text(mine, "//nav//a[normalize-space()='Datasets']")
    _click_text(mine, "//a[normalize-space()='+ New Dataset']")
    # The newest version's button; the older ones are folded away.
    _press(
        mine,
        '.standard-card[data-profile="miappe"] .profile-versions > .standard-actions '
        '[data-testid^="example-miappe-"]',
        "With Example",
    )
    name = _visible(mine, "#dataset-name")
    name.clear()
    name.send_keys(DATASET)
    _press(mine, '[data-testid="name-dialog-create"]', "Create")
    made["dataset"] = f"/hub/datasets/{wait_for_created(mine, 'dataset')}"

    # 4. Shared with the colleague as an editor, picked from the suggestions.
    _press(mine, '[data-testid="share-button"]', "Share")
    # Who has access: only you.
    members = _text_of(mine, "#member-list")
    assert you.name in members and colleague.name not in members, members
    box = _visible(mine, '[data-testid="share-form"] input[name="email"]')
    suggested = mine.execute_script(
        "return [...arguments[0].list.options].map(o => [o.value, o.textContent.trim()]);", box
    )
    assert [colleague.email, colleague.name] in suggested
    box.send_keys(colleague.email)
    Select(mine.find_element(By.CSS_SELECTOR, '[data-testid="share-role"]')).select_by_visible_text(
        "Editor"
    )
    _press(mine, '[data-testid="share-submit"]', "Share")
    WebDriverWait(mine, 20).until(lambda d: colleague.name in _text_of(d, "#member-list"))
    assert _text_of(mine, "#share-summary") == "1 person"
    _shot(mine, "03-share")
    _press(mine, '[data-testid="share-close"]', "×")

    # 5. The colleague is told, and finds the dataset marked as shared.
    told = _open_notifications(theirs)
    assert f"{you.name} shared the dataset {DATASET} with you as editor." in told
    _shot(theirs, "04-notification")
    _click_text(theirs, "//nav//a[normalize-space()='Datasets']")
    card = _visible(theirs, ".project-card")
    assert "Shared with me" in card.text
    lines = theirs.execute_script(_LINES, card.find_element(By.CLASS_NAME, "project-meta"))
    assert all(n == 1 for _, n in lines), f"a part of the card wraps: {lines}"
    _shot(theirs, "05-shared-with-me")

    # 6. The colleague renames the investigation.
    card.find_element(By.TAG_NAME, "a").click()
    _click_text(theirs, f"//*[@id='entity-tree']//a[normalize-space()='{INVESTIGATION}']")
    title = _visible(theirs, "#entity-edit-form [name='title']")
    old_title = title.get_attribute("value")
    title.clear()
    title.send_keys(NEW_TITLE)
    _click_text(
        theirs, "//div[@class='entity-form-actions']/button[normalize-space()='Save Changes']"
    )
    _visible(theirs, "#editor .success-message")
    _shot(theirs, "06-saved")

    # 7. ... and asks a question.
    _click_text(theirs, "//button[contains(@class, 'back-btn') and contains(., 'Overview')]")
    _press(theirs, '.overview-tab[data-tab="comments"]', "Comments")
    _visible(theirs, "#tab-comments textarea[name='content']").send_keys(QUESTION)
    _press(theirs, "#tab-comments .comment-add-form button[type='submit']", "Post")
    WebDriverWait(theirs, 20).until(lambda d: QUESTION in _text_of(d, "#comments-list"))
    _shot(theirs, "07-comment")

    # 8. You are told, and the history shows the change.
    assert f"{colleague.name} commented on the dataset {DATASET}." in _open_notifications(mine)
    _click_text(mine, "//nav//a[normalize-space()='Datasets']")
    _click_text(
        mine, f"//a[contains(@class,'project-card-link')][.//h3[normalize-space()='{DATASET}']]"
    )
    _press(mine, '.overview-tab[data-tab="history"]', "History")
    _click_text(mine, "(//*[@data-testid='timeline-version'])[1]//button[normalize-space()='Diff']")
    diff = _visible(mine, ".version-diff-detail")
    # Only the title: the form drew the description, which holds a line break,
    # in a one-line box, and the save stored it without (metaseed #912).
    changed = [name.text for name in diff.find_elements(By.CLASS_NAME, "diff-field-name")]
    assert changed == ["title:"], f"the save changed more than the title: {changed}"
    field = diff.find_element(
        By.XPATH, ".//div[@class='diff-field'][span[@class='diff-field-name']='title:']"
    )
    assert field.find_element(By.CLASS_NAME, "diff-old").text == old_title
    assert field.find_element(By.CLASS_NAME, "diff-new").text == NEW_TITLE
    _shot(mine, "08-history")

    # 9. Your answer; the colleague is told of it.
    _press(mine, '.overview-tab[data-tab="comments"]', "Comments")
    _click_text(mine, "//*[@id='comments-list']//button[normalize-space()='Reply']")
    _visible(mine, ".reply-form:not(.hidden) textarea[name='content']").send_keys(ANSWER)
    _press(mine, ".reply-form:not(.hidden) button[type='submit']", "Reply")
    WebDriverWait(mine, 20).until(lambda d: ANSWER in _text_of(d, "#comments-list"))
    _shot(mine, "09-reply")
    assert f"{you.name} replied to your comment on the dataset {DATASET}." in _open_notifications(
        theirs
    )

    # 10. Opened to the collaboration; the colleague keeps their own role.
    _press(mine, '[data-testid="share-button"]', "Share")
    _visible(mine, '[data-testid="grant-form"]')
    # The option names the collaboration, then its organisation in brackets.
    collaborations = Select(mine.find_element(By.CSS_SELECTOR, '[data-testid="grant-urn"]'))
    metaseed = next(o for o in collaborations.options if o.text.split(" (")[0] == "metaseed")
    collaborations.select_by_value(metaseed.get_attribute("value"))
    Select(mine.find_element(By.CSS_SELECTOR, '[data-testid="grant-role"]')).select_by_visible_text(
        "Viewer"
    )
    _press(mine, '[data-testid="grant-submit"]', "Share")
    WebDriverWait(mine, 20).until(lambda d: "metaseed" in _text_of(d, "#grant-list"))
    assert _text_of(mine, "#share-summary") == "1 person · metaseed"
    member = mine.find_element(By.CSS_SELECTOR, f'[data-testid="role-{colleague.email}"]')
    assert Select(member).first_selected_option.text == "Editor"
    _shot(mine, "10-collaboration")
