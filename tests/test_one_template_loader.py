"""Tests render the hub's templates through the application's loader.

``register_filters`` is one function for the application and the test suite so
that a template that renders in the app renders in a test. Eighteen test
modules built their own ``Jinja2Templates`` over the hub's directory, without
the hub's filters, and failed once a template used one (``day``, ``moment``).
Every test takes its templates from ``tests.conftest.app_templates``.
"""

from __future__ import annotations

from pathlib import Path

TESTS = Path(__file__).resolve().parent

#: A template instance being built; spelled in two parts so this line is not one.
BUILT = "Jinja2Templates" + "("

#: Modules that may build a template instance themselves, with the reason.
OWN_LOADER = {
    "conftest.py": "defines app_templates, the one loader",
    "test_one_render_path.py": "renders probe templates written to a temporary directory",
}


def test_no_test_builds_its_own_template_loader() -> None:
    found = [
        f"{path.name}:{number}"
        for path in sorted(TESTS.glob("*.py"))
        if path.name not in OWN_LOADER
        for number, line in enumerate(path.read_text().splitlines(), 1)
        if BUILT in line
    ]

    assert found == []
