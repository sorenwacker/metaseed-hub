"""What the inline-table routes decide about a row, apart from routing.

Whether a request addresses a real item, the list a new plain value is added
to, and the values a new row is created with. A row's HTML is the template's,
``partials/record_table_row.html``.
"""

import uuid
from typing import Any

from metaseed.session.state import TreeNode


def _addresses_an_item(values: object, idx: int) -> bool:
    """Whether `idx` names an existing item of `values`.

    Python's negative indexing makes `idx < len(values)` true for every
    negative number, so a request naming -1 would edit the last item instead
    of being refused. An index past the end addresses nothing either.

    Args:
        values: The stored field value, which need not be a list.
        idx: The index taken from the request path.

    Returns:
        True when `values` is a list and `idx` names one of its items.
    """
    return isinstance(values, list) and 0 <= idx < len(values)


def _handle_primitive_list_row(
    parent_node: TreeNode,
    field_name: str,
) -> tuple[int, list[Any]]:
    """Handle adding a new row to a primitive list.

    Args:
        parent_node: Parent TreeNode containing the list.
        field_name: Name of the list field.

    Returns:
        Tuple of (row_idx, updated_list).
    """
    # Get current list from parent instance
    current_list: list[Any] = []
    if hasattr(parent_node.instance, "model_dump"):
        parent_data = parent_node.instance.model_dump(exclude_none=True)
        current_list = parent_data.get(field_name, []) or []

    # Add new empty value
    row_idx = len(current_list)
    current_list.append("")

    return row_idx, current_list


def _get_default_values(nested_helper: Any) -> dict[str, str]:
    """The values a new row is created with: a fresh identifier, when one is required.

    The row needs an identity to be addressable. Nothing else is invented: a
    fabricated placeholder ("New Title", 0, False) was stored as a value the
    user never entered. The row's columns naming its parent are filled by the
    route, with ``metaseed.web.tables.parent_reference_values``.

    Args:
        nested_helper: Helper for the new row's entity type.

    Returns:
        The identifier field and a new identifier, or nothing.
    """
    identifier = nested_helper.identifier_field
    if identifier and identifier in nested_helper.required_fields:
        return {identifier: str(uuid.uuid4())[:8]}
    return {}
