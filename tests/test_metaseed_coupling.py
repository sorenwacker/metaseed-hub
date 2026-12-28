"""Gate test: the hub imports nothing from metaseed's web package, ``metaseed.ui``.

The hub consumes metaseed through its public API and the names metaseed declares
for an integrator. The asset directories it mounts come from the declared
``metaseed.ui_assets`` (hub #413); a boundary module that derived them from
``metaseed.ui`` was the last import of the web package (#53 step 4). This test
scans every module under ``src/metaseed_hub`` (including function-level imports)
and fails on any import of ``metaseed.ui``.
"""

import ast
from pathlib import Path

SRC_ROOT = Path(__file__).resolve().parent.parent / "src" / "metaseed_hub"


def _metaseed_ui_imports(path: Path) -> list[str]:
    """Collect ``metaseed.ui`` imports anywhere in a module.

    Walks the full AST, so imports nested inside functions or
    ``TYPE_CHECKING`` blocks are found as well.

    Args:
        path: Python source file to scan.

    Returns:
        ``"<relative path>:<line>: <import statement>"`` entries for each hit.
    """
    hits: list[str] = []
    tree = ast.parse(path.read_text(encoding="utf-8"))
    relative = path.relative_to(SRC_ROOT.parent.parent)
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name == "metaseed.ui" or alias.name.startswith("metaseed.ui."):
                    hits.append(f"{relative}:{node.lineno}: import {alias.name}")
        elif isinstance(node, ast.ImportFrom) and node.level == 0:
            module = node.module or ""
            if module == "metaseed.ui" or module.startswith("metaseed.ui."):
                names = ", ".join(alias.name for alias in node.names)
                hits.append(f"{relative}:{node.lineno}: from {module} import {names}")
    return hits


def test_no_hub_module_imports_metaseed_ui() -> None:
    """No module under src/metaseed_hub imports metaseed.ui."""
    offenders: list[str] = []
    for path in sorted(SRC_ROOT.rglob("*.py")):
        offenders.extend(_metaseed_ui_imports(path))
    assert not offenders, (
        "the hub imports nothing from metaseed.ui; take the asset directories from "
        "metaseed.ui_assets and everything else from the public or declared API:\n"
        + "\n".join(offenders)
    )


# Private attributes of metaseed objects the hub has reached for in the past.
# Each has a public equivalent; reaching past it couples the hub to metaseed's
# internals just as an internal import would, and static analysis cannot tell a
# metaseed object from a hub one, so the check is a named list rather than a
# blanket rule on leading underscores.
PRIVATE_METASEED_ATTRIBUTES = {"_model": "EntityHelper.model"}


def _private_attribute_uses(path: Path) -> list[str]:
    """Accesses of a known metaseed-private attribute in one module."""
    tree = ast.parse(path.read_text())
    found: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute) and node.attr in PRIVATE_METASEED_ATTRIBUTES:
            public = PRIVATE_METASEED_ATTRIBUTES[node.attr]
            found.append(
                f"{path.relative_to(SRC_ROOT.parent.parent)}:{node.lineno} "
                f"uses .{node.attr}; use {public}"
            )
    return found


def test_no_module_reaches_past_a_public_attribute() -> None:
    """The hub uses metaseed's public surface, not the object's private one.

    ``EntityHelper._model`` was read in eight places while ``.model`` -- the
    same object -- is public. A private attribute can be renamed in a patch
    release without warning, so each use is a break waiting for an upgrade.
    """
    offenders: list[str] = []
    for path in sorted(SRC_ROOT.rglob("*.py")):
        offenders.extend(_private_attribute_uses(path))
    assert not offenders, "use metaseed's public attributes:\n" + "\n".join(offenders)


def _metaseed_imports(path: Path) -> list[tuple[int, str, str | None]]:
    """``(line, module, name)`` for each metaseed import in one module, nested ones included."""
    found: list[tuple[int, str, str | None]] = []
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            if node.module == "metaseed" or node.module.startswith("metaseed."):
                found.extend((node.lineno, node.module, alias.name) for alias in node.names)
        elif isinstance(node, ast.Import):
            found.extend(
                (node.lineno, alias.name, None)
                for alias in node.names
                if alias.name == "metaseed" or alias.name.startswith("metaseed.")
            )
    return found


def _supported(module: str, name: str | None) -> bool:
    """Whether metaseed exports, declares or lists as pending this import (#403).

    metaseed's own rule, ``integration_surface.allows``, asked of the installed
    package, so the hub is held to the metaseed it runs on by the same check
    metaseed's ``tests/test_integration_surface.py`` applies.
    """
    from metaseed import integration_surface

    return integration_surface.allows(module, name)


def test_the_hub_imports_only_what_metaseed_exports_or_declares() -> None:
    """No hub module imports a metaseed name outside ``__all__``, ``DECLARED`` and ``PENDING``.

    A name metaseed does not declare is not under its change policy: it can be
    renamed in any release, and an import of it is contract by accident. The
    hub asks metaseed to declare what it needs instead (docs/developer/architecture.md).
    """
    outside = [
        f"{path.relative_to(SRC_ROOT.parent.parent)}:{line}: {module}"
        + (f".{name}" if name else "")
        for path in sorted(SRC_ROOT.rglob("*.py"))
        for line, module, name in _metaseed_imports(path)
        if not _supported(module, name)
    ]
    assert outside == []


#: Ways past metaseed's client to its engine (metaseed ADR 008, #484).
ENGINE_MODULES = ("metaseed.engine", "metaseed.facade")
ENGINE_ATTRIBUTES = {
    "get_helper",
    "require_helper",
    "facade",
    "from_facade",
    "get_or_create_facade",
}


def _reaches_past_the_client(path: Path) -> list[str]:
    """Each import of the engine or the facade, and each engine attribute, in one module."""
    hits = [
        f"{line}: imports {module}"
        for line, module, _ in _metaseed_imports(path)
        if any(module == m or module.startswith(f"{m}.") for m in ENGINE_MODULES)
    ]
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Attribute) and node.attr in ENGINE_ATTRIBUTES:
            hits.append(f"{node.lineno}: .{node.attr}")
        if isinstance(node, ast.Name) and node.id == "ProfileFacade":
            hits.append(f"{node.lineno}: ProfileFacade")
    return hits


def test_the_hub_reaches_records_through_the_client() -> None:
    """No hub module reaches past ``MetaseedClient`` to metaseed's engine.

    The hub asked ``ProfileFacade`` for engine helpers and handed the engine's
    own models around, so the client's promises (immutable results, only
    ``MetaseedError``) did not hold for it, and every change to the engine
    broke it. ``ProfileFacade`` is for notebooks; the hub uses the client's
    contracts (docs/developer/architecture.md).
    """
    offenders = [
        f"{path.relative_to(SRC_ROOT.parent.parent)}:{hit}"
        for path in sorted(SRC_ROOT.rglob("*.py"))
        for hit in _reaches_past_the_client(path)
    ]
    assert offenders == [], "use MetaseedClient's contracts:\n" + "\n".join(offenders)
