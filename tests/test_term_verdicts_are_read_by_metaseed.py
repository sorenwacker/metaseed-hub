"""A term verdict becomes a finding by metaseed's rule, never the hub's (#393).

``metaseed.validators.term_finding.term_finding`` is the one rule from what a
term check found to what a validator reports: an error for a value that is not
a term it may be, a *not checked* finding when nobody could say, nothing for a
valid term. metaseed's validators read verdicts only through it. The hub's
entity Validate route read them itself; the two copies of the rule in metaseed
diverged once, when ``validate_cv_terms`` dropped unchecked terms and an OLS
outage read as compliance. See docs/developer/architecture.md.
"""

from __future__ import annotations

import re
from pathlib import Path

HUB_SRC = Path(__file__).resolve().parents[1] / "src" / "metaseed_hub"
_READS_A_VERDICT = re.compile(r"\.is_problem\b|Outcome\.NOT_CHECKED\b")


def test_no_hub_module_reads_a_term_verdict_itself() -> None:
    readers = [
        f"{path.relative_to(HUB_SRC)}:{number}"
        for path in sorted(HUB_SRC.rglob("*.py"))
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1)
        if _READS_A_VERDICT.search(line)
    ]

    assert readers == [], "use metaseed.validators.term_finding.term_finding: " + ", ".join(readers)
