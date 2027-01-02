"""The graph and workbook the hub serves are metaseed's, over a client.

The hub kept its own ``build_graph``, ``export_to_bytes`` and
``generate_filename`` until #397; it now calls ``MetaseedClient.to_graph`` and
``metaseed.workbook.export.workbook_bytes``. These tests pin what the hub's
templates and download routes rely on from them. The download's name is
checked at the routes, in ``tests/test_yaml_export.py``.
"""

from io import BytesIO

from metaseed import MetaseedClient
from metaseed.workbook.export import build_workbook_from_client, workbook_bytes
from openpyxl import load_workbook


def _client_with_tree():
    """A miappe client holding Investigation -> Study."""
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
    return client


def test_the_graph_has_nodes_edges_and_full_entity_type_legend() -> None:
    client = _client_with_tree()

    graph = client.to_graph()

    assert len(graph["nodes"]) == 2
    # One containment edge; a dashed reference edge may draw the parent link too.
    assert len([e for e in graph["edges"] if not e.get("dashes")]) == 1
    # The legend lists every type the profile defines, not only instantiated ones.
    assert graph["entity_types"] == client.list_entity_types()
    assert "Person" in graph["entity_types"]


def test_export_creates_sheet_per_entity_type_with_rows() -> None:
    client = _client_with_tree()

    workbook = load_workbook(BytesIO(workbook_bytes(client)))

    assert set(client.list_entity_types()) <= set(workbook.sheetnames)
    inv_sheet = workbook["Investigation"]
    header = [cell.value for cell in inv_sheet[1]]
    # The root is held by nothing, so its sheet has no Belongs to column. It
    # holds records, so from metaseed 0.99 a Record key column follows its
    # fields, which rows under a holder without an identifier name it by (#922).
    assert [h for h in header if h != "Record key"] == list(
        client.get_entity_schema("Investigation").all_field_names
    )
    assert "Belongs to" not in header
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
    workbook = load_workbook(BytesIO(workbook_bytes(_client_with_tree())))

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

    workbook = load_workbook(BytesIO(workbook_bytes(client)))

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

    workbook = load_workbook(BytesIO(workbook_bytes(client)))

    sheet = workbook["Investigation"]
    header = [cell.value for cell in sheet[1]]
    row = dict(zip(header, [cell.value for cell in sheet[2]], strict=True))
    assert row["title"] == '\'=HYPERLINK("http://evil")'


class TestEveryCellIsText:
    """Excel reinterprets what it recognises: gene names become dates,
    identifiers lose leading zeros. A metadata value must survive the round
    trip byte for byte, so every data cell is text."""

    def test_data_cells_are_text_formatted_strings(self) -> None:
        client = _client_with_tree()
        wb = build_workbook_from_client(client)
        ws = wb["Investigation"]
        cells = [c for row in ws.iter_rows(min_row=2) for c in row]
        assert cells, "no data rows were written"
        assert all(c.number_format == "@" for c in cells)
        assert all(isinstance(c.value, str) for c in cells if c.value not in (None, ""))
