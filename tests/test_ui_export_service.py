"""Tests for the hub-local graph and Excel export services.

These replaced ``metaseed.ui.services.graph``/``metaseed.ui.services.export``
(#53 step 4); they are built on the public ``MetaseedClient``/``ProfileFacade``
API and must produce the same shapes the templates and download route consume.
"""

from datetime import UTC, datetime

from metaseed import MetaseedClient
from openpyxl import load_workbook

from metaseed_hub.ui.services.export import export_to_bytes, generate_filename
from metaseed_hub.ui.services.graph import build_graph


def _facade_with_tree():
    """A miappe facade holding Investigation -> Study."""
    client = MetaseedClient("miappe", "1.1")
    inv = client.create_entity(
        "Investigation", {"unique_id": "inv-1", "title": "Trial"}, skip_validation=True
    )
    client.create_entity(
        "Study",
        {"unique_id": "st-1", "title": "Field study", "investigation_id": "inv-1"},
        parent_id=inv.id,
        skip_validation=True,
    )
    return client.facade


def test_build_graph_has_nodes_edges_and_full_entity_type_legend() -> None:
    facade = _facade_with_tree()

    graph = build_graph(facade)

    assert len(graph["nodes"]) == 2
    assert len(graph["edges"]) == 1
    # The legend lists every type the profile defines, not only instantiated ones.
    assert graph["entity_types"] == facade.entities
    assert "Person" in graph["entity_types"]


def test_export_creates_sheet_per_entity_type_with_rows() -> None:
    facade = _facade_with_tree()

    workbook = load_workbook(export_to_bytes(facade))

    assert set(facade.entities) <= set(workbook.sheetnames)
    inv_sheet = workbook["Investigation"]
    header = [cell.value for cell in inv_sheet[1]]
    # The root is held by nothing, so its sheet has no Belongs to column.
    assert header == list(facade.require_helper("Investigation").all_fields)
    row = dict(zip(header, [cell.value for cell in inv_sheet[2]], strict=True))
    assert row["unique_id"] == "inv-1"
    assert row["title"] == "Trial"
    study_sheet = workbook["Study"]
    study_header = [cell.value for cell in study_sheet[1]]
    study_row = dict(zip(study_header, [cell.value for cell in study_sheet[2]], strict=True))
    assert study_row["unique_id"] == "st-1"
    # A held type's sheet places each row by the record that holds it: the bare
    # identifier, a join key, with the holder's type in a column of its own
    # (metaseed 0.78, #487).
    assert study_row["Belongs to"] == "inv-1"
    assert study_row.get("Belongs to type") in ("Investigation", None)


def test_a_heading_note_says_what_a_valid_value_is() -> None:
    # The note is metaseed's (0.53.0); the hub's part is to run a version that
    # writes it, so a person filling in a downloaded sheet sees the pattern and
    # the rules before import rather than in the validation report after it.
    workbook = load_workbook(export_to_bytes(_facade_with_tree()))

    headings = {cell.value: cell for cell in workbook["Study"][1]}
    note = headings["start_date"].comment.text.splitlines()

    # metaseed 0.68 states the requirement and the type on lines of their own.
    assert "Optional" in note
    assert "Format: Date and time" in note
    assert any(line.startswith("Pattern: ") for line in note)
    assert any(line.startswith("Rules: ") for line in note)


def test_export_includes_entities_embedded_in_nested_list_fields() -> None:
    client = MetaseedClient("miappe", "1.1")
    client.create_entity(
        "Investigation",
        {
            "unique_id": "inv-2",
            "title": "Nested",
            "contacts": [{"name": "Ada Lovelace", "email": "ada@example.org"}],
        },
        skip_validation=True,
    )

    workbook = load_workbook(export_to_bytes(client.facade))

    person_sheet = workbook["Person"]
    header = [cell.value for cell in person_sheet[1]]
    row = dict(zip(header, [cell.value for cell in person_sheet[2]], strict=True))
    assert row["name"] == "Ada Lovelace"


def test_export_neutralizes_formula_injection() -> None:
    client = MetaseedClient("miappe", "1.1")
    client.create_entity(
        "Investigation",
        {"unique_id": "inv-3", "title": '=HYPERLINK("http://evil")'},
        skip_validation=True,
    )

    workbook = load_workbook(export_to_bytes(client.facade))

    sheet = workbook["Investigation"]
    header = [cell.value for cell in sheet[1]]
    row = dict(zip(header, [cell.value for cell in sheet[2]], strict=True))
    assert row["title"] == '\'=HYPERLINK("http://evil")'


def test_generate_filename_uses_date_profile_version_and_root_id() -> None:
    facade = _facade_with_tree()

    filename = generate_filename(facade)

    # UTC, as the implementation stamps it: local "today" is a different date
    # for a few hours around midnight, which is exactly when this flaked.
    date_str = datetime.now(UTC).strftime("%y%m%d")
    assert filename == f"{date_str}-miappe-1-1-inv-1.xlsx"


def test_generate_filename_without_entities_falls_back_to_export() -> None:
    facade = MetaseedClient("miappe", "1.1").facade

    filename = generate_filename(facade)

    assert filename.endswith("-export.xlsx")


class TestEveryCellIsText:
    """Excel reinterprets what it recognises: gene names become dates,
    identifiers lose leading zeros. A metadata value must survive the round
    trip byte for byte, so every data cell is text."""

    def test_data_cells_are_text_formatted_strings(self) -> None:
        from metaseed_hub.ui.services.export import build_workbook

        facade = _facade_with_tree()
        wb = build_workbook(facade)
        ws = wb["Investigation"]
        cells = [c for row in ws.iter_rows(min_row=2) for c in row]
        assert cells, "no data rows were written"
        assert all(c.number_format == "@" for c in cells)
        assert all(isinstance(c.value, str) for c in cells if c.value not in (None, ""))
