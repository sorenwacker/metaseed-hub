"""The repository tab of the New Dataset screen answers in place.

The requests behind the tab are tested without a browser. What only a browser
shows is whether the tab opens and whether htmx sends the form, with the
button that was pressed, so the answer appears on the page. The first test
sends a list the hub refuses before fetching anything. The second imports one
real ENA study as a job and follows its panel to the end; when the job is still
running at the end of the wait, it reports the job's row and how long ENA takes
to answer at that moment.
"""

from __future__ import annotations

from typing import Any

import pytest

pytest.importorskip("selenium")
from selenium.webdriver.common.by import By  # noqa: E402
from selenium.webdriver.support import expected_conditions  # noqa: E402
from selenium.webdriver.support.ui import WebDriverWait  # noqa: E402

from metaseed_hub.ui.services.repository_import import MAX_IDENTIFIERS  # noqa: E402
from tests.test_selenium_export import BASE, _login, _switch_on, driver  # noqa: F401, E402

pytestmark = pytest.mark.selenium


def _visible(browser, test_id: str):
    return WebDriverWait(browser, 20).until(
        expected_conditions.visibility_of_element_located(
            (By.CSS_SELECTOR, f'[data-testid="{test_id}"]')
        )
    )


def test_the_tab_opens_and_a_repository_button_sends_the_list(driver) -> None:  # noqa: F811
    _login(driver)
    _switch_on(driver, "ena")
    driver.get(f"{BASE}/hub/datasets/new")

    _visible(driver, "tab-repository").click()
    identifiers = _visible(driver, "import-identifiers")
    identifiers.send_keys("\n".join(f"PRJEB{n}" for n in range(MAX_IDENTIFIERS + 1)))
    _visible(driver, "btn-import-ena").click()

    assert str(MAX_IDENTIFIERS) in _visible(driver, "import-problem").text


#: What ENA calls PRJDA51199 today; the import names the dataset after it. A
#: soft-deleted dataset keeps its name, so the rows this test leaves are
#: removed outright, before and after, or the next run finds both names taken.
ENA_TITLE = "Arabidopsis thaliana tonagata-0004 transcriptome project"


def _remove_outright(*, names: tuple[str, ...] = (), ids: tuple[str, ...] = ()) -> int:
    """Hard-delete the datasets this test makes; every table that refers to
    a dataset cascades. Returns how many rows went."""
    import asyncio

    from sqlalchemy import delete, or_
    from sqlalchemy.ext.asyncio import create_async_engine

    from metaseed_hub.config import get_settings
    from metaseed_hub.models import Dataset

    async def _run() -> int:
        engine = create_async_engine(get_settings().database_url)
        try:
            async with engine.begin() as connection:
                result = await connection.execute(
                    delete(Dataset).where(or_(Dataset.name.in_(names), Dataset.id.in_(ids)))
                )
                return int(result.rowcount or 0)
        finally:
            await engine.dispose()

    return asyncio.run(_run())


def _why_still_running(job_id: str) -> str:
    """The job's row, and how long ENA takes now to answer the request the importer
    makes first, so a slow ENA is told apart from a job that stopped in the hub."""
    import asyncio
    import time

    import httpx
    from metaseed.ena.client import PORTAL_FILEREPORT
    from sqlalchemy import select
    from sqlalchemy.ext.asyncio import create_async_engine

    from metaseed_hub.config import get_settings
    from metaseed_hub.models import ImportJob

    async def _job() -> dict[str, Any] | None:
        engine = create_async_engine(get_settings().database_url)
        try:
            async with engine.connect() as connection:
                row = (
                    await connection.execute(
                        select(
                            ImportJob.status,
                            ImportJob.outcomes,
                            ImportJob.created_at,
                            ImportJob.finished_at,
                        ).where(ImportJob.id == job_id)
                    )
                ).first()
                return dict(row._mapping) if row else None
        finally:
            await engine.dispose()

    parts = []
    # Each part is reported even if the other cannot be read.
    try:
        parts.append(f"job: {asyncio.run(_job())}")
    except Exception as exc:  # noqa: BLE001
        parts.append(f"job: could not be read ({type(exc).__name__}: {exc})")
    params = {
        "accession": "PRJDA51199",
        "result": "read_run",
        "fields": "all",
        "format": "json",
        "limit": "0",
    }
    start = time.monotonic()
    try:
        status = str(httpx.get(PORTAL_FILEREPORT, params=params, timeout=60).status_code)
    except httpx.HTTPError as exc:
        status = f"{type(exc).__name__}: {exc}"
    parts.append(f"ENA now: {status} after {time.monotonic() - start:.1f} s")
    return "\n".join(parts)


def test_an_import_runs_as_a_job_the_panel_follows(driver) -> None:  # noqa: F811
    """One real ENA study (four runs), end to end: the panel polls the job, the bar fills,
    the dataset and the end of the job are announced."""
    from selenium.common.exceptions import StaleElementReferenceException, TimeoutException
    from selenium.webdriver.common.by import By
    from selenium.webdriver.support.ui import WebDriverWait

    _remove_outright(names=(ENA_TITLE, f"{ENA_TITLE} (PRJDA51199)"))
    _login(driver)
    _switch_on(driver, "ena")
    driver.get(f"{BASE}/hub/datasets/new")
    _visible(driver, "tab-repository").click()
    _visible(driver, "import-identifiers").send_keys("PRJDA51199")
    # The tab also lists the person's earlier jobs, each with a panel of its
    # own, so the new one is told apart by not having been there before.
    before = {
        panel.get_attribute("id")
        for panel in driver.find_elements(By.CSS_SELECTOR, '[data-testid="import-job"]')
    }
    _visible(driver, "btn-import-ena").click()

    panel_id = WebDriverWait(driver, 20).until(
        lambda d: next(
            (
                panel.get_attribute("id")
                for panel in d.find_elements(By.CSS_SELECTOR, '[data-testid="import-job"]')
                if panel.get_attribute("id") not in before
            ),
            None,
        )
    )
    # A job that ENA answers at once is done before the panel can be read, so
    # nothing is asserted about the running state; the end is what matters.
    # The panel polls and replaces itself, so a read can land on the element
    # just swapped out; that read is retried, not taken as a failure.
    try:
        WebDriverWait(driver, 180, ignored_exceptions=(StaleElementReferenceException,)).until(
            lambda d: d.find_element(By.ID, panel_id).get_attribute("data-status") != "running"
        )
    except TimeoutException:
        raise AssertionError(
            "the import job was still running after 180 s\n"
            + _why_still_running(panel_id.removeprefix("import-job-"))
        ) from None
    panel = driver.find_element(By.ID, panel_id)
    row = panel.find_element(By.CSS_SELECTOR, '[data-testid="import-row"]')
    assert row.get_attribute("data-status") == "imported", row.text
    link = row.find_element(By.CSS_SELECTOR, '[data-testid="import-dataset-link"]')
    try:
        toasts = [
            toast.text
            for toast in driver.find_elements(
                By.CSS_SELECTOR, "#notification-container .notification-success"
            )
        ]
        assert f"Imported {link.text}" in toasts
        assert "Import finished: 1 imported" in toasts
        bar = panel.find_element(By.CSS_SELECTOR, '[data-testid="import-progress"]')
        assert bar.get_attribute("value") == "1"
        label = panel.find_element(By.CSS_SELECTOR, '[data-testid="import-progress-label"]')
        assert label.text.startswith("1 of 1 done, finished")
        assert "hx-trigger" not in panel.get_attribute("outerHTML")
    finally:
        assert _remove_outright(ids=(link.get_attribute("href").rsplit("/", 1)[1],)) == 1
