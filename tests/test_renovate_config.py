"""Dependency updates are Renovate on the best-practices preset (see the
metaseed repository's test of the same name for why). The hub additionally
keeps image majors off and merges minor/patch updates itself."""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_renovate_extends_best_practices_and_replaces_dependabot():
    config = json.loads((ROOT / "renovate.json").read_text())
    assert "config:best-practices" in config["extends"]
    rules = config["packageRules"]
    assert any(r.get("automerge") for r in rules)
    assert any(
        r.get("enabled") is False and "major" in r.get("matchUpdateTypes", []) for r in rules
    )
    assert not (ROOT / ".github" / "dependabot.yml").exists()
    assert not (ROOT / ".github" / "workflows" / "dependabot-auto-merge.yml").exists()


def test_production_image_updates_wait_for_a_person():
    """A merged pin reaches the host the next morning (docs/container-updates.md).

    The catch-all automerge rule matches every manager; the production-images
    rule has to switch it off for the compose file the host applies, or an
    upstream image goes from the registry to production with nobody looking.
    """
    config = json.loads((ROOT / "renovate.json").read_text())
    production = [
        r
        for r in config["packageRules"]
        if any(
            p.startswith("ansible/roles/metaseed-hub/files") for p in r.get("matchFileNames", [])
        )
        and r.get("enabled", True)
    ]
    assert production, "no rule names the production compose file"
    # Renovate applies matching rules in order; the last one setting automerge wins.
    assert all(r.get("automerge") is False for r in production)
    later = config["packageRules"].index(production[-1])
    assert not any(r.get("automerge") for r in config["packageRules"][later + 1 :])
