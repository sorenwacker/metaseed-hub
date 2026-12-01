"""Every declared dependency is bounded below its next major version (261201).

An open minimum such as ``httpx>=0.28.0`` lets a fresh install resolve the next
major release the day it appears, while the lockfile keeps the test suite on the
old one, so CI stays green on a build that no longer installs. The bound covers
the runtime dependencies, the extras and the dependency groups alike.
"""

from __future__ import annotations

import re
import tomllib
from pathlib import Path

#: What caps a requirement from above: `<`, an exact pin, or a compatible release.
_UPPER_BOUND = re.compile(r"(<|==|~=)")


def _requirements() -> list[str]:
    config = tomllib.loads(
        (Path(__file__).resolve().parents[1] / "pyproject.toml").read_text(encoding="utf-8")
    )
    project = config["project"]
    found = list(project.get("dependencies", []))
    for requirements in project.get("optional-dependencies", {}).values():
        found += requirements
    for requirements in config.get("dependency-groups", {}).values():
        found += [r for r in requirements if isinstance(r, str)]
    return found


def test_every_requirement_is_bounded_below_the_next_major() -> None:
    requirements = _requirements()
    assert requirements, "no requirements read from pyproject.toml"

    unbounded = [r for r in requirements if not _UPPER_BOUND.search(r.split(";")[0])]

    assert unbounded == []
