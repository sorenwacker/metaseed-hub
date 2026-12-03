"""The dashboard compares the pins with a record of the running images.

The web process has no Docker access, so the host's update script, which does,
records the running images on every run, and the dashboard reads that record
(the deployment's container-update documentation, *Checking for drift*).
"""

from __future__ import annotations

import json
import subprocess
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
import yaml

from metaseed_hub import container_drift
from metaseed_hub.container_drift import check_recorded, main, record_running

_NOW = datetime(2026, 12, 2, 4, 15, tzinfo=UTC)


def _compose(tmp_path: Path) -> Path:
    path = tmp_path / "docker-compose.yml"
    path.write_text(
        yaml.safe_dump(
            {
                "services": {
                    "postgres": {"image": "postgres:16.16", "container_name": "metaseed-postgres"}
                }
            }
        )
    )
    return path


def _no_docker(*args: object, **kwargs: object) -> None:
    raise AssertionError("the dashboard's check called Docker")


def test_a_recorded_matching_image_is_not_drift(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    record = tmp_path / "running-images.json"
    record_running(record, running=lambda: {"metaseed-postgres": "postgres:16.16"}, now=_NOW)
    monkeypatch.setattr(container_drift.subprocess, "run", _no_docker)

    report = check_recorded(_compose(tmp_path), record, now=_NOW + timedelta(hours=3))

    assert report.checked
    assert report.drifted == ()
    assert report.recorded_at == _NOW


def test_a_recorded_older_image_is_drift(tmp_path: Path) -> None:
    record = tmp_path / "running-images.json"
    record_running(record, running=lambda: {"metaseed-postgres": "postgres:16.15"}, now=_NOW)

    report = check_recorded(_compose(tmp_path), record, now=_NOW)

    assert [c.name for c in report.drifted] == ["metaseed-postgres"]


def test_a_missing_record_reports_not_checked(tmp_path: Path) -> None:
    report = check_recorded(_compose(tmp_path), tmp_path / "absent.json", now=_NOW)
    assert not report.checked


def test_an_unreadable_record_reports_not_checked(tmp_path: Path) -> None:
    record = tmp_path / "running-images.json"
    record.write_text("{not json")
    report = check_recorded(_compose(tmp_path), record, now=_NOW)
    assert not report.checked


def test_a_record_older_than_two_days_reports_not_checked(tmp_path: Path) -> None:
    """The timer that writes it has stopped; what it says is no longer the host."""
    record = tmp_path / "running-images.json"
    record_running(record, running=lambda: {"metaseed-postgres": "postgres:16.16"}, now=_NOW)

    report = check_recorded(_compose(tmp_path), record, now=_NOW + timedelta(days=2, minutes=1))

    assert not report.checked
    assert "older than two days" in report.summary


def test_the_record_is_readable_by_the_web_process(tmp_path: Path) -> None:
    record = tmp_path / "running-images.json"
    record_running(record, running=lambda: {}, now=_NOW)
    assert record.stat().st_mode & 0o004
    assert json.loads(record.read_text())["images"] == {}


def test_the_command_records_the_running_images(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        container_drift, "read_running", lambda: {"metaseed-postgres": "postgres:16.16"}
    )
    record = tmp_path / "running-images.json"

    assert main(["--record", str(record)]) == 0

    assert json.loads(record.read_text())["images"] == {"metaseed-postgres": "postgres:16.16"}


def test_the_command_fails_to_record_without_docker(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A failed read leaves the old record to age out rather than an empty one,
    which would show every container as not running."""

    def unreachable() -> dict[str, str]:
        raise subprocess.CalledProcessError(1, ["docker", "ps"])

    monkeypatch.setattr(container_drift, "read_running", unreachable)
    record = tmp_path / "running-images.json"

    assert main(["--record", str(record)]) == 1
    assert not record.exists()


def test_the_dashboard_reads_the_record() -> None:
    from metaseed_hub.ui.routes import admin

    assert admin.check_container_drift is check_recorded


def test_drift_is_visible_on_the_dashboard() -> None:
    """Pins in the deployment prove nothing about what is running; the comparison
    has to be reachable without shell access."""
    dashboard = (
        Path(__file__).resolve().parents[1]
        / "src"
        / "metaseed_hub"
        / "ui"
        / "templates"
        / "admin"
        / "dashboard.html"
    ).read_text()
    assert "container_drift" in dashboard, "drift is not visible on the admin dashboard"
