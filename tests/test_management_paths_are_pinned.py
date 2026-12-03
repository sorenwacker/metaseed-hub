"""What reaches the server or the docs site is pinned, not taken on trust.

Ansible connects only to a host whose key is in the repository's known_hosts;
uv is installed from a pinned release whose checksum is checked; every workflow
action is named by commit, and the docs are built from the lockfile
(ansible/README.md, *Initial Setup*; security review 261202, C09).
"""

from __future__ import annotations

import configparser
import re
from pathlib import Path

import yaml

_REPO = Path(__file__).resolve().parent.parent
_ANSIBLE = _REPO / "ansible"
_WORKFLOWS = sorted((_REPO / ".github" / "workflows").glob("*.yml"))


def _ssh_settings() -> tuple[configparser.ConfigParser, str]:
    config = configparser.ConfigParser()
    config.read(_ANSIBLE / "ansible.cfg")
    return config, config.get("ssh_connection", "ssh_args", fallback="")


def test_ansible_checks_the_host_key() -> None:
    config, ssh_args = _ssh_settings()
    assert config.get("defaults", "host_key_checking", fallback="True") != "False"
    assert "-o StrictHostKeyChecking=yes" in ssh_args
    assert "-o UserKnownHostsFile=known_hosts" in ssh_args


def test_the_server_s_keys_are_pinned_under_the_name_ansible_connects_to() -> None:
    inventory = yaml.safe_load((_ANSIBLE / "inventory" / "production.yml").read_text())
    host = inventory["all"]["hosts"]["metaseed"]["ansible_host"]
    assert host.count(".") >= 2, "a short name resolves through the DNS search domain"
    entries = [
        line.split()
        for line in (_ANSIBLE / "known_hosts").read_text().splitlines()
        if line.strip() and not line.startswith("#")
    ]
    assert {e[1] for e in entries if e[0] == host} >= {"ssh-ed25519"}


def test_ansible_reaches_the_server_through_the_bastion() -> None:
    """Port 22 is closed from outside; only the TU Delft bastion reaches it.

    The full name alone made ssh dial the server directly and time out (261203):
    the jump lived only in an operator's ssh config, under the short alias.
    """
    inventory = yaml.safe_load((_ANSIBLE / "inventory" / "production.yml").read_text())
    args = inventory["all"]["hosts"]["metaseed"].get("ansible_ssh_common_args", "")
    assert "-o ProxyJump=" in args
    assert "linux-bastion-ex.tudelft.nl" in args


def _tasks() -> list[dict]:
    tasks = _ANSIBLE / "roles" / "metaseed-hub" / "tasks" / "main.yml"
    return yaml.safe_load(tasks.read_text())


def test_no_task_pipes_a_download_into_a_shell() -> None:
    for task in _tasks():
        command = str(task.get("ansible.builtin.shell", ""))
        assert not re.search(r"curl[^|\n]*\|\s*(ba)?sh", command), task["name"]


def test_uv_is_a_pinned_release_with_a_checked_checksum() -> None:
    variables = yaml.safe_load((_ANSIBLE / "group_vars" / "all.yml").read_text())
    assert re.fullmatch(r"\d+\.\d+\.\d+", variables["uv_version"])
    assert all(re.fullmatch(r"[0-9a-f]{64}", s) for s in variables["uv_sha256"].values())
    download = next(t for t in _tasks() if t["name"] == "Download uv")["ansible.builtin.get_url"]
    assert "{{ uv_version }}" in download["url"]
    assert download["checksum"].startswith("sha256:{{ uv_sha256")


def test_every_workflow_action_is_pinned_to_a_commit() -> None:
    for workflow in _WORKFLOWS:
        for ref in re.findall(r"uses:\s*(\S+)", workflow.read_text()):
            if ref.startswith("./"):
                continue
            assert re.search(r"@[0-9a-f]{40}$", ref), f"{workflow.name}: {ref}"


def test_the_docs_are_built_from_the_lockfile() -> None:
    docs = (_REPO / ".github" / "workflows" / "docs.yml").read_text()
    assert "pip install" not in docs
    assert "uv run --frozen" in docs
