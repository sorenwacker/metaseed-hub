"""The backup runs every PostgreSQL program in the database container.

A PostgreSQL client on the host follows Ubuntu's release schedule, not the
pinned image's, and the scan of 261130 reported its 16.15 against the host
after the container was already on 16.16. The deployment repository checks
that the host carries no PostgreSQL packages.
"""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Any

import pytest

from metaseed_hub import backup

ROOT = Path(__file__).resolve().parents[1]


class _Run:
    """Stands in for subprocess.run, recording each call."""

    def __init__(self, listing_ok: bool = True) -> None:
        self.calls: list[tuple[list[str], dict[str, Any]]] = []
        self.listing_ok = listing_ok

    def __call__(self, argv: list[str], **kwargs: Any) -> subprocess.CompletedProcess[bytes]:
        self.calls.append((argv, kwargs))
        if "pg_dump" in argv:
            kwargs["stdout"].write(b"PGDMP-archive")
            return subprocess.CompletedProcess(argv, 0, stderr=b"")
        if self.listing_ok:
            return subprocess.CompletedProcess(argv, 0, stdout=b"; Archive\n", stderr=b"")
        return subprocess.CompletedProcess(argv, 1, stdout=b"", stderr=b"not an archive")


def test_the_dump_is_checked_inside_the_container(tmp_path: Path, monkeypatch) -> None:
    run = _Run()
    monkeypatch.setattr(backup.subprocess, "run", run)

    dump = backup.take_dump(tmp_path, container="metaseed-postgres", database="db", user="u")

    for argv, _kwargs in run.calls:
        assert argv[:2] == ["docker", "exec"], f"{argv[0]} ran on the host"
    listing_argv, listing_kwargs = run.calls[1]
    assert listing_argv == ["docker", "exec", "-i", "metaseed-postgres", "pg_restore", "--list"]
    assert listing_kwargs["stdin"].name.endswith(".dump.partial")
    assert dump.read_bytes() == b"PGDMP-archive"


def test_an_unreadable_dump_is_not_kept(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(backup.subprocess, "run", _Run(listing_ok=False))

    with pytest.raises(RuntimeError, match="not readable"):
        backup.take_dump(tmp_path, container="metaseed-postgres", database="db", user="u")
    assert list(tmp_path.iterdir()) == []
