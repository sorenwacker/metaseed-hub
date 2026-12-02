"""The internet-facing web process runs without Docker and without the checkout.

Membership of the ``docker`` group is root on the host, and the web process is
the one component that takes input from the internet. It runs under its own
account, outside ``docker``, reading but not owning the release it runs
(ansible/README.md, *Users and privileges*). These gates read the role, the
unit and the sudoers rule, because none of it is observable from a test run.
"""

from __future__ import annotations

import re
from pathlib import Path

import yaml

_ROLE = Path(__file__).resolve().parent.parent / "ansible" / "roles" / "metaseed-hub"
_TASKS = yaml.safe_load((_ROLE / "tasks" / "main.yml").read_text())
_VARS = yaml.safe_load(
    (Path(__file__).resolve().parent.parent / "ansible" / "group_vars" / "all.yml").read_text()
)
_UNIT = (_ROLE / "templates" / "metaseed-hub.service.j2").read_text()
_SCRIPTS = [
    (_ROLE / "templates" / name).read_text() for name in ("deploy.sh.j2", "update-containers.sh.j2")
]


def _unit_settings() -> dict[str, list[str]]:
    settings: dict[str, list[str]] = {}
    for line in _UNIT.splitlines():
        if "=" in line and not line.startswith(("#", "[")):
            key, value = line.split("=", 1)
            settings.setdefault(key.strip(), []).append(value.strip())
    return settings


def _task(name: str) -> dict:
    return next(t for t in _TASKS if t["name"] == name)


def test_the_web_process_runs_under_its_own_account() -> None:
    settings = _unit_settings()
    assert settings["User"] == ["{{ hub_user }}"]
    assert settings["Group"] == ["{{ hub_user }}"]
    assert _VARS["hub_user"] != _VARS["app_user"]


def test_only_the_app_account_joins_the_docker_group() -> None:
    joins = [
        t["ansible.builtin.user"]
        for t in _TASKS
        if "docker" in str(t.get("ansible.builtin.user", {}).get("groups", ""))
    ]
    assert [j["name"] for j in joins] == ["{{ app_user }}"]
    hub_account = _task("Create the web process's account")["ansible.builtin.user"]
    assert "groups" not in hub_account
    assert hub_account["shell"] == "/usr/sbin/nologin"


def test_the_web_process_does_not_own_the_checkout() -> None:
    """Owning /app would let it rewrite the code it runs."""
    for task in _TASKS:
        for module in ("ansible.builtin.file", "ansible.builtin.copy", "ansible.builtin.template"):
            owner = task.get(module, {}).get("owner")
            assert owner != "{{ hub_user }}" or not str(
                task[module].get("path") or task[module].get("dest")
            ).startswith("{{ app_dir }}"), task["name"]


def test_the_web_process_cannot_reach_docker_or_the_backups() -> None:
    hidden = " ".join(_unit_settings().get("InaccessiblePaths", []))
    assert "/run/docker.sock" in hidden
    assert "{{ backup_dir }}" in hidden


def test_the_web_process_is_sandboxed() -> None:
    settings = _unit_settings()
    for key, value in {
        "NoNewPrivileges": "yes",
        "ProtectSystem": "strict",
        "ProtectHome": "yes",
        "PrivateTmp": "yes",
        "CapabilityBoundingSet": "",
        "StateDirectory": "metaseed-hub",
    }.items():
        assert settings.get(key) == [value], f"{key}={value} missing from the hub unit"
    assert _VARS["hub_home"] == "/var/lib/metaseed-hub", "home must be the StateDirectory"


def test_the_playbook_checks_the_account_can_run_the_app_before_restarting_it() -> None:
    names = [t["name"] for t in _TASKS]
    check = _task("The web process's account can import the application")
    assert check["become_user"] == "{{ hub_user }}"
    assert "import uvicorn, metaseed_hub.main" in check["ansible.builtin.command"]
    assert names.index(check["name"]) < names.index("Install systemd service")


def _sudo_rules() -> list[str]:
    content = _task("Configure sudoers for deploy")["ansible.builtin.copy"]["content"]
    return [line for line in content.splitlines() if line.strip() and not line.startswith("#")]


def test_sudo_rules_name_exact_arguments() -> None:
    """A wildcard lets the caller add arguments, such as a pager that runs a shell."""
    for rule in _sudo_rules():
        assert "*" not in rule, rule
        assert "(root)" in rule, rule


def test_every_sudo_call_in_the_scripts_has_a_rule() -> None:
    allowed = {rule.split("NOPASSWD:", 1)[1].strip() for rule in _sudo_rules()}
    calls = {
        call.strip()
        for script in _SCRIPTS
        for call in re.findall(r"sudo (/bin/[^|&;\n]+?)\s*(?:2>&1|\||$)", script, re.M)
    }
    assert calls, "no sudo calls found; the pattern no longer matches the scripts"
    assert calls <= allowed, calls - allowed
