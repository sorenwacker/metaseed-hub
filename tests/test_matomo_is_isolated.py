"""Matomo, which serves the public tracker, reaches nothing of the hub's.

Matomo and MariaDB have a network of their own, Redis needs a password, the
MariaDB root password is Matomo's no longer, and nginx sets every forwarded
header Matomo trusts (docs/matomo.md, *Design*; security review 261202, C08).
"""

from __future__ import annotations

import re
from pathlib import Path

import yaml

_ROLE = Path(__file__).resolve().parent.parent / "ansible" / "roles" / "metaseed-hub"
_COMPOSE = yaml.safe_load((_ROLE / "files" / "docker-compose.yml").read_text())
_TASKS = yaml.safe_load((_ROLE / "tasks" / "main.yml").read_text())


def _networks(service: str) -> set[str]:
    return set(_COMPOSE["services"][service].get("networks") or ["default"])


def test_matomo_shares_no_network_with_the_hub_s_services() -> None:
    for matomo_side in ("matomo", "matomo-db"):
        for hub_side in ("postgres", "redis"):
            assert not _networks(matomo_side) & _networks(hub_side), (matomo_side, hub_side)
    assert _networks("matomo") & _networks("matomo-db"), "Matomo must still reach MariaDB"


def test_redis_requires_the_password_the_playbook_writes() -> None:
    command = " ".join(_COMPOSE["services"]["redis"]["command"])
    assert "--requirepass ${REDIS_PASSWORD:?" in command
    env = (_ROLE / "templates" / "env.j2").read_text()
    assert "REDIS_URL=redis://:{{ redis_password }}@" in env
    docker_env = (_ROLE / "templates" / "docker-env.j2").read_text()
    assert "REDIS_PASSWORD={{ redis_password }}" in docker_env


def test_mariadb_root_has_a_password_of_its_own() -> None:
    environment = _COMPOSE["services"]["matomo-db"]["environment"]
    assert environment["MARIADB_ROOT_PASSWORD"].startswith("${MATOMO_DB_ROOT_PASSWORD:?")
    assert environment["MARIADB_ROOT_PASSWORD"] != environment["MARIADB_PASSWORD"]
    names = [t["name"] for t in _TASKS]
    rotate = "Give the existing MariaDB root a password of its own"
    assert rotate in names
    assert names.index("Start database services") < names.index(rotate)


def _generated(name: str) -> dict:
    task = next(t for t in _TASKS if t["name"] == f"Generate the {name} if absent")
    assert "umask 077" in task["ansible.builtin.shell"]
    assert "creates" in task["args"]
    return task


def test_the_new_passwords_are_generated_on_the_host_before_compose_reads_them() -> None:
    names = [t["name"] for t in _TASKS]
    env_file = names.index("Create docker-compose environment file")
    for name in ("Redis password", "MariaDB root password"):
        task = _generated(name)
        assert names.index(task["name"]) < env_file
        assert {"containers", "config"} <= set(task["tags"])


def test_a_playbook_run_for_the_containers_applies_the_compose_file() -> None:
    task = next(t for t in _TASKS if t["name"] == "Start database services")
    assert "containers" in task["tags"]


def _matomo_locations() -> list[str]:
    nginx = (_ROLE / "templates" / "nginx.conf.j2").read_text()
    # To the location's own closing brace; the body holds {{ jinja }} braces.
    return re.findall(r"location = /matomo/\S+ \{\n(.*?)\n    \}", nginx, re.S)


def test_nginx_sets_every_header_matomo_trusts() -> None:
    config = (_ROLE / "templates" / "matomo-common.config.ini.php.j2").read_text()
    trusted = re.findall(r"^proxy_\w+_headers\[\] = HTTP_(\w+)", config, re.M)
    assert trusted, "the pattern no longer finds Matomo's trusted headers"
    locations = _matomo_locations()
    assert len(locations) == 2
    for block in locations:
        for header in trusted:
            name = header.replace("_", "-").title()
            assert re.search(rf"proxy_set_header {name} \$", block), (name, block)
        assert "$proxy_add_x_forwarded_for" not in block, "appends what the client sent"
