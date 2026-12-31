"""Every tutorial is walked, shows what its walk shows, and is in the navigation.

A tutorial of the hub has no code to run. A browser test walks it instead
(``tests/test_selenium_tutorial_*.py``, naming the page in ``SLUG``) and takes
its screenshots (``SHOTS``, saved by ``make tutorial-screenshots``). The page
must show exactly those, and they must exist, or a step the walk no longer
takes keeps a screenshot of how the hub used to look. The same rule holds in
metaseed.
"""

from __future__ import annotations

import ast
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
TUTORIALS = sorted((DOCS / "tutorials").glob("*.md"))
_IMAGE = re.compile(r"!\[[^\]]*\]\(\.\./images/tutorials/([^/)]+)/([^/)]+)\.png\)")


def _constants(path: Path) -> dict[str, object]:
    """The module-level literals of a test module, read without importing it."""
    found: dict[str, object] = {}
    for node in ast.parse(path.read_text()).body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1:
            target = node.targets[0]
            if isinstance(target, ast.Name) and target.id.isupper():
                try:
                    found[target.id] = ast.literal_eval(node.value)
                except ValueError:
                    continue
    return found


#: The browser walk of each tutorial, by the page it walks.
WALKS = {
    str(constants["SLUG"]): constants
    for walk in sorted((ROOT / "tests").glob("test_selenium_tutorial_*.py"))
    if "SLUG" in (constants := _constants(walk))
}


def test_every_tutorial_has_a_walk() -> None:
    assert TUTORIALS, "docs/tutorials holds no page"
    assert {p.stem for p in TUTORIALS} == set(WALKS)


@pytest.mark.parametrize("slug", sorted(WALKS))
def test_a_tutorial_shows_the_screenshots_its_walk_takes(slug: str) -> None:
    page = (DOCS / "tutorials" / f"{slug}.md").read_text()
    shown = [name for folder, name in _IMAGE.findall(page) if folder == slug]

    assert shown == list(WALKS[slug]["SHOTS"])
    missing = [
        name for name in shown if not (DOCS / "images/tutorials" / slug / f"{name}.png").is_file()
    ]
    assert not missing, f"run make tutorial-screenshots; missing: {missing}"


@pytest.mark.parametrize("slug", sorted(WALKS))
def test_a_tutorial_is_in_the_navigation(slug: str) -> None:
    assert f"tutorials/{slug}.md" in (ROOT / "mkdocs.yml").read_text()
