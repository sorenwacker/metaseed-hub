"""Spec builder helpers the hub adds to the library's.

Creating, cloning and writing a specification, listing the profiles to start
from and checking entity and field names are metaseed's
(``metaseed.specs.builder``, ``metaseed.specs.persistence``); the hub's copies
drifted (#398). What is here is the hub's own: the slug of a name, reading a
stored draft's YAML, and the name a specification is shown by.
"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING, Any

import yaml


def slugify_spec_name(name: str) -> str:
    """Convert a spec name to lowercase slug format.

    Converts CamelCase, spaces, and underscores to hyphens.
    Removes invalid characters.

    Args:
        name: The input name (e.g., "MySpec", "My Spec", "my_spec")

    Returns:
        Lowercase slug (e.g., "my-spec")
    """
    if not name:
        return ""
    # Insert hyphen before uppercase letters (for CamelCase)
    s = re.sub(r"([a-z])([A-Z])", r"\1-\2", name)
    # Replace spaces and underscores with hyphens
    s = re.sub(r"[\s_]+", "-", s)
    # Remove invalid characters (keep only alphanumeric and hyphens)
    s = re.sub(r"[^a-zA-Z0-9-]", "", s)
    # Collapse multiple hyphens
    s = re.sub(r"-+", "-", s)
    # Strip leading/trailing hyphens and lowercase
    return s.strip("-").lower()


if TYPE_CHECKING:
    from metaseed.specs.schema import ProfileSpec


def parse_spec_from_yaml(yaml_content: str) -> ProfileSpec:
    """Read a specification a person hands in, in the hub's format or as a LinkML schema.

    Read by metaseed's ``SpecBuilder.from_yaml``, the one reader of a handed-in
    specification, so a refused file names each problem by entity and field as
    metaseed's Spec Builder and Repair page do. A document that holds the
    specification under a ``spec`` key, as a Spec Builder state does, is read
    from that key.

    Args:
        yaml_content: YAML string containing spec definition.

    Returns:
        ProfileSpec object parsed from the YAML.

    Raises:
        ValueError: If the YAML is malformed or is not a specification; the
            message names each problem by entity and field.
    """
    from metaseed.specs.builder import SpecBuilder

    try:
        data = yaml.safe_load(yaml_content)
    except yaml.YAMLError:
        data = None  # SpecBuilder.from_yaml words the syntax error
    if isinstance(data, dict) and isinstance(data.get("spec"), dict):
        yaml_content = yaml.safe_dump(data["spec"], sort_keys=False, allow_unicode=True)
    return SpecBuilder.from_yaml(yaml_content).spec


def spec_label(record: Any) -> str:
    """Return the name to show for a specification or draft.

    A profile carries both a slug (``jerm``, ``acdc_metadata_architecture``) and
    a display name (``JERM``, ``ACDC Omics Metadata Architecture``). The slug is
    an identifier; showing it makes a specification look mis-titled, so the
    display name wins wherever one is set.

    A display name is copied from the template a draft was cloned from and is
    not rewritten when the author renames the draft, so it can be stale. That is
    a defect in the rename path rather than a reason to show the slug instead.

    Args:
        record: A ``Spec`` or ``SpecDraft`` (anything with ``name`` and
            ``spec_data``).

    Returns:
        The display name when the specification sets one, otherwise its name.
    """
    name = (getattr(record, "name", "") or "").strip()
    data = getattr(record, "spec_data", None) or {}
    display = ((data.get("spec") or {}).get("display_name") or "").strip()
    return display or name or "Untitled"
