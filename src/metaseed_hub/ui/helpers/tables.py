"""Entity form context and a record's tables under Related Entities.

The tables are metaseed's (``metaseed.web.tables``, metaseed ADR 013); the hub
passes the rows: a record's stored children, or the values held on the record
itself for a list of plain values and for a single entity, whose cells save
through the record.
"""

from typing import Any

from metaseed.session.state import AppState, TreeNode
from metaseed.web.tables import (
    field_notes,
    inline_table,
    stored_rows,
    table_columns,
    table_rows,
    values_table,
)

__all__ = ["build_entity_form_context", "record_tables"]


def build_entity_form_context(
    state: AppState,
    helper: Any,
    node_id: str | None = None,
    parent_id: str | None = None,
) -> dict[str, Any]:
    """Build form context for entity editing.

    Args:
        state: Application state containing nodes.
        helper: Entity helper from facade.
        node_id: ID of the entity being edited (None for new entities).
        parent_id: ID of the parent entity (for nested entities).

    Returns:
        Dictionary with form context including fields and values.
    """
    facade = state.get_or_create_facade()
    # The note a label shows on hover: the one a table heading shows.
    notes = field_notes(facade, helper.name)

    fields = []
    for field_name in helper.all_fields:
        info = helper.field_info(field_name)
        field_type = info.get("type", "string")
        is_nested = field_type in ("list", "entity") and info.get("items") is not None
        fields.append(
            {
                "name": field_name,
                "type": field_type,
                "required": info.get("required", False),
                "description": info.get("description", ""),
                "constraints": info.get("constraints"),
                "item_type": info.get("items"),
                "is_nested": is_nested,
                "is_single_entity": field_type == "entity" and info.get("items") is not None,
                # The ontologies an OLS lookup searches.
                "ontologies": info.get("ontologies"),
                "note": notes.get(field_name, ""),
                **_choices(info),
            }
        )

    # The fields naming the parent are filled from it, not asked: the columns
    # whose reference targets the parent's type, as its tables grey them out.
    inherited: set[str] = set()
    if parent_id and parent_id in state.nodes_by_id:
        parent_type = state.nodes_by_id[parent_id].entity_type
        inherited = set(table_columns(facade, helper.name, parent_type)["parent_id_fields"])

    simple = [f for f in fields if not f["is_nested"] and f["name"] not in inherited]
    nested_fields = [f for f in fields if f["is_nested"]]

    values: dict[str, object] = {}
    if node_id and node_id in state.nodes_by_id:
        node = state.nodes_by_id[node_id]
        if hasattr(node.instance, "model_dump"):
            values = node.instance.model_dump(exclude_none=True)

    inline_tables = (
        record_tables(state, node_id, [f["name"] for f in nested_fields]) if node_id else {}
    )

    return {
        "description": helper.description,
        "required_fields": [f for f in simple if f["required"]],
        "optional_fields": [f for f in simple if not f["required"]],
        "nested_fields": nested_fields,
        "inline_tables": inline_tables,
        "values": values,
    }


def _choices(info: dict[str, Any]) -> dict[str, list[str]]:
    """A field's allowed values and suggested values, from its ``field_info``.

    ``allowed_values`` is ``FieldSpec.allowed_values()``, the one list validation
    enforces, offered as a dropdown. ``suggestions`` are the field's ``options``,
    offered beside a text box that accepts any value (metaseed #776); a field
    with allowed values has no suggestions, since only those values are valid.
    """
    allowed = [str(value) for value in info.get("allowed_values") or []]
    suggestions = [] if allowed else [str(value) for value in info.get("options") or []]
    return {"allowed_values": allowed, "suggestions": suggestions}


def record_tables(
    state: AppState, node_id: str, field_names: list[str]
) -> dict[str, dict[str, Any]]:
    """The tables of a stored record's form, one per nested field named.

    Args:
        state: Application state containing nodes.
        node_id: The record whose form shows the tables.
        field_names: Its nested fields to show: lists of entities, single
            entities and lists of plain values.

    Returns:
        ``metaseed.web.tables.inline_table`` of each field, with the hub's rows.
    """
    node = state.nodes_by_id.get(node_id)
    if node is None:
        return {}
    facade = state.get_or_create_facade()
    held = (
        node.instance.model_dump(exclude_none=True) if hasattr(node.instance, "model_dump") else {}
    )
    return {name: _record_table(facade, node, held.get(name), name) for name in field_names}


def _record_table(facade: Any, node: TreeNode, held: Any, field_name: str) -> dict[str, Any]:
    """One field's table with the rows the hub stores for it.

    A list of plain values and a single entity are held on the record itself,
    and their cells save through it; a single entity's table always has its one
    row, so it can be filled in while empty. A list of entities is the record's
    stored children. Plain values held under a field of entities, as a record
    kept with values validation refuses can have them, are shown as values, so
    they can be read and corrected.
    """
    table: dict[str, Any] = inline_table(facade, node.entity_type, field_name, [])
    if table["error"]:
        return table
    if table["kind"] == "values":
        return {**table, "rows": table_rows(held if isinstance(held, list) else [])}
    if table["single"]:
        return {**table, "rows": table_rows([held if isinstance(held, dict) else {}])}
    rows = stored_rows(node, field_name, table["nested_entity_type"])
    if not rows and isinstance(held, list) and held and not isinstance(held[0], dict):
        values: dict[str, Any] = values_table(
            field_name, "string", table_rows([str(value) for value in held])
        )
        return values
    return {**table, "rows": rows}
