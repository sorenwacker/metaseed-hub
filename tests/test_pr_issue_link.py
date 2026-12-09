"""A pull request names the issue it closes, the step it is part of, or that it has none.

Merged pull requests that named no issue left their fixed issues open (#347).
The check is metaseed's: ``.github/workflows/issue-link.yml`` calls metaseed's
reusable workflow rather than keeping a copy of its script. See
docs/developer/contributing.md, *Linking a pull request to its issue*.
"""

from __future__ import annotations

import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
WORKFLOW = ROOT / ".github" / "workflows" / "issue-link.yml"
TEMPLATE = ROOT / ".github" / "PULL_REQUEST_TEMPLATE.md"
METASEED_WORKFLOW = "sorenwacker/metaseed/.github/workflows/issue-link.yml"


def test_pull_requests_run_metaseeds_check_from_one_pinned_commit() -> None:
    workflow = yaml.safe_load(WORKFLOW.read_text())
    # PyYAML reads the key `on` as True.
    assert "edited" in workflow[True]["pull_request"]["types"]
    job = workflow["jobs"]["issue-link"]
    path, _, pin = job["uses"].partition("@")
    assert path == METASEED_WORKFLOW
    assert re.fullmatch(r"[0-9a-f]{40}", pin), pin
    # The script is checked out at the same commit the workflow comes from.
    assert job["with"]["metaseed-ref"] == pin


def test_the_template_asks_for_the_issue_it_closes() -> None:
    assert "Closes #" in TEMPLATE.read_text()
