"""The draft page the hub serves fills metaseed's editor frame and can run it.

The page is rendered for a stored draft, so these tests need the database and
are not among the push hook's file-only gates.

- its scripts resolve to files in the app's static mounts, in the order the
  editor needs;
- every function an inline handler calls, on the page or in the partials
  metaseed's editor swaps into it, is one a loaded script publishes: the
  editor core's functions count only as the core returns them, since a
  function inside the core that the page never receives is not callable
  (#429, where Apply called such a function);
- the help markers stay inside the frame.
"""

import re
from pathlib import Path

import pytest
from metaseed.ui_assets import TEMPLATES_DIR as METASEED_TEMPLATES_DIR
from sqlalchemy.ext.asyncio import AsyncSession

from tests.test_spec_builder_assets import (
    INLINE_SCRIPT_RE,
    SCRIPT_SRC_RE,
    defined_names,
    handler_called_names,
    resolve_script_src,
)


def published_names(script: Path) -> set[str]:
    """What a script makes callable from an inline handler.

    The editor core defines its functions inside a factory and publishes only
    what the factory returns; metaseed's wiring assigns those to ``window``.
    Any other script publishes its top-level declarations and ``window``
    assignments.
    """
    text = script.read_text()
    if script.name == "spec-builder-core.js":
        returned = text[text.rindex("        return {") :]
        return set(re.findall(r"^\s+(\w+),?$", returned, re.MULTILINE))
    top_level = set(re.findall(r"^(?:async\s+)?function\s+([A-Za-z_$][\w$]*)", text, re.MULTILINE))
    return top_level | set(re.findall(r"\bwindow\.([A-Za-z_$][\w$]*)\s*=", text))


async def _draft_page(session: AsyncSession) -> str:
    """The draft page the hub serves for a stored draft."""
    from metaseed.specs.schema import EntityDefSpec, ProfileSpec

    from tests.signed_in import owned_draft, signed_in

    spec = ProfileSpec(
        name="test-assets",
        version="1.0",
        root_entity="Study",
        entities={"Study": EntityDefSpec(description="a study")},
    )
    draft_id, sub = await owned_draft(session, spec)
    with signed_in(sub) as client:
        response = client.get(f"/hub/spec-builder/{draft_id}")
    assert response.status_code == 200
    return response.text


@pytest.mark.asyncio
async def test_the_draft_page_s_scripts_exist_in_order(session: AsyncSession, app_db: None) -> None:
    srcs = [s.split("?")[0] for s in SCRIPT_SRC_RE.findall(await _draft_page(session))]
    missing = [s for s in srcs if (r := resolve_script_src(s)) is None or not r.is_file()]
    assert not missing, f"scripts that resolve to no file: {missing}"
    expected_order = [
        "/hub/static/js/erd-common.js",
        "/hub/static/js/spec-builder-core.js",
        "/hub/static/js/spec-builder.js",
        "/hub/static/js/ontology-autocomplete.js",
        "/hub/hub-static/js/spec-builder-lookup.js",
    ]
    positions = [srcs.index(s) for s in expected_order]
    assert positions == sorted(positions), f"wrong load order: {srcs}"


@pytest.mark.asyncio
async def test_every_handler_on_the_draft_page_is_published(
    session: AsyncSession, app_db: None
) -> None:
    page = await _draft_page(session)
    available = defined_names("\n".join(INLINE_SCRIPT_RE.findall(page)))
    for src in SCRIPT_SRC_RE.findall(page):
        resolved = resolve_script_src(src)
        if resolved is not None and resolved.is_file():
            available |= published_names(resolved)
    partials = sorted((Path(METASEED_TEMPLATES_DIR) / "spec_builder" / "partials").glob("*.html"))
    unresolved = []
    for name, html in [("draft page", page)] + [(p.name, p.read_text()) for p in partials]:
        own = defined_names("\n".join(INLINE_SCRIPT_RE.findall(html)))
        for called in sorted(handler_called_names(html) - available - own):
            unresolved.append(f"{name}: {called}()")
    assert not unresolved, "\n".join(unresolved)


@pytest.mark.asyncio
async def test_the_builder_confines_the_help_markers_to_itself(
    session: AsyncSession, app_db: None
) -> None:
    """The library's script marks every ``title`` under the element carrying
    ``data-help-root``; without one it marks the whole page, which put a "?"
    on the header's development chip and the footer's version string. The
    root is metaseed's editor frame, which the draft page fills."""
    page = await _draft_page(session)

    assert page.count("data-help-root") == 1
    assert 'class="spec-editor-frame" data-help-root' in page
