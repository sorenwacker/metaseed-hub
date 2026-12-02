"""The Ansible secrets file is vault-encrypted, and every documented run asks for the password.

``ansible/secrets.yml`` holds the production database password and the OIDC
client secret. It is kept out of git by ``.gitignore``, which one ``git add -f``
undoes, so it is encrypted with ansible-vault as well (ansible/README.md,
*Secrets*; security review 261202, C07). CI has no copy, so the first check
guards the operator's checkout, where the pre-push hook runs it.
"""

from __future__ import annotations

import re
from pathlib import Path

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
