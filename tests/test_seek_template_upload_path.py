"""The hub names SEEK 1.18's place for installing ISA Templates (#375).

SEEK 1.18 has no upload entry under its Templates menu. An administrator
installs the file under Server administration, Enable/disable features, Add
default Templates; the hub's button tooltip said "Templates, populate".
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parents[1] / "src" / "metaseed_hub"
SEEK_ACTIONS = SRC / "ui" / "templates" / "partials" / "seek_actions.html"

#: Any spelling of a populate entry under Templates.
_POPULATE = re.compile(r"Templates\s*(?:->|→|,)\s*populate", re.IGNORECASE)


@pytest.mark.parametrize(
    "path",
    sorted([*SRC.rglob("*.py"), *SRC.rglob("*.html")]),
    ids=lambda p: str(p.relative_to(SRC)),
)
def test_no_place_names_a_templates_populate_entry(path: Path) -> None:
    assert not _POPULATE.search(path.read_text(encoding="utf-8"))


def test_the_templates_button_names_add_default_templates() -> None:
    assert "Add default Templates" in SEEK_ACTIONS.read_text(encoding="utf-8")
