"""A save refused because the draft changed elsewhere is shown, not swallowed.

htmx swaps no error response, so the Spec Builder's 409 for a draft changed
since it was opened showed nothing: the save was refused without a word (#376).
A write from elsewhere, as another worker's, lands while the save is in
progress, which is when a save is refused.
"""

from __future__ import annotations

import asyncio
import re

import pytest

pytest.importorskip("selenium")
from selenium.webdriver.common.by import By  # noqa: E402
from selenium.webdriver.support import expected_conditions as EC  # noqa: E402, N812
from selenium.webdriver.support.ui import WebDriverWait  # noqa: E402

from tests.selenium_records import record_name  # noqa: E402
from tests.test_selenium_export import BASE, _login, driver  # noqa: E402, F401

pytestmark = pytest.mark.selenium


def _write_elsewhere_during(draft_id: str, act) -> None:
    """Move the draft's revision while the request ``act`` starts is saving.

    Every request reloads the draft when its row has moved, so a change made
    before the click is simply picked up. The refusal is for a write that lands
    between that read and the save, as another worker's does: the row is held
    by an uncommitted update, the save is started and waits on the row lock
    its revision check takes, and the update is then committed.
    """
    from sqlalchemy import text
    from sqlalchemy.ext.asyncio import create_async_engine

    from metaseed_hub.config import get_settings

    # A session waiting for the held row: the save's revision check.
    waiting = text("SELECT count(*) FROM pg_locks WHERE NOT granted")

    async def _run() -> None:
        engine = create_async_engine(get_settings().database_url)
        try:
            async with engine.connect() as writer, engine.connect() as watcher:
                await writer.begin()
                moved = await writer.execute(
                    text(
                        "UPDATE spec_drafts SET updated_at = updated_at + interval '1 second' "
                        "WHERE id = :id"
                    ),
                    {"id": draft_id},
                )
                assert moved.rowcount == 1, draft_id
                act()
                for _ in range(100):
                    if (await watcher.execute(waiting)).scalar_one():
                        break
                    await asyncio.sleep(0.1)
                else:
                    raise AssertionError("the save never reached the revision check")
                await writer.commit()
        finally:
            await engine.dispose()

    asyncio.run(_run())


def test_a_save_refused_for_a_change_elsewhere_is_shown(driver) -> None:  # noqa: F811
    _login(driver)
    driver.get(f"{BASE}/hub/spec-builder/new")
    create = next(
        b
        for b in driver.find_elements(By.CSS_SELECTOR, "button.btn-primary")
        if "createEmptySpec" in (b.get_attribute("onclick") or "")
    )
    driver.execute_script("arguments[0].click();", create)
    WebDriverWait(driver, 10).until(EC.visibility_of_element_located((By.ID, "spec-name")))
    driver.find_element(By.ID, "spec-name").send_keys(record_name("conflict"))
    driver.find_element(By.CSS_SELECTOR, '[data-testid="name-dialog-create"]').click()
    WebDriverWait(driver, 45).until(
        lambda d: re.search(r"/hub/spec-builder/[0-9a-f-]{36}", d.current_url)
    )
    draft_id = re.search(r"/hub/spec-builder/([0-9a-f-]{36})", driver.current_url).group(1)
    save = WebDriverWait(driver, 20).until(
        EC.element_to_be_clickable((By.CSS_SELECTOR, '[data-testid="spec-save"]'))
    )

    _write_elsewhere_during(draft_id, save.click)

    refusal = WebDriverWait(driver, 20).until(
        EC.visibility_of_element_located(
            (By.CSS_SELECTOR, "#notification-container .notification-error")
        )
    )
    assert "changed somewhere else" in refusal.text
