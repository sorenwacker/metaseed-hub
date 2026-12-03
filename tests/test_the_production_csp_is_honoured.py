"""The pages work under the Content-Security-Policy the site actually serves.

The policy was set by nginx and by nothing else, so development, the test
client and the rest of the Selenium suite all ran against an application that
sent no CSP. So a violation is invisible to every other
test, and three separate ones reached production and stayed there --

* ``hx-headers`` on ``<body>``, which htmx compiles with ``new Function``, so
  every request in the application raised ``EvalError`` and was abandoned;
* ``hx-vals`` on a button, the same;
* eight ``hx-on:`` handlers, also the same -- and the worst of the three,
  because the request succeeded and only the handler afterwards failed. "Add
  Entity" saved the entity and looked completely inert.

``test_templates_need_no_eval.py`` names those three attributes, which stops
them returning. It cannot catch the next thing that needs eval or another
origin. This can: it applies the real policy and asks the browser.

The policy is read from ``security_headers.py``, whose value the deployment
repository checks against its nginx template, so the two cannot drift.
"""

from __future__ import annotations

import re

import pytest

pytest.importorskip("selenium")
from selenium.webdriver.common.by import By  # noqa: E402
from selenium.webdriver.support import expected_conditions  # noqa: E402
from selenium.webdriver.support.ui import WebDriverWait  # noqa: E402

from tests.test_selenium_export import BASE, _login, driver  # noqa: F401, E402

pytestmark = pytest.mark.selenium


#: A console entry is a policy violation if it says so. Chrome words a blocked
#: resource and a blocked eval differently, so match both.
VIOLATION = re.compile(
    r"Content Security Policy|violates the following|unsafe-eval|EvalError",
    re.IGNORECASE,
)


def production_csp() -> str:
    """The policy the deployed site sends: the application's own, which the
    deployment's nginx repeats and is checked against."""
    from metaseed_hub.security_headers import CONTENT_SECURITY_POLICY

    return CONTENT_SECURITY_POLICY


def test_the_application_still_declares_a_policy() -> None:
    """If the policy moves, this suite must fail rather than quietly pass."""
    policy = production_csp()

    assert "script-src" in policy
    assert "unsafe-eval" not in policy, (
        "the policy now allows eval; that is a deliberate weakening and this "
        "test should be reconsidered rather than updated"
    )


def _violations(browser) -> list[str]:
    return [
        entry["message"]
        for entry in browser.get_log("browser")
        if VIOLATION.search(entry["message"])
    ]


def test_the_spec_builder_raises_no_policy_violation(driver) -> None:  # noqa: F811
    """Driving the builder is what found `hx-on`; the request succeeded and the
    handler after it did not, so only the console said anything was wrong."""
    _login(driver)

    driver.get(f"{BASE}/hub/spec-builder")
    driver.find_element(By.TAG_NAME, "body")

    violations = _violations(driver)
    assert not violations, "the browser refused something the policy forbids:\n" + "\n".join(
        v[:300] for v in violations[:5]
    )


def test_the_api_reference_renders_under_the_policy(driver) -> None:  # noqa: F811
    """The page answered 200 and stayed blank: its script came from a CDN the
    policy refuses, which only a browser reports."""
    _login(driver)
    driver.get(f"{BASE}/docs")

    WebDriverWait(driver, 15).until(
        expected_conditions.visibility_of_element_located((By.CSS_SELECTOR, ".swagger-ui .opblock"))
    )
    violations = _violations(driver)
    assert not violations, "the browser refused something the policy forbids:\n" + "\n".join(
        v[:300] for v in violations[:5]
    )
