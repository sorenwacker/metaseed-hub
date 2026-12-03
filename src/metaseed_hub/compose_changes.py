"""Whether a compose file differs from the deployed one only in its image pins.

The daily container update takes the compose file from ``main`` and applies it
unattended. An image bump is what that path is for; anything else -- a network,
a port, a mount, a privilege, a new service -- can depend on settings only the
playbook writes, and a merge to ``main`` should not change what the host runs
beyond the versions. ``update-containers.sh`` asks this module first and
refuses on anything but 0 (the deployment's container-update documentation,
*Guards on the unattended update*).

Run it as ``python -m metaseed_hub.compose_changes DEPLOYED INCOMING``.
"""

from __future__ import annotations

import argparse
import copy
import logging
import sys
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import yaml

logger = logging.getLogger("metaseed_hub.compose_changes")


def _without_images(compose: Mapping[str, Any]) -> dict[str, Any]:
    """The compose document with every service's ``image`` removed."""
    stripped = copy.deepcopy(dict(compose))
    for spec in (stripped.get("services") or {}).values():
        if isinstance(spec, dict):
            spec.pop("image", None)
    return stripped


def only_images_changed(deployed: Mapping[str, Any], incoming: Mapping[str, Any]) -> bool:
    """Whether ``incoming`` differs from ``deployed`` in image values alone.

    Args:
        deployed: The compose document on the host.
        incoming: The compose document on ``main``.
    """
    return _without_images(deployed) == _without_images(incoming)


def _read(path: Path) -> Mapping[str, Any]:
    document = yaml.safe_load(path.read_text())
    if not isinstance(document, Mapping):
        raise ValueError(f"{path} holds no compose mapping")
    return document


def main(argv: list[str] | None = None) -> int:
    """Answer for the update script.

    Args:
        argv: ``DEPLOYED INCOMING``, or None to read the command line.

    Returns:
        0 when only image pins changed; 1 for any other change, or when either
        file cannot be read, so a failure to answer refuses the update.
    """
    parser = argparse.ArgumentParser(description="Did only the image pins change?")
    parser.add_argument("deployed", type=Path)
    parser.add_argument("incoming", type=Path)
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    try:
        if only_images_changed(_read(args.deployed), _read(args.incoming)):
            return 0
    except (OSError, ValueError, yaml.YAMLError) as exc:
        logger.error("Compose files not compared: %s", exc)
        return 1
    logger.error("The compose file changes more than image pins")
    return 1


if __name__ == "__main__":
    sys.exit(main())
