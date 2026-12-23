"""The stylesheet says each thing once, and the templates use classes that exist.

`hub.css` grew to 7,600 lines with 43 selectors defined twice -- `.sidebar-toggle`
three times with different `top` values, resolved by whichever came last -- and a
whole `.member-card` family from a members panel that no longer existed, while
the live panel's `.member-add` form had no rule at all. Vulture cannot see CSS
or templates, so these two checks are their vulture.
"""

from __future__ import annotations

import re
import shutil
from collections.abc import Iterator
from pathlib import Path

from metaseed.ui_assets import STATIC_DIR as METASEED_STATIC_DIR
from metaseed.ui_assets import stamp_stylesheet, stylesheet_text

from tests.stylesheets import HUB_CSS, hub_css

HUB_UI = Path("src/metaseed_hub/ui")
LIBRARY_STATIC = METASEED_STATIC_DIR


def _top_level_blocks(css: str) -> Iterator[tuple[str, str]]:
    """``(selector, body)`` for every rule outside an at-rule, comments removed."""
    text = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    depth = 0
    buffer = ""
    body_start = 0
    selector = ""
    for index, char in enumerate(text):
        if char == "{":
            if depth == 0:
                selector = " ".join(buffer.split())
                body_start = index + 1
            depth += 1
            buffer = ""
        elif char == "}":
            depth -= 1
            if depth == 0 and not selector.startswith("@"):
                yield selector, text[body_start:index]
            buffer = ""
        elif depth == 0:
            buffer += char


def test_no_selector_is_defined_twice_at_the_top_level() -> None:
    """Across the parts: a rule moved to another part still counts."""
    seen: dict[str, int] = {}
    for selector, _body in _top_level_blocks(hub_css()):
        seen[selector] = seen.get(selector, 0) + 1
    duplicated = sorted(selector for selector, count in seen.items() if count > 1)
    assert seen and not duplicated, f"defined more than once in hub.css: {duplicated}"


IMPORT = re.compile(r'@import url\("(?P<part>[^"?]+)\?h=[0-9a-f]+"\);')


def test_hub_css_holds_only_the_imports_of_its_parts() -> None:
    """``base.html`` links ``hub.css`` with the release version; nginx keeps
    ``/hub/hub-static/`` for a week, so the parts are imported by hash (#434)."""
    entry = HUB_CSS.read_text(encoding="utf-8")
    rest = IMPORT.sub("", re.sub(r"/\*.*?\*/", "", entry, flags=re.S))
    imported = [match["part"] for match in IMPORT.finditer(entry)]
    parts = sorted(path.name for path in HUB_CSS.parent.glob("hub-*.css"))

    assert imported, "hub.css imports no part"
    assert not rest.strip(), f"hub.css holds more than imports: {rest.strip()[:80]!r}"
    assert sorted(imported) == parts, "a part is not imported, or imported twice"


def test_each_import_names_its_part_s_current_hash(tmp_path: Path) -> None:
    """Run ``make stylesheet`` when this fails."""
    copy = tmp_path / "css"
    shutil.copytree(HUB_CSS.parent, copy)

    assert not stamp_stylesheet(copy / HUB_CSS.name), "stale hash in hub.css: run make stylesheet"


def _classes_in_templates() -> set[str]:
    """Literal class names in the hub's templates, Jinja expressions removed."""
    found: set[str] = set()
    for path in (HUB_UI / "templates").rglob("*.html"):
        text = re.sub(r"\{\{.*?\}\}|\{%.*?%\}|\{#.*?#\}", " ", path.read_text(), flags=re.S)
        for attribute in re.findall(r'class="([^"]*)"', text):
            # A token ending in "-" is the literal half of a class the template
            # completes from a value (``diff-{{ kind }}``), not a class itself.
            found.update(
                token
                for token in attribute.split()
                if re.fullmatch(r"[\w-]+", token) and not token.endswith("-")
            )
    return found


def _classes_known_to_styles_or_scripts() -> set[str]:
    """Classes with a rule, or named by a script as a hook, in the hub or the library."""
    sources = [*HUB_CSS.parent.glob("*.css"), *(HUB_UI / "static/js").glob("*.js")]
    sources += list(LIBRARY_STATIC.glob("css/*.css")) + list(LIBRARY_STATIC.glob("js/*.js"))
    known: set[str] = set()
    for path in sources:
        if path.name.endswith(".min.js"):
            continue
        text = path.read_text()
        if path.suffix == ".css":
            known.update(
                re.findall(r"\.([A-Za-z_][\w-]*)", re.sub(r"/\*.*?\*/", "", text, flags=re.S))
            )
        else:
            known.update(re.findall(r"""['"]\.?([A-Za-z_][\w-]*)['"]""", text))
    return known


def test_every_template_class_has_a_rule_or_a_script_that_uses_it() -> None:
    unknown = sorted(_classes_in_templates() - _classes_known_to_styles_or_scripts())
    assert not unknown, (
        "classes the templates use that no stylesheet defines and no script "
        f"reads (drop them, or style them): {unknown}"
    )


def _properties(css: str, selector: str) -> dict[str, str]:
    """The declarations of the top-level rule for exactly ``selector``."""
    for found, body in _top_level_blocks(css):
        if found == selector:
            pairs = (part.split(":", 1) for part in body.split(";") if ":" in part)
            return {name.strip(): value.strip() for name, value in pairs}
    return {}


def test_the_checks_success_card_overrides_every_library_success_property() -> None:
    """The page loads the library's stylesheet before the hub's, and the library
    styles ``.validation-success`` as centred green text. The hub's Checks card
    carries that class too, so it rendered centred and green, its heading
    spilling past the card in the narrow sidebar. The hub's rule must set every
    property the library's does, so a property the library adds later cannot
    leak in the same way."""
    library = _properties(stylesheet_text(), ".validation-success")
    hub = _properties(hub_css(), ".validation-summary.validation-success")
    assert library, "the library no longer styles .validation-success; drop this test"
    assert sorted(set(library) - set(hub)) == []


def test_the_checks_summary_text_wraps_inside_the_card() -> None:
    """A flex item does not shrink below its longest word unless told to, so
    "specification" overflowed the card's border in the sidebar."""
    text = _properties(hub_css(), ".validation-summary-text")
    assert text.get("min-width") == "0"
    assert text.get("overflow-wrap") == "anywhere"
