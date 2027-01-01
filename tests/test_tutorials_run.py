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
_BOLD = re.compile(r"\*\*([^*]+)\*\*")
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
WALK_FILES = {
    str(constants["SLUG"]): walk
    for walk in sorted((ROOT / "tests").glob("test_selenium_tutorial_*.py"))
    if "SLUG" in (constants := _constants(walk))
}
WALKS = {slug: _constants(walk) for slug, walk in WALK_FILES.items()}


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


def _strings(path: Path) -> set[str]:
    """The string literals a module finds or checks things by.

    Its docstrings are left out, and so is its ``UNWALKED``, which names what
    the walk does not reach.
    """
    tree = ast.parse(path.read_text())
    ignored = {
        id(node.value)
        for node in ast.walk(tree)
        if isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant)
    }
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(
            isinstance(t, ast.Name) and t.id == "UNWALKED" for t in node.targets
        ):
            ignored |= {id(inner) for inner in ast.walk(node.value)}
    return {
        node.value
        for node in ast.walk(tree)
        if isinstance(node, ast.Constant)
        and isinstance(node.value, str)
        and id(node) not in ignored
    }


def _spelled(name: str, strings: set[str]) -> bool:
    """Whether a literal is ``name``, or quotes it, as an XPath does."""
    return any(s == name or f"'{name}'" in s or f'"{name}"' in s for s in strings)


@pytest.mark.parametrize("slug", sorted(WALKS))
def test_a_walk_finds_what_its_tutorial_names_by_that_name(slug: str) -> None:
    """Every name the page sets in bold is the walk's, or is said not to be walked.

    A walk that found a control by its test id passed while the control read
    otherwise than the page tells the reader to look for.
    """
    named = set(_BOLD.findall((DOCS / "tutorials" / f"{slug}.md").read_text()))
    strings = _strings(WALK_FILES[slug])
    unwalked = dict(WALKS[slug].get("UNWALKED", {}))

    missing = sorted(n for n in named - set(unwalked) if not _spelled(n, strings))
    stale = sorted(n for n in unwalked if n not in named or _spelled(n, strings))
    assert not missing, (
        f"the walk of {slug} spells none of these names the page gives; find the "
        f"control by it (_named) or list it in UNWALKED with the reason: {missing}"
    )
    assert not stale, f"remove from UNWALKED, the page or the walk has moved: {stale}"
