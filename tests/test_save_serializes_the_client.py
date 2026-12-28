"""The save path serializes the client, the source of truth (epic #53 step 2).

``save_dataset_state`` persists via ``serialize_tree``, which must delegate to
metaseed's ``MetaseedClient.serialize(format="tree")`` so the hub has exactly
one write format. That is only safe because every mutation flow writes through
the client; these tests pin both properties: serializer equality, and that a
row added by each UI flow (entity-list row, primitive-list row, nested child)
is present in the serialized output.
"""

from typing import Any

from metaseed import MetaseedClient
from metaseed.session.state import AppState

from metaseed_hub.ui.helpers.tree import (
    add_entity_node,
    create_nested_nodes,
    make_json_serializable,
    serialize_tree,
)


def _state_with_investigation() -> tuple[AppState, Any]:
    """AppState over a client holding one valid Investigation."""
    client = MetaseedClient("miappe", "1.2")
    inv = client.create_entity("Investigation", {"unique_id": "INV-1", "title": "T"})
    state = AppState()
    state.profile = "miappe"
    state.version = "1.2"
    state.client = client
    state.invalidate_cache()
    return state, inv


def _flat_nodes(tree: list[dict[str, Any]]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []

    def walk(nodes: list[dict[str, Any]]) -> None:
        for n in nodes:
            out.append(n)
            walk(n.get("children", []))

    walk(tree)
    return out


def test_serialize_tree_is_the_client_serializer() -> None:
    """The hub serializer's output IS the client serializer's output."""
    state, _ = _state_with_investigation()
    node = add_entity_node(state, "Study", {"unique_id": "STU-1", "title": "S"})
    create_nested_nodes(
        state,
        state.client,
        node,
        "Study",
        {"persons": [{"name": "P"}]},
    )

    expected = make_json_serializable(state.client.serialize(format="tree"))

    assert serialize_tree(state) == expected


def test_entity_list_row_survives_client_save() -> None:
    """An incomplete draft row added by the add-row flow is serialized."""
    state, inv = _state_with_investigation()

    # What _add_entity_list_row does: an incomplete draft child via the client.
    state.add_node("Study", {"unique_id": "STU-1"}, parent_id=inv.id, skip_validation=True)

    nodes = _flat_nodes(serialize_tree(state)["tree"])
    studies = [n for n in nodes if n["entity_type"] == "Study"]
    assert [s["data"].get("unique_id") for s in studies] == ["STU-1"]


def test_primitive_list_row_survives_client_save() -> None:
    """A primitive list value added by the add-row flow is serialized."""
    state, inv = _state_with_investigation()

    # What add_table_row does for primitive lists: rebuild the parent instance
    # with the extended list and write it back through the client.
    parent = state.nodes_by_id[inv.id]
    update_data = dict(parent.data)
    update_data["associated_publications"] = ["https://doi.org/10.1000/x"]
    state.update_node(inv.id, update_data, skip_validation=True)

    tree = serialize_tree(state)["tree"]
    assert tree[0]["data"]["associated_publications"] == ["https://doi.org/10.1000/x"]


def test_nested_child_survives_client_save() -> None:
    """A child created by create_nested_nodes (import/example flow) is serialized."""
    state, _ = _state_with_investigation()
    parent = state.entity_tree[0]

    create_nested_nodes(
        state,
        state.client,
        parent,
        "Investigation",
        {"studies": [{"unique_id": "STU-9", "title": "Nested"}]},
    )

    nodes = _flat_nodes(serialize_tree(state)["tree"])
    studies = [n for n in nodes if n["entity_type"] == "Study"]
    assert [s["data"].get("unique_id") for s in studies] == ["STU-9"]


def test_a_failed_nested_child_is_reported_not_swallowed() -> None:
    """create_nested_nodes logged a failed child and dropped it (and its whole
    subtree). It returns the failures now, so a caller can report what did not
    arrive, matching add_entities_in_order's contract."""
    from unittest.mock import patch

    import metaseed_hub.ui.helpers.tree as tree_mod

    state, _ = _state_with_investigation()
    node = add_entity_node(state, "Study", {"unique_id": "STU-1", "title": "S"})
    with patch.object(tree_mod, "add_entity_node", side_effect=RuntimeError("boom")):
        errors = create_nested_nodes(
            state, state.client, node, "Study", {"persons": [{"name": "P"}]}
        )
    assert errors, "a failed nested child must be reported"
    assert any("boom" in e for e in errors)
