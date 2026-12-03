"""What this repository pulls in is pinned, and every commit is scanned for secrets.

The deployment's own checks live with it, in the private deployment repository;
these cover what is left here: the workflows, Renovate, and gitleaks.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import yaml

_REPO = Path(__file__).resolve().parent.parent
_WORKFLOWS = sorted((_REPO / ".github" / "workflows").glob("*.yml"))
_RENOVATE = _REPO / "renovate.json"


def test_every_workflow_action_is_pinned_to_a_commit() -> None:
    assert _WORKFLOWS
    for workflow in _WORKFLOWS:
        for ref in re.findall(r"uses:\s*(\S+)", workflow.read_text()):
            if ref.startswith("./"):
                continue
            assert re.search(r"@[0-9a-f]{40}$", ref), f"{workflow.name}: {ref}"


def test_the_docs_are_built_from_the_lockfile() -> None:
    docs = (_REPO / ".github" / "workflows" / "docs.yml").read_text()
    assert "pip install" not in docs
    assert "uv run --frozen" in docs


def _gitleaks_hook_rev() -> str:
    config = yaml.safe_load((_REPO / ".pre-commit-config.yaml").read_text())
    repo = next(r for r in config["repos"] if r["repo"].endswith("/gitleaks/gitleaks"))
    assert [h["id"] for h in repo["hooks"]] == ["gitleaks"]
    return str(repo["rev"]).lstrip("v")


def test_commits_are_scanned_for_secrets_before_they_are_made() -> None:
    assert re.fullmatch(r"\d+\.\d+\.\d+", _gitleaks_hook_rev())


def test_ci_scans_the_whole_history_with_the_same_checked_gitleaks() -> None:
    """A history scan covers every tracked file, and secrets deleted since."""
    job = yaml.safe_load((_REPO / ".github" / "workflows" / "ci.yml").read_text())["jobs"][
        "secret-scan"
    ]
    checkout = job["steps"][0]
    assert checkout["with"]["fetch-depth"] == 0
    install = next(s for s in job["steps"] if s.get("name") == "Install gitleaks")
    assert install["env"]["GITLEAKS_VERSION"] == _gitleaks_hook_rev()
    assert re.fullmatch(r"[0-9a-f]{64}", install["env"]["GITLEAKS_SHA256"])
    assert "sha256sum -c" in install["run"]
    scan = next(s for s in job["steps"] if s.get("name") == "Scan the history")
    assert '"$RUNNER_TEMP/gitleaks" git ' in scan["run"]


def test_renovate_runs_from_this_repositorys_own_workflow() -> None:
    """A pull request opened with GITHUB_TOKEN triggers no other workflow, so
    the CI gate would never report on an update and auto-merge could never fire."""
    workflow = (_REPO / ".github" / "workflows" / "renovate.yml").read_text()
    assert "renovatebot/github-action@" in workflow
    assert "configurationFile: renovate.json" in workflow
    assert "schedule:" in workflow and "workflow_dispatch:" in workflow
    assert "token: ${{ secrets.RENOVATE_TOKEN }}" in workflow
    assert "GITHUB_TOKEN" not in workflow.split("token: ")[1].splitlines()[0]


def test_renovate_config_sets_no_schedule_of_its_own() -> None:
    """The workflow cron is the only schedule. GitHub starts scheduled runs hours
    late, so a schedule in renovate.json put every run outside its own window."""
    config = json.loads(_RENOVATE.read_text())

    def schedules(node: object) -> list[str]:
        if isinstance(node, dict):
            found = [str(node["schedule"])] if "schedule" in node else []
            return found + [s for value in node.values() for s in schedules(value)]
        if isinstance(node, list):
            return [s for item in node for s in schedules(item)] + [
                item for item in node if isinstance(item, str) and item.startswith("schedule:")
            ]
        return []

    assert schedules(config) == []
