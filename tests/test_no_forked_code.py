"""No hub module may re-implement what the library already does.

The export was a fork: 194 lines holding the hub's own ``build_workbook``,
``_escape_formula`` and ``_format_cell_value``, comments copied verbatim,
differing from metaseed's only in taking a client where the library's took an
application state object. It stayed correct and stopped improving — dropdowns
for controlled vocabularies, cross-sheet reference pickers, tables, headings
carrying their descriptions all landed in the library and reached the standalone
application, while the hub kept exporting bare grids.

The library now builds from a client, which both applications hold, and the copy
is gone. This gate is here so the next one is caught while it is one function
long, in the same spirit as the template gate next door.
"""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

HUB_SRC = Path("src/metaseed_hub")

#: Modules that may build a workbook themselves, with the reason. Empty: the
#: library builds workbooks, and the hub asks it to.
MAY_BUILD_WORKBOOKS: dict[str, str] = {}

#: Function names the library owns. A hub module defining one of these is
#: re-implementing it, whatever the body says.
LIBRARY_FUNCTIONS = frozenset(
    {
        "_escape_formula",
        "_format_cell_value",
        "_status",
        "_version_key",
        "build_workbook_from_client",
        "collect_entities_by_type",
        "version_key",
        "version_sort_key",
    }
)


#: Hub functions with the name of a public metaseed function that do another
#: job, each with what it does instead.
NOT_A_COPY: dict[str, str] = {
    "canonical_json": "a dataset release's bytes; the library's are a profile's",
    "check": "the container drift command; the library's validates files",
    "compare": "compares container digests; the library's compares profiles",
    "content_hash": "a dataset release's digest; the library's is a profile's",
    "create_app": "the hub's application; the library's is the standalone one",
    "create_dataset": "writes a dataset row; the library's is a CLI command",
    "create_spec_builder_router": "routes over drafts stored in the database",
    "delete_dataset": "deletes a dataset row; the library's is a CLI command",
    "delete_draft": "removes a draft row; the library's asks a hub to",
    "import_record": "imports into the database; the library's is a CLI command",
    "list_datasets": "lists dataset rows; the library's is a CLI command",
    "load_profile_spec": "looks a profile up per tenant in the database",
    "main": "a script entry point",
    "record_title": "an imported record's title; the library's places SEEK rows",
    "register_entity_tools": "MCP tools over datasets in the database",
    "register_ontology_tools": "MCP tools over the hub's datasets",
    "register_profile_tools": "MCP tools over the hub's specifications",
    "short_hash": "a dataset release's hash as shown",
    "version": "a dataset's version history; the library's prints its version",
}

#: Copies of library functions not yet removed, each with its issue. The
#: library's versions take the standalone application's state, not a client.
KNOWN_COPIES: dict[str, str] = {}


def _library_functions() -> set[str]:
    """Every public top-level function name in the installed metaseed package."""
    import metaseed

    names: set[str] = set()
    # Every directory of the package, not only the core's: an editable install
    # keeps each plugin (metaseed.seek, ...) in a directory of its own, while
    # a release installs them all into one, and the answer must not differ.
    for path in (file for root in metaseed.__path__ for file in Path(root).rglob("*.py")):
        for node in ast.parse(path.read_text(encoding="utf-8")).body:
            if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
                if not node.name.startswith("_"):
                    names.add(node.name)
    return names


def _hub_functions() -> dict[str, list[str]]:
    """Public top-level hub functions, with the modules defining them."""
    found: dict[str, list[str]] = {}
    for path in _python_files():
        for node in ast.parse(path.read_text()).body:
            if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
                if not node.name.startswith("_"):
                    found.setdefault(node.name, []).append(str(path.relative_to(HUB_SRC)))
    return found


def test_no_hub_function_shares_a_name_with_the_librarys_unexplained() -> None:
    """A library function name in the hub is a copy unless it says otherwise.

    ``LIBRARY_FUNCTIONS`` names what someone remembered to list; the spec
    builder's six helpers were not on it, and their copies drifted (the hub's
    ``validate_field_name`` refused a hyphen metaseed accepts, review finding
    47). The library's names are read from the package instead.
    """
    hub = _hub_functions()
    shared = set(hub) & _library_functions()
    unexplained = sorted(shared - set(NOT_A_COPY) - set(KNOWN_COPIES))
    assert not unexplained, (
        "these hub functions have the name of a metaseed function; import the "
        "library's, or list the name in NOT_A_COPY with what it does instead:\n  "
        + "\n  ".join(f"{name}: {', '.join(hub[name])}" for name in unexplained)
    )


def test_the_lists_name_only_what_still_collides() -> None:
    """An entry that no longer collides is stale and would excuse the next copy."""
    shared = set(_hub_functions()) & _library_functions()
    stale = sorted((set(NOT_A_COPY) | set(KNOWN_COPIES)) - shared)
    assert not stale, f"no longer shared with the library; remove: {stale}"


def _python_files() -> list[Path]:
    return sorted(HUB_SRC.rglob("*.py"))


def _type_checking_lines(tree: ast.AST) -> set[int]:
    """Line numbers inside ``if TYPE_CHECKING:`` blocks.

    Imports there exist for annotations and are erased at runtime, so they
    cannot be building anything.
    """
    lines: set[int] = set()
    for node in ast.walk(tree):
        if not isinstance(node, ast.If):
            continue
        test = node.test
        named = (isinstance(test, ast.Name) and test.id == "TYPE_CHECKING") or (
            isinstance(test, ast.Attribute) and test.attr == "TYPE_CHECKING"
        )
        if named:
            for child in node.body:
                for inner in ast.walk(child):
                    if hasattr(inner, "lineno"):
                        lines.add(inner.lineno)
    return lines


def _defined_functions(tree: ast.AST) -> set[str]:
    return {
        node.name
        for node in ast.walk(tree)
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef)
    }


def test_no_module_reimplements_a_library_function() -> None:
    offenders: list[str] = []
    for path in _python_files():
        defined = _defined_functions(ast.parse(path.read_text()))
        for name in sorted(defined & LIBRARY_FUNCTIONS):
            offenders.append(f"{path}: {name}")

    assert not offenders, (
        "these re-implement functions the library owns; import them instead:\n  "
        + "\n  ".join(offenders)
    )


def test_only_the_library_builds_workbooks() -> None:
    """A hub module constructing an ``openpyxl`` workbook is writing an export.

    Reading one is fine — imports are checked, not every openpyxl use — because
    the import side genuinely differs between the two applications. An import
    under ``TYPE_CHECKING`` is fine too: naming the type a function returns is
    not building one.
    """
    offenders: list[str] = []
    for path in _python_files():
        module = str(path.relative_to(HUB_SRC))
        if module in MAY_BUILD_WORKBOOKS:
            continue
        tree = ast.parse(path.read_text())
        typing_only = _type_checking_lines(tree)
        for node in ast.walk(tree):
            if node.lineno in typing_only if hasattr(node, "lineno") else False:
                continue
            imported_workbook = (
                isinstance(node, ast.ImportFrom)
                and (node.module or "").startswith("openpyxl")
                and any(alias.name == "Workbook" for alias in node.names)
            )
            if imported_workbook:
                offenders.append(f"{module}: imports openpyxl.Workbook")

    assert not offenders, (
        "these build workbooks themselves rather than asking metaseed:\n  " + "\n  ".join(offenders)
    )


def test_the_export_delegates_rather_than_duplicating() -> None:
    """The hub's export module is a filename and a delegation, nothing more."""
    source = (HUB_SRC / "ui/services/export.py").read_text()

    assert "build_workbook_from_client" in source, (
        "the hub no longer delegates the workbook to the library"
    )
    assert "number_format" not in source, (
        "cell-level formatting has crept back into the hub's export"
    )


# Templates that draw a *specification's* structure -- its entity definitions
# and the containment fields between them -- rather than a dataset's entities.
# Different data and a different picture: metaseed's graph.js renders the
# `{nodes, edges, entity_types}` a dataset client produces, and has nothing to
# say about a spec that has no instances yet. They are not copies of it.
DRAW_A_SPECIFICATION_NOT_A_DATASET = {
    "spec_builder/view.html",
}


def test_no_template_draws_the_dataset_graph_itself() -> None:
    """The entity graph is metaseed's; a template redrawing it is a fork.

    `graph.html` carried ~280 lines of inlined vis.js drawing -- a lesser copy of
    `metaseed/ui/static/js/graph.js`, which has the legend with per-entity-type
    counts, click-a-type-to-hide, and the layout controls. The copy existed
    because the library's drawing could not be reused without its transport;
    that is no longer true, so a reappearance is drift rather than necessity.
    """
    from pathlib import Path

    templates = Path("src/metaseed_hub/ui/templates")
    offenders: list[str] = []
    for path in sorted(templates.rglob("*.html")):
        name = str(path.relative_to(templates))
        if name in DRAW_A_SPECIFICATION_NOT_A_DATASET:
            continue
        if "new vis.Network" in path.read_text():
            offenders.append(name)

    assert not offenders, (
        "these draw the dataset graph themselves rather than loading metaseed's "
        "graph.js:\n  " + "\n  ".join(offenders)
    )


@pytest.mark.parametrize("template", ["graph.html", "dataset.html"])
def test_every_page_with_a_graph_loads_the_library_drawing(template: str) -> None:
    """Deleting the fork is only half of it; the page must use the real one.

    Two pages draw the graph: the standalone window and the dataset page,
    where it opens beside the editor. Both load the same file and supply
    only the data URL.
    """
    from pathlib import Path

    page = Path("src/metaseed_hub/ui/templates") / template
    markup = page.read_text()

    assert "/hub/static/js/graph.js" in markup, f"{template} must load metaseed's graph.js"
    assert "METASEED_GRAPH_URL" in markup, (
        "the host supplies the data URL; that is the whole of its side of the contract"
    )


#: Controls metaseed's graph script reads that the hub's toolbars leave out on
#: purpose, with the reason. A control missing from here and from a toolbar
#: fails the gate below.
GRAPH_CONTROLS_NOT_OFFERED: dict[str, str] = {
    "graph-gravity": "never offered by the hub; the script uses its default",
    "graph-edge-width": "never offered by the hub; the script uses its default",
}

#: Elements the script looks up that are the canvas and its surroundings, not
#: controls a toolbar offers.
GRAPH_STRUCTURE = {"graph-view", "graph-legend", "graph-container"}


@pytest.mark.parametrize("template", ["graph.html", "dataset.html"])
def test_every_graph_toolbar_offers_the_librarys_controls(template: str) -> None:
    """A control the library's graph supports must be in the hub's toolbars.

    The script looks each control up by id and does nothing when it is absent,
    so a toolbar that omits one fails silently. That is how the hub went
    without the physics toggle: the script had it, neither toolbar did, and a
    graph that never settled could not be stopped.
    """
    import re

    from metaseed.ui_assets import STATIC_DIR as METASEED_STATIC_DIR

    script = (METASEED_STATIC_DIR / "js" / "graph.js").read_text()
    looked_up = set(re.findall(r"getElementById\('(graph-[a-z-]+)'\)", script))
    assert "graph-physics-btn" in looked_up, "the scan no longer finds the script's controls"

    markup = (Path("src/metaseed_hub/ui/templates") / template).read_text()
    wanted = looked_up - GRAPH_STRUCTURE - set(GRAPH_CONTROLS_NOT_OFFERED)
    missing = sorted(control for control in wanted if f'id="{control}"' not in markup)

    assert not missing, (
        f"{template} has no element for these graph controls: {missing}. Add "
        "them to the toolbar, or list them in GRAPH_CONTROLS_NOT_OFFERED with a reason."
    )


def test_the_explorer_panel_is_the_librarys() -> None:
    """The hub's explorer used to carry its own selectEntity -- a lesser copy of
    metaseed's panel that showed fields as name and type while metaseed's showed
    every attribute, the rules and the profile. The panel is one script the
    library serves; the hub loads it and defines none of it."""
    template = (
        Path(__file__).resolve().parent.parent / "src/metaseed_hub/ui/templates/explore/index.html"
    ).read_text()
    assert "/static/js/explore-panel.js" in template
    for own in ("function selectEntity", "function renderRule", "function renderFieldDetails"):
        assert own not in template, f"the hub defines {own} itself"
    assert 'id="rules-section"' in template and 'id="profile-section"' in template


def test_the_explorer_names_and_filters_profiles_as_the_library_does() -> None:
    """The hub's explorer labelled its switches with the profile name alone
    (*miappe* beside *miappe* when two versions were compared) and hid every
    entity present in both profiles behind *Common*, changed ones included.
    metaseed 0.97.1 names a profile and decides what a switch hides in the
    scripts it serves (nameProfiles and profileName in explore-panel.js,
    nodeIsVisible in explore-graph.js); the hub calls them and decides neither."""
    template = (
        Path(__file__).resolve().parent.parent / "src/metaseed_hub/ui/templates/explore/index.html"
    ).read_text()
    for call in ("nameProfiles(", "profileName(profiles[0])", "nodeIsVisible(node"):
        assert call in template, f"the explorer does not call {call}"
    for own in ("inBase && inCompare", ".split('/')[0]", ">Common<", "> Common<"):
        assert own not in template, f"the explorer still decides {own!r} itself"


def test_every_template_is_rendered_or_included_somewhere() -> None:
    """A template nothing renders is dead code that still gets edited.

    Seven were found at once: two copies of an explorer view that had drifted
    apart (one had the validation-rules list, the other did not), a compare
    page, three partials and a spec-builder start page -- none reachable from
    any route. Vulture cannot see templates, so this is their vulture.
    """
    from pathlib import Path

    root = Path("src/metaseed_hub")
    templates = root / "ui/templates"
    sources = "\n".join(
        path.read_text() for path in [*root.rglob("*.py"), *templates.rglob("*.html")]
    )
    dead = [
        str(path.relative_to(templates))
        for path in sorted(templates.rglob("*.html"))
        if str(path.relative_to(templates)) not in sources
    ]
    assert not dead, f"templates nothing renders, includes or extends: {dead}"


def test_no_module_reads_a_workbook_itself() -> None:
    """Reading an exported workbook is the library's job, not the hub's.

    The hub had its own parser, and the copy was behind metaseed's in ways that
    changed data on every round trip: it never removed the quote the export puts
    in front of a formula-triggering cell, and never split a scalar list back
    out of the cell the export joined it into. Both were invisible because the
    hub's own tests only checked that entities arrived, not that their values
    survived.

    ``read_only`` loading for anything else is still a fork of the same thing:
    the file format has one reader.
    """
    offenders: list[str] = []
    for path in _python_files():
        tree = ast.parse(path.read_text())
        typing_only = _type_checking_lines(tree)
        for node in ast.walk(tree):
            if getattr(node, "lineno", None) in typing_only:
                continue
            if isinstance(node, ast.ImportFrom) and (node.module or "").startswith("openpyxl"):
                offenders.append(f"{path.relative_to(HUB_SRC)}: imports {node.module}")
            elif isinstance(node, ast.Import) and any(
                alias.name.startswith("openpyxl") for alias in node.names
            ):
                offenders.append(f"{path.relative_to(HUB_SRC)}: imports openpyxl")

    assert not offenders, (
        "these read workbooks themselves rather than asking metaseed's "
        "workbook_to_payload:\n  " + "\n  ".join(offenders)
    )


def test_the_workbook_parser_delegates_to_the_library() -> None:
    """Deleting the copy is only half of it; the hub must use the real one."""
    source = (HUB_SRC / "ui/helpers/uploads.py").read_text()

    assert "workbook_to_payload" in source, (
        "the hub no longer delegates workbook parsing to the library"
    )
    assert "load_workbook" not in source, "workbook reading has crept back into the hub"


_BUMPS = {"none", "patch", "minor", "major"}


def test_the_hub_ranks_no_version_bumps_itself() -> None:
    """Whether a declared bump covers the required one is metaseed's answer (#406).

    ``metaseed.specs.versioning.bump_satisfies`` decides it for the MCP
    ``spec_compare`` tool and the comparison report; a ranking table of the
    hub's own, a dict keyed by the bump names, would let the publish check
    answer differently.
    """
    offenders = [
        f"{path.relative_to(HUB_SRC)}:{node.lineno}"
        for path in _python_files()
        for node in ast.walk(ast.parse(path.read_text()))
        if isinstance(node, ast.Dict)
        and _BUMPS <= {key.value for key in node.keys if isinstance(key, ast.Constant)}
    ]
    assert offenders == [], "rank bumps with metaseed's bump_satisfies instead:\n  " + "\n  ".join(
        offenders
    )
