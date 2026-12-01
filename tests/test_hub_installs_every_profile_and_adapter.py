"""The hub installs metaseed with every profile and adapter (261201).

From metaseed 0.78 the standard profiles and the ENA, PRIDE, MetaboLights and
BrAPI adapters are distributions of their own, installed only through
metaseed's extras (metaseed ADR 007). The hub offers all of them, so it names
``metaseed[all]``; naming fewer extras would leave a fresh install without
MIAPPE, ISA or the archive importers while the locked test suite stayed green.
"""

from __future__ import annotations

import tomllib
from pathlib import Path

PYPROJECT = Path(__file__).resolve().parents[1] / "pyproject.toml"


def test_the_hub_requires_metaseed_with_every_extra() -> None:
    dependencies = tomllib.loads(PYPROJECT.read_text(encoding="utf-8"))["project"]["dependencies"]

    metaseed = [d for d in dependencies if d.startswith("metaseed")]

    assert len(metaseed) == 1, metaseed
    assert metaseed[0].startswith("metaseed[all]"), metaseed[0]


def test_the_shared_profiles_and_importers_are_there() -> None:
    from metaseed import adapters
    from metaseed.specs.loader import SpecLoader

    profiles = set(SpecLoader().list_profiles())

    assert {"miappe", "isa", "ena", "pride", "metabolights"} <= profiles
    available = {i.key for i in adapters.all_adapters() if adapters.is_available(i)}
    assert {"ena", "pride", "metabolights", "brapi", "dcat", "seek"} <= available
