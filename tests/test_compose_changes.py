"""The unattended update applies a compose change only when it changes image pins.

Anything else on ``main`` waits for the operator's playbook run
(docs/container-updates.md, *Guards on the unattended update*).
"""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from metaseed_hub.compose_changes import main, only_images_changed

_DEPLOYED = {
    "services": {
        "postgres": {"image": "postgres:16.16", "ports": ["127.0.0.1:5432:5432"]},
        "redis": {"image": "redis:7.4.12-alpine"},
    },
    "volumes": {"postgres_data": None},
}


def _with(change) -> dict:
    import copy

    compose = copy.deepcopy(_DEPLOYED)
    change(compose)
    return compose


def test_a_new_image_pin_is_applied() -> None:
    def bump(c: dict) -> None:
        c["services"]["postgres"]["image"] = "postgres:16.17"

    assert only_images_changed(_DEPLOYED, _with(bump))


@pytest.mark.parametrize(
    "change",
    [
        lambda c: c["services"]["postgres"].update(privileged=True),
        lambda c: c["services"]["redis"].update(volumes=["/:/host"]),
        lambda c: c["services"]["postgres"].update(ports=["0.0.0.0:5432:5432"]),  # noqa: S104
        lambda c: c["services"].update(extra={"image": "alpine:3.21"}),
        lambda c: c["services"].pop("redis"),
        lambda c: c.update(networks={"hub": {}}),
    ],
    ids=["privileged", "host mount", "public port", "new service", "removed service", "network"],
)
def test_any_other_change_is_refused(change) -> None:
    assert not only_images_changed(_DEPLOYED, _with(change))


def _files(tmp_path: Path, deployed: dict, incoming: dict) -> list[str]:
    live, staged = tmp_path / "live.yml", tmp_path / "staged.yml"
    live.write_text(yaml.safe_dump(deployed))
    staged.write_text(yaml.safe_dump(incoming))
    return [str(live), str(staged)]


def test_the_command_accepts_an_image_change(tmp_path: Path) -> None:
    def bump(c: dict) -> None:
        c["services"]["redis"]["image"] = "redis:7.4.13-alpine"

    assert main(_files(tmp_path, _DEPLOYED, _with(bump))) == 0


def test_the_command_refuses_another_change(tmp_path: Path) -> None:
    def escalate(c: dict) -> None:
        c["services"]["redis"]["privileged"] = True

    assert main(_files(tmp_path, _DEPLOYED, _with(escalate))) == 1


def test_the_command_refuses_what_it_cannot_read(tmp_path: Path) -> None:
    staged = tmp_path / "staged.yml"
    staged.write_text("services: [not, a, mapping")
    assert main([str(tmp_path / "absent.yml"), str(staged)]) == 1


def test_the_update_script_asks_before_it_applies() -> None:
    script = (
        Path(__file__).resolve().parent.parent
        / "ansible/roles/metaseed-hub/templates/update-containers.sh.j2"
    ).read_text()
    check = script.index("-m metaseed_hub.compose_changes")
    assert check < script.index('mv "$STAGED_COMPOSE" "$LIVE_COMPOSE"')
    assert check < script.index("pull 2>&1")
