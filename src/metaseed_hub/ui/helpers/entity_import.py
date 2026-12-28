"""Turning parsed import payloads into entity nodes on an AppState.

Shared by the create-import and add-to-existing import routes so the grouping
and node-creation logic lives in one place.
"""

import logging
from typing import TYPE_CHECKING, Any

from metaseed.session.state import AppState

from metaseed_hub.ui.helpers.tree import add_entity_node

if TYPE_CHECKING:
    from metaseed import MetaseedClient

logger = logging.getLogger("metaseed_hub")


def group_entities_by_type(
    entities: list[dict[str, Any]], default_type: str
) -> dict[str, list[dict[str, Any]]]:
    """Group exported entity payloads by their ``_type`` marker.

    This is the shape ``MetaseedClient.serialize()`` produces (an ``entities``
    list where each payload carries ``_type``), so importing it round-trips an
    export.

    Args:
        entities: Entity payloads from an export file's ``entities`` list.
        default_type: Type for payloads without a ``_type`` marker; callers pass
            the profile's root entity type since an unmarked payload can only be
            placed at the root.

    Returns:
        Mapping of entity type to its payloads, in input order.
    """
    by_type: dict[str, list[dict[str, Any]]] = {}
    for entity in entities:
        by_type.setdefault(str(entity.get("_type", default_type)), []).append(entity)
    return by_type


def _containment_fields(client: "MetaseedClient", entity_type: str) -> set[str]:
    """The fields of ``entity_type`` that hold child entities.

    The export writes a column for each of these carrying a count, because the
    children themselves are their own sheets. Importing that number back would
    put a string where a list of children belongs — and the count is not even
    reliable: an Investigation with one Study exports ``studies`` as ``'0'``.
    The tree is rebuilt from the sheets, so the column has nothing to add.

    Args:
        client: The client holding the dataset, for the entity schemas.
        entity_type: The entity type whose fields to inspect.

    Returns:
        The containment field names, empty when the type is unknown.
    """
    return set(_containment(client, entity_type))


def _child_types(client: "MetaseedClient", entity_type: str) -> set[str]:
    """The entity types contained by ``entity_type`` through a list/entity field."""
    return set(_containment(client, entity_type).values())


def _containment(client: "MetaseedClient", entity_type: str) -> dict[str, str]:
    """Each list/entity field of ``entity_type`` holding a declared type, with that type."""
    schema = client.find_entity_schema(entity_type)
    if schema is None:
        return {}
    declared = set(client.list_entity_types())
    return {
        info.name: info.items
        for info in schema.fields
        if info.type in ("list", "entity") and info.items and info.items in declared
    }


def _containment_order(client: "MetaseedClient", root_entity: str) -> list[str]:
    """Entity types ordered so every type follows every type that contains it.

    A child's ``_parent`` is resolved against nodes created earlier in the pass,
    so a parent has to be processed first. Declaration order guaranteed that
    only for the root; a grandchild whose parent type was declared later was
    re-rooted.

    A breadth-first walk from the root fixed that case but not the general one:
    it orders by distance from the root, and a type reachable by two containment
    paths takes the shorter. ENA's ``File`` is contained by ``Run`` and by
    ``Analysis``, and arrived through ``Analysis`` one step before ``Run`` was
    processed, so every File belonging to a Run was created while no Run existed
    yet and was re-rooted — twelve of them in the shipped example.

    This is a topological sort instead: a type is emitted once every type
    containing it has been. A containment cycle would leave its members
    unemitted, so whatever the sort cannot place is appended in declaration
    order — a wrong order beats a dropped type, which would import as an unknown
    entity type.

    Args:
        client: The client listing the valid entity types.
        root_entity: The profile's root entity type, emitted first.

    Returns:
        Every declared entity type, exactly once.
    """
    entities = client.list_entity_types()
    parents: dict[str, set[str]] = {name: set() for name in entities}
    for parent in entities:
        for child in _child_types(client, parent):
            if child in parents and child != parent:
                parents[child].add(parent)

    order: list[str] = []
    placed: set[str] = set()
    # The root first, then whatever has become placeable, alphabetically so the
    # order is stable across runs rather than dependent on set iteration.
    remaining = set(entities)
    if root_entity in remaining:
        order.append(root_entity)
        placed.add(root_entity)
        remaining.discard(root_entity)

    while True:
        ready = sorted(name for name in remaining if parents[name] <= placed)
        if not ready:
            break
        for name in ready:
            order.append(name)
            placed.add(name)
        remaining -= set(ready)

    # A containment cycle (or a type only reachable through one) stays unplaced.
    order.extend(name for name in entities if name not in placed)
    return order


def _holding_node(
    client: "MetaseedClient", child_type: str, field: str | None, candidates: list[tuple[str, str]]
) -> str | None:
    """The record among ``candidates`` that holds ``child_type`` in ``field``.

    The loader in metaseed chooses the same way. Without a field, or when no
    candidate's type has it, the first record carrying the identifier is
    taken, as before.
    """
    if field:
        for node_id, entity_type in candidates:
            schema = client.find_entity_schema(entity_type)
            if schema is not None and schema.child_fields.get(field) == child_type:
                return node_id
    return candidates[0][0] if candidates else None


def add_entities_in_order(
    state: AppState,
    client: "MetaseedClient",
    entities_by_type: dict[str, list[dict[str, Any]]],
    root_entity: str,
) -> tuple[int, list[str]]:
    """Add parsed entities to ``state``, root entity type first.

    Metadata keys (``_type``, ``_node_id``) and empty values are dropped from
    each payload before the node is created. Entity types the profile does not
    declare are reported as errors rather than silently skipped.

    Args:
        state: Dataset state to add nodes to.
        client: The state's client, listing the valid entity types.
        entities_by_type: Parsed payloads grouped by entity type.
        root_entity: The profile's root entity type, processed first so children
            can attach to it.

    Returns:
        Tuple of (number of entities added, per-entity error messages).
    """
    imported = 0
    errors: list[str] = []
    entity_order = _containment_order(client, root_entity)

    for entity_type in sorted(set(entities_by_type) - set(entity_order)):
        count = len(entities_by_type[entity_type])
        errors.append(f"{entity_type}: not an entity type of this profile ({count} skipped)")

    # Identifier value -> the (node id, entity type) of every record carrying
    # it, so a child's ``_parent`` lands under its parent instead of every
    # import flattening the tree. Records of different types may share an
    # identifier; the row's ``_parent_field`` says which type holds it.
    nodes_by_identifier: dict[str, list[tuple[str, str]]] = {}

    for entity_type in entity_order:
        for entity_data in entities_by_type.get(entity_type, []):
            try:
                # The JSON path carries `_parent`; metaseed's workbook parser
                # names the same thing `_parent_unique_id`. Both are the
                # parent's identifier, so both are read.
                parent_key = str(
                    entity_data.get("_parent") or entity_data.get("_parent_unique_id") or ""
                ).strip()
                parent_field = entity_data.get("_parent_field") or None
                parent_node_id = _holding_node(
                    client, entity_type, parent_field, nodes_by_identifier.get(parent_key, [])
                )
                if parent_key and parent_node_id is None:
                    # The child still imports (losing it would be worse), but
                    # a _parent naming nothing must be said out loud: quietly
                    # re-rooting the child changed the tree's shape while the
                    # import reported success.
                    errors.append(
                        f"{entity_type}: _parent {parent_key!r} matches no "
                        "imported entity; the row was imported at the root"
                    )
                containment = _containment_fields(client, entity_type)
                clean_data = {
                    k: v
                    for k, v in entity_data.items()
                    if v is not None
                    and str(v).strip()
                    and not k.startswith("_")
                    and k not in containment
                }
                if clean_data:
                    node = add_entity_node(
                        state,
                        entity_type,
                        clean_data,
                        parent_id=parent_node_id,
                        parent_field=parent_field if parent_node_id else None,
                    )
                    imported += 1
                    # Only the declared identifier joins the parent map: any
                    # other value matching by coincidence would file some later
                    # child under the wrong parent.
                    schema = client.find_entity_schema(entity_type)
                    id_field = schema.identifier_field if schema else None
                    identifier = clean_data.get(id_field) if id_field else None
                    if isinstance(identifier, str) and identifier:
                        nodes_by_identifier.setdefault(identifier, []).append(
                            (node.id, entity_type)
                        )
            except Exception as e:
                # One bad payload must not abort the rest of the import.
                errors.append(f"{entity_type}: {e}")
    return imported, errors
