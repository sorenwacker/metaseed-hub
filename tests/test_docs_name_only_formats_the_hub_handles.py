"""The docs name only file formats the hub reads or writes.

The publishing page gave ISA-JSON as an export format and the import pages
listed it as an input (#317). The hub writes no ISA-JSON, and its JSON import
reads a dataset as metaseed writes it, not ISA-JSON. ISA-JSON is SEEK's export
format, so only the SEEK page has reason to name it.
"""

from __future__ import annotations

from pathlib import Path

DOCS = Path(__file__).resolve().parents[1] / "docs"

#: Pages that describe SEEK's own ISA-JSON exporter.
SEEK_PAGES = {"datasets/seek.md"}

#: Kept as a record of past findings, not a description of the hub.
NOT_DESCRIPTIONS = {"REVIEW.md"}


def test_isa_json_is_named_only_where_seek_s_exporter_is_described() -> None:
    naming = [
        f"{page.relative_to(DOCS)}:{number}"
        for page in sorted(DOCS.rglob("*.md"))
        if str(page.relative_to(DOCS)) not in SEEK_PAGES | NOT_DESCRIPTIONS
        for number, line in enumerate(page.read_text().splitlines(), 1)
        if "ISA-JSON" in line and "not ISA-JSON" not in line
    ]
    assert not naming, naming
