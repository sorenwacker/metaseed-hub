"""Import order follows containment, not entity-declaration order.

``add_entities_in_order`` resolves a child's ``_parent`` against nodes created
earlier in the same pass, so a parent type must be processed before its
children. It used ``[root] + list(client.entities)`` declaration order, which
guaranteed that only for the root: a grandchild whose parent type happened to be
declared later was re-rooted. ``_containment_order`` walks the containment graph
from the root instead.
"""

from __future__ import annotations

from types import SimpleNamespace

from metaseed_hub.ui.helpers.entity_import import _containment_order


def _schema(children: dict[str, str]) -> SimpleNamespace:
    """The part of an ``EntitySchema`` the order reads: its list fields."""
    return SimpleNamespace(
        fields=[SimpleNamespace(name=n, type="list", items=t) for n, t in children.items()]
    )


class _FakeClient:
    """A three-level hierarchy Study -> Sample -> Assay, declared child-first so
    declaration order would place a child before its parent."""

    def __init__(self) -> None:
        #: Deliberately not parent-first.
        self.entities = ["Assay", "Sample", "Study"]
        self.schemas = {
            "Study": _schema({"samples": "Sample"}),
            "Sample": _schema({"assays": "Assay"}),
            "Assay": _schema({}),
        }

    def list_entity_types(self) -> list[str]:
        return list(self.entities)

    def find_entity_schema(self, name: str) -> SimpleNamespace | None:
        return self.schemas.get(name)


def test_a_parent_type_is_ordered_before_the_types_it_contains() -> None:
    order = _containment_order(_FakeClient(), "Study")
    assert order.index("Study") < order.index("Sample") < order.index("Assay")


def test_every_type_is_present_even_when_unreachable_from_the_root() -> None:
    client = _FakeClient()
    client.schemas["Orphan"] = _schema({})
    client.entities = [*client.entities, "Orphan"]
    order = _containment_order(client, "Study")
    assert set(order) == {"Study", "Sample", "Assay", "Orphan"}
    assert order.index("Study") < order.index("Sample") < order.index("Assay")
