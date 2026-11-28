"""Field-level differences between two stored dataset trees.

Shared by a dataset's version history and a release's changes since the
release before it, so the two describe a change the same way.
"""

from __future__ import annotations

from typing import Any


def flatten_tree(tree: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """Flatten tree into dict keyed by node ID with full data."""
    result: dict[str, dict[str, Any]] = {}
    for node in tree:
        node_id = node.get("id", "")
        if node_id:
            result[node_id] = {
                "entity_type": node.get("entity_type", "Unknown"),
                "label": node.get("label", ""),
                "data": node.get("data", {}),
            }
        if "children" in node:
            result.update(flatten_tree(node["children"]))
    return result


def detailed_diff(old_data: dict[str, Any], new_data: dict[str, Any]) -> list[dict[str, Any]]:
    """Calculate detailed field-level diff between two dataset states.

    Returns list of changes with entity info and field diffs.
    """
    old_nodes = flatten_tree(old_data.get("tree", []))
    new_nodes = flatten_tree(new_data.get("tree", []))

    all_ids = set(old_nodes.keys()) | set(new_nodes.keys())
    changes: list[dict[str, Any]] = []

    for node_id in all_ids:
        old_node = old_nodes.get(node_id)
        new_node = new_nodes.get(node_id)

        if old_node and not new_node:
            # Entity removed
            changes.append(
                {
                    "type": "removed",
                    "entity_type": old_node["entity_type"],
                    "label": old_node["label"],
                    "fields": [],
                }
            )
        elif new_node and not old_node:
            # Entity added
            field_changes = []
            for key, val in new_node["data"].items():
                if val is not None and str(val).strip():
                    field_changes.append(
                        {
                            "field": key,
                            "old": None,
                            "new": val,
                        }
                    )
            changes.append(
                {
                    "type": "added",
                    "entity_type": new_node["entity_type"],
                    "label": new_node["label"],
                    "fields": field_changes,
                }
            )
        elif old_node and new_node:
            # Check for field changes
            old_fields = old_node["data"]
            new_fields = new_node["data"]
            all_keys = set(old_fields.keys()) | set(new_fields.keys())

            field_changes = []
            for key in all_keys:
                old_val = old_fields.get(key)
                new_val = new_fields.get(key)
                if old_val != new_val:
                    field_changes.append(
                        {
                            "field": key,
                            "old": old_val,
                            "new": new_val,
                        }
                    )

            if field_changes:
                changes.append(
                    {
                        "type": "modified",
                        "entity_type": new_node["entity_type"],
                        "label": new_node["label"],
                        "fields": field_changes,
                    }
                )

    return changes
