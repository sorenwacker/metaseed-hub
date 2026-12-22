"""Spec-builder asset integrity and the metaseed reuse boundary.

The hub does not fork metaseed's spec-builder JavaScript or its page frame. The
draft page fills metaseed's ``spec_builder/frame.html`` (metaseed ADR 012),
whose scripts are metaseed's; the hub's ``spec-builder-lookup.js`` only
configures the ontology lookup. These tests read files only, so the push hook
runs them; ``tests/test_the_served_draft_page.py`` checks the page the hub
serves:

- every literal ``<script src>`` resolves to an existing file in one of the
  app's static mounts;
- the hub's lookup script does not redefine functions the shared modules
  provide (the anti-fork gate).
"""

import re
from pathlib import Path

from metaseed.ui_assets import STATIC_DIR as METASEED_STATIC_DIR

from metaseed_hub.ui.app import STATIC_DIR, UI_DIR

TEMPLATES_DIR = UI_DIR / "templates"
SPEC_BUILDER_TEMPLATES_DIR = TEMPLATES_DIR / "spec_builder"
HUB_LOOKUP_JS = STATIC_DIR / "js" / "spec-builder-lookup.js"

# Browser URL prefix -> mounted directory. The app serves the hub mount at
# /hub-static ("hub-static") and metaseed's packaged static directory at
# /static ("metaseed-static"); behind the reverse proxy both are additionally
# reachable under the /hub root path, which the templates use.
MOUNT_PREFIXES = [
    ("/hub/hub-static/", STATIC_DIR),
    ("/hub-static/", STATIC_DIR),
    ("/hub/static/", METASEED_STATIC_DIR),
    ("/static/", METASEED_STATIC_DIR),
]

SCRIPT_SRC_RE = re.compile(r'<script[^>]*\bsrc="([^"]+)"')
INLINE_SCRIPT_RE = re.compile(r"<script(?![^>]*\bsrc=)[^>]*>(.*?)</script>", re.DOTALL)
HANDLER_ATTR_RE = re.compile(r'\b(?:on[a-z]+|hx-on[:\w.-]*)="([^"]*)"')
CALLED_NAME_RE = re.compile(r"(?<![\w.$])([A-Za-z_$][\w$]*)\s*\(")
DEFINED_NAME_RES = [
    re.compile(r"\bfunction\s+([A-Za-z_$][\w$]*)\s*\("),
    re.compile(r"\bwindow\.([A-Za-z_$][\w$]*)\s*="),
    re.compile(r"\b(?:var|let|const)\s+([A-Za-z_$][\w$]*)\s*="),
]

# Names callable in inline handlers without a script defining them.
BUILTINS = {
    "alert",
    "confirm",
    "prompt",
    "parseInt",
    "parseFloat",
    "fetch",
    "encodeURIComponent",
    "decodeURIComponent",
    "setTimeout",
    "String",
    "Number",
    "Boolean",
    "Date",
    "Event",
}
JS_KEYWORDS = {
    "if",
    "for",
    "while",
    "return",
    "function",
    "switch",
    "catch",
    "typeof",
    "new",
    "in",
    "of",
    "do",
    "else",
    "try",
    "throw",
}

# Functions owned by metaseed's shared modules. The hub wiring script must not
# define any of them; the installed shared modules must define all of them.
SHARED_GRAPH_FUNCTIONS = [
    "buildGraphData",
    "buildNodeConfig",
    "buildNodeLabel",
    "buildEntityEdges",
    "storeOriginalColors",
    "createEdge",
    "attachNetworkEventHandlers",
    "selectEntity",
    "rebuildGraph",
    "refreshGraph",
    "deleteEntity",
    "updateEntity",
    "saveSpec",
    "submitAddEntityForm",
    "showContextMenu",
    "hideEntity",
    "showEntity",
    "showAllEntities",
    "updateHiddenCount",
    "switchSidebarTab",
    "showRuleModal",
    "hideRuleModal",
]
SHARED_AUTOCOMPLETE_FUNCTIONS = [
    "attachAutocomplete",
    "fetchSuggestions",
    "renderDropdown",
    "handleKeydown",
    "highlightOption",
    "selectOption",
]


def resolve_script_src(src: str) -> Path | None:
    """Map a template script URL to a file path under a static mount.

    Args:
        src: The src attribute value, possibly with a query string.

    Returns:
        The resolved path, or None when no mount prefix matches.
    """
    path = src.split("?")[0]
    for prefix, directory in MOUNT_PREFIXES:
        if path.startswith(prefix):
            return directory / path[len(prefix) :]
    return None


def spec_builder_templates() -> list[Path]:
    return sorted(SPEC_BUILDER_TEMPLATES_DIR.rglob("*.html"))


def defined_names(js_text: str) -> set[str]:
    names: set[str] = set()
    for pattern in DEFINED_NAME_RES:
        names.update(pattern.findall(js_text))
    return names


def handler_called_names(html_text: str) -> set[str]:
    names: set[str] = set()
    for handler in HANDLER_ATTR_RE.findall(html_text):
        names.update(CALLED_NAME_RE.findall(handler))
    return names - BUILTINS - JS_KEYWORDS


class TestScriptSrcsResolve:
    """Every <script src> the spec-builder pages load maps to a real file."""

    def test_all_literal_script_srcs_exist(self) -> None:
        missing = []
        for template in spec_builder_templates():
            for src in SCRIPT_SRC_RE.findall(template.read_text()):
                if src.startswith("{{"):
                    continue  # an address from the context; the served page is checked below
                resolved = resolve_script_src(src)
                if resolved is None:
                    missing.append(f"{template.name}: {src} matches no mount")
                elif not resolved.is_file():
                    missing.append(f"{template.name}: {src} -> {resolved} does not exist")
        assert not missing, "\n".join(missing)


class TestNoFork:
    """The hub's lookup script must not redefine shared module functions."""

    def test_hub_script_does_not_define_shared_functions(self) -> None:
        hub_declared = set(DEFINED_NAME_RES[0].findall(HUB_LOOKUP_JS.read_text()))
        forked = sorted(set(SHARED_GRAPH_FUNCTIONS + SHARED_AUTOCOMPLETE_FUNCTIONS) & hub_declared)
        assert not forked, f"spec-builder-lookup.js redefines shared functions: {forked}"

    def test_installed_core_defines_shared_graph_functions(self) -> None:
        core = defined_names((METASEED_STATIC_DIR / "js" / "spec-builder-core.js").read_text())
        missing = sorted(set(SHARED_GRAPH_FUNCTIONS) - core)
        assert not missing, f"spec-builder-core.js is missing: {missing}"

    def test_installed_autocomplete_defines_shared_functions(self) -> None:
        widget = defined_names(
            (METASEED_STATIC_DIR / "js" / "ontology-autocomplete.js").read_text()
        )
        missing = sorted(set(SHARED_AUTOCOMPLETE_FUNCTIONS) - widget)
        assert not missing, f"ontology-autocomplete.js is missing: {missing}"
