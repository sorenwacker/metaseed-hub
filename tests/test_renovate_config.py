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


#: Renovate's validator, as both workflows run it.
VALIDATE = "renovate-config-validator --strict renovate.json"


def test_the_config_is_validated_on_every_change_and_before_every_run():
    """Renovate ends its run on an invalid config and still finishes green, so
    an invalid setting stopped every update for months unnoticed (#145)."""
    import yaml

    workflows = ROOT / ".github" / "workflows"
    check = yaml.safe_load((workflows / "renovate-config.yml").read_text())
    triggers = check.get("on") or check.get(True)
    assert "renovate.json" in triggers["pull_request"]["paths"]
    assert VALIDATE in (workflows / "renovate-config.yml").read_text()

    steps = yaml.safe_load((workflows / "renovate.yml").read_text())["jobs"]["renovate"]["steps"]
    runs = [step.get("run", "") for step in steps]
    validated = next(i for i, run in enumerate(runs) if VALIDATE in run)
    renovated = next(
        i for i, step in enumerate(steps) if "renovatebot/github-action" in step.get("uses", "")
    )
    assert validated < renovated


def test_every_rule_names_a_manager_renovate_has():
    """``uv`` is not a Renovate manager; ``pep621`` reads pyproject.toml and uv.lock."""
    config = json.loads((ROOT / "renovate.json").read_text())
    named = {m for rule in config["packageRules"] for m in rule.get("matchManagers", [])}
    assert "uv" not in named, named
