"""Secrets stay out of the repository: the vault, and a scan of every commit.

The Ansible secrets file is vault-encrypted, and every documented run asks for
the password; gitleaks scans staged changes before a commit and the whole
history in CI (docs/developer/architecture.md, *Secret scanning*).

``ansible/secrets.yml`` holds the production database password and the OIDC
client secret. It is kept out of git by ``.gitignore``, which one ``git add -f``
undoes, so it is encrypted with ansible-vault as well (ansible/README.md,
*Secrets*; security review 261202, C07). CI has no copy, so the first check
guards the operator's checkout, where the pre-push hook runs it.
"""

from __future__ import annotations

import re
from pathlib import Path

import yaml

_REPO = Path(__file__).resolve().parent.parent
_SECRETS = _REPO / "ansible" / "secrets.yml"


def test_the_secrets_file_is_vault_encrypted_wherever_it_exists() -> None:
    if _SECRETS.exists():
        first_line = _SECRETS.read_text(encoding="utf-8").split("\n", 1)[0]
        assert first_line.startswith("$ANSIBLE_VAULT;"), (
            "ansible/secrets.yml is plaintext; run ansible-vault encrypt secrets.yml in ansible/"
        )


def test_every_documented_playbook_run_asks_for_the_vault_password() -> None:
    pages = [_REPO / "ansible" / "README.md", *(_REPO / "docs").rglob("*.md")]
    runs = [
        (page.name, line.strip())
        for page in pages
        if page.name != "REVIEW.md"
        for line in page.read_text(encoding="utf-8").splitlines()
        if re.match(r"\s*ansible-playbook ", line)
    ]
    assert runs, "no documented playbook run found; the pattern no longer matches"
    missing = [run for run in runs if "--ask-vault-pass" not in run[1]]
    assert not missing, missing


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
