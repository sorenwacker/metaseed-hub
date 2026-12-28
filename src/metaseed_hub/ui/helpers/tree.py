"""Entity-tree construction and JSON (de)serialization for AppState."""

import copy
import logging
from datetime import date, datetime
from typing import TYPE_CHECKING, Any

from metaseed.session.state import AppState, TreeNode

if TYPE_CHECKING:
    from metaseed import MetaseedClient

logger = logging.getLogger("metaseed_hub")


def make_json_serializable(obj: Any) -> Any:
    """Recursively convert non-JSON-serializable objects to serializable types.

    Handles: date, datetime, Pydantic URLs (AnyUrl, HttpUrl), and other objects
    by converting them to strings.

    Use this before storing data in JSONB columns to avoid serialization errors.

    Args:
        obj: Any object that may contain non-serializable values.

    Returns:
        Object with all non-serializable types converted to JSON-compatible types.
    """
    # Handle None and basic JSON types first
    if obj is None or isinstance(obj, bool | int | float | str):
        return obj
    # Handle datetime before date (datetime is subclass of date)
    if isinstance(obj, datetime):
        return obj.isoformat()
    if isinstance(obj, date):
        return obj.isoformat()
    # Handle collections
    if isinstance(obj, dict):
        return {k: make_json_serializable(v) for k, v in obj.items()}
    if isinstance(obj, list | tuple):
        return [make_json_serializable(item) for item in obj]
    # Handle Pydantic URL types and any other object with string representation
    # This catches AnyUrl, HttpUrl, and similar Pydantic types
    return str(obj)


def record_values(node: TreeNode) -> dict[str, Any]:
    """A node's stored values, as a copy the caller may change.

    ``TreeNode.data`` is read-only and its lists belong to the snapshot, so a
    route that edits values in place before writing them back starts here.

    Args:
        node: The record.

    Returns:
        Its values, without the fields left unset.
    """
    return copy.deepcopy(dict(node.data))


def add_entity_node(
    state: AppState,
    entity_type: str,
    data: dict[str, Any],
    parent_id: str | None = None,
    parent_field: str | None = None,
) -> TreeNode:
    """Add an entity node through the client without validation.

    Writes the (possibly incomplete) draft to the client via ``state.add_node``
    with ``skip_validation`` -- so the entity lands in the source of truth rather
    than only the TreeNode snapshot -- and ``add_node`` rebuilds the snapshot.
    ``skip_validation`` allows saving entities with missing required fields; a
    value its field accepts is still stored as its type (metaseed #851).

    Args:
        state: AppState to add the node to.
        entity_type: Type of entity (e.g., "Investigation", "Study").
        data: Field values for the entity.
        parent_id: Optional parent node ID for hierarchy.
        parent_field: The field of the parent that holds the entity, when known.

    Returns:
        Created TreeNode.
    """
    return state.add_node(
        entity_type,
        data,
        parent_id=parent_id,
        skip_validation=True,
        parent_field=parent_field,
    )


def update_entity_node(
    state: AppState,
    node_id: str,
    data: dict[str, Any],
) -> TreeNode | None:
    """Replace an entity node's values through the client without validation.

    The counterpart of :func:`add_entity_node`: the values are stored as given,
    even where the profile would reject them, and validation reports them later.
    Validating here raised on a value the user had just typed -- or on one the
    entity already held -- so the edit ended in a 500 and was lost.

    Args:
        state: AppState holding the node.
        node_id: ID of the node to update.
        data: The entity's complete field values after the edit.

    Returns:
        The updated TreeNode, or None if the node does not exist.
    """
    return state.update_node(node_id, data, skip_validation=True)


class CacheDesyncError(RuntimeError):
    """The TreeNode cache holds nodes that are missing from the client.

    A client-based save would silently drop such nodes (the #54 data-loss
    incident). No production flow creates cache-only nodes anymore; if one
    reappears, serialization must fail loudly instead of losing the data.
    """


def serialize_tree(state: AppState) -> dict[str, Any]:
    """Serialize the dataset to a JSON-compatible ``{profile, version, tree}`` dict.

    Delegates to metaseed's ``MetaseedClient.serialize(format="tree")`` on the
    state's client — the source of truth for entities — so the hub writes one
    format through one serializer (the same one EntityService uses). Every
    mutation flow writes through the client, which is what makes this safe;
    the cache-consistency check below guards that invariant.

    Args:
        state: AppState whose client holds the entities to serialize.

    Returns:
        Dictionary that can be stored as JSONB in the database.

    Raises:
        CacheDesyncError: If the TreeNode cache holds nodes the client does
            not, meaning a client-based save would silently drop them.
    """
    serialized: dict[str, Any] = make_json_serializable(
        state.get_or_create_client().serialize(format="tree")
    )

    serialized_ids: set[str] = set()

    def collect_ids(nodes: list[dict[str, Any]]) -> None:
        for node in nodes:
            serialized_ids.add(node["id"])
            collect_ids(node.get("children", []))

    collect_ids(serialized["tree"])
    stray_ids = set(state.nodes_by_id) - serialized_ids
    if stray_ids:
        raise CacheDesyncError(
            f"Refusing to save: {len(stray_ids)} cached node(s) are not in the "
            f"client and would be lost: {sorted(stray_ids)[:5]}"
        )
    return serialized


def create_nested_nodes(
    state: AppState,
    client: "MetaseedClient",
    parent_node: TreeNode,
    entity_type: str,
    data: dict[str, Any],
) -> list[str]:
    """Recursively create child TreeNodes for nested entity data.

    This function processes nested fields (like studies, protocols, samples)
    in entity data and creates corresponding TreeNode children.

    A child that cannot be created — and the whole subtree beneath it, since the
    recursion into it never runs — is collected as an error message rather than
    dropped with only a log line, mirroring ``add_entities_in_order``'s
    ``list[str]`` contract so the callers can report what did not arrive.

    Args:
        state: AppState to add nodes to.
        client: The client holding the dataset, for the entity schemas.
        parent_node: Parent TreeNode to attach children to.
        entity_type: Type name of the parent entity.
        data: Raw dict data containing nested entity fields.

    Returns:
        Per-child error messages; empty when every nested node was created.
    """
    errors: list[str] = []
    schema = client.find_entity_schema(entity_type)
    if schema is None:
        logger.warning(f"No entity type {entity_type}")
        return errors

    for field_name in schema.nested_fields:
        field_data = data.get(field_name)
        if not field_data:
            continue

        field_info = schema.field(field_name)
        field_type = field_info.type
        nested_type = field_info.items

        # Only process entity types (uppercase names), skip primitives
        if not nested_type or not nested_type[0].isupper():
            continue

        # Skip single entity fields (type: entity) - their data stays in parent instance
        # Only create child nodes for list fields (type: list)
        if field_type == "entity":
            continue

        items = field_data if isinstance(field_data, list) else [field_data]

        if client.find_entity_schema(nested_type) is None:
            logger.warning(f"No entity type {nested_type} for {entity_type}.{field_name}")
            continue

        for item_data in items:
            # Handle Pydantic models by converting to dict
            if hasattr(item_data, "model_dump"):
                item_data = item_data.model_dump(exclude_none=True)
            # Skip non-dict items (primitives like strings)
            elif not isinstance(item_data, dict):
                continue

            try:
                child_node = add_entity_node(
                    state, nested_type, item_data, parent_id=parent_node.id
                )

                # Recursively process this child's nested fields
                errors.extend(
                    create_nested_nodes(state, client, child_node, nested_type, item_data)
                )

            except Exception as e:
                logger.error(f"Failed to create {nested_type}: {e}")
                errors.append(f"{nested_type}: {e}")

    return errors


def get_tree_data_from_nodes(state: AppState) -> list[dict[str, Any]]:
    """Get tree data from actual TreeNode children, not instance data.

    Unlike AppState.get_tree_data() which extracts nested items from
    instance.model_dump(), this function uses the actual TreeNode.children
    hierarchy that we build with create_nested_nodes().

    Args:
        state: AppState with populated entity_tree and nodes_by_id.

    Returns:
        List of tree item dicts with proper IDs that exist in nodes_by_id.
    """

    def node_to_dict(node: TreeNode) -> dict[str, Any]:
        """Convert TreeNode to dict including actual children."""
        result = {
            "id": node.id,
            "entity_type": node.entity_type,
            "label": node.label,
            "parent_id": node.parent_id,
            "has_children": bool(node.children),
            "children": [node_to_dict(c) for c in node.children],
            "is_nested": False,  # All TreeNodes have real IDs
        }
        return result

    return [node_to_dict(n) for n in state.entity_tree]


def count_entities_by_type(tree: list[dict[str, Any]]) -> dict[str, int]:
    """Count the entities in a serialized tree, keyed by entity type.

    Walks ``children`` recursively, so nested entities count as well as roots.
    Serves the version diff and the home page cards from one definition.

    Args:
        tree: A dataset's ``data["tree"]``: root nodes with nested ``children``.

    Returns:
        ``{entity_type: count}`` in order of first appearance.
    """
    counts: dict[str, int] = {}
    for node in tree:
        entity_type = node.get("entity_type", "Unknown")
        counts[entity_type] = counts.get(entity_type, 0) + 1
        for child_type, child_count in count_entities_by_type(node.get("children", [])).items():
            counts[child_type] = counts.get(child_type, 0) + child_count
    return counts
