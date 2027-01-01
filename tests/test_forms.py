"""Tests for form processing utilities."""

from metaseed import EntitySchema, FieldInfo
from starlette.datastructures import FormData

from metaseed_hub.ui.forms import extract_entity_values


class TestExtractEntityValues:
    """Tests for extract_entity_values function."""

    def _schema(self, fields: list[dict]) -> EntitySchema:
        """An entity schema with the given fields, as the client returns one."""
        infos = tuple(
            FieldInfo(
                name=f["name"], type=f.get("type", "string"), required=False, items=f.get("items")
            )
            for f in fields
        )
        return EntitySchema(
            name="Thing",
            description="",
            ontology_term=None,
            fields=infos,
            required_fields=(),
            optional_fields=tuple(i.name for i in infos),
        )

    def test_extract_basic_string_field(self) -> None:
        """Basic string field extraction from form data."""
        helper = self._schema([{"name": "title", "type": "string"}])
        form_data = FormData([("title", "My Title")])

        result = extract_entity_values(form_data, helper)

        assert result == {"title": "My Title"}

    def test_extract_integer_field_converts_type(self) -> None:
        """Integer fields are converted from string to int."""
        helper = self._schema([{"name": "count", "type": "integer"}])
        form_data = FormData([("count", "42")])

        result = extract_entity_values(form_data, helper)

        assert result == {"count": 42}

    def test_extract_preserves_existing_simple_values(self) -> None:
        """Existing simple values are preserved when not in form data."""
        helper = self._schema(
            [
                {"name": "title", "type": "string"},
                {"name": "description", "type": "string"},
            ]
        )
        form_data = FormData([("title", "New Title")])
        existing = {"title": "Old Title", "description": "Existing description"}

        result = extract_entity_values(form_data, helper, existing)

        assert result["title"] == "New Title"  # Form value overrides
        assert result["description"] == "Existing description"  # Preserved

    def test_extract_preserves_nested_entity_values(self) -> None:
        """Nested entity fields are preserved from existing values.

        This is critical because nested entity fields (like principal_investigator)
        are edited via inline tables, not the main form. When the main form is
        saved, we must not lose the nested entity data.
        """
        helper = self._schema(
            [
                {"name": "title", "type": "string"},
                {"name": "principal_investigator", "type": "entity", "items": "Person"},
            ]
        )
        form_data = FormData([("title", "Updated Title")])
        existing = {
            "title": "Old Title",
            "principal_investigator": {"name": "Dr. Smith", "mbox": "smith@example.com"},
        }

        result = extract_entity_values(form_data, helper, existing)

        assert result["title"] == "Updated Title"
        # Nested entity must be preserved!
        assert result["principal_investigator"] == {
            "name": "Dr. Smith",
            "mbox": "smith@example.com",
        }

    def test_extract_preserves_nested_list_values(self) -> None:
        """Nested list fields are preserved from existing values.

        Similar to single entity fields, list fields (like studies under
        an investigation) are edited separately and must not be lost.
        """
        helper = self._schema(
            [
                {"name": "title", "type": "string"},
                {"name": "studies", "type": "list", "items": "Study"},
            ]
        )
        form_data = FormData([("title", "Updated Investigation")])
        existing = {
            "title": "Old Title",
            "studies": [{"unique_id": "S1"}, {"unique_id": "S2"}],
        }

        result = extract_entity_values(form_data, helper, existing)

        assert result["title"] == "Updated Investigation"
        # List must be preserved!
        assert result["studies"] == [{"unique_id": "S1"}, {"unique_id": "S2"}]

    def test_empty_string_clears_field(self) -> None:
        """Empty string in form data clears the field value."""
        helper = self._schema([{"name": "description", "type": "string"}])
        form_data = FormData([("description", "")])
        existing = {"description": "Old description"}

        result = extract_entity_values(form_data, helper, existing)

        assert "description" not in result  # None values are removed

    def test_empty_string_clears_a_field_ending_in_id(self) -> None:
        """A field is cleared whatever its name ends in (#397).

        The form kept any field ending in ``_id`` when it was submitted empty,
        to keep the reference to the parent. That column is not in the form
        (the fields that reference the parent are left out, by what they
        reference), so the rule only stopped a person clearing a field such as
        ``sample_id``.
        """
        helper = self._schema([{"name": "sample_id", "type": "string"}])
        form_data = FormData([("sample_id", "")])
        existing = {"sample_id": "S-001"}

        result = extract_entity_values(form_data, helper, existing)

        assert "sample_id" not in result

    def test_invalid_integer_keeps_string(self) -> None:
        """Invalid integer input keeps the original string."""
        helper = self._schema([{"name": "count", "type": "integer"}])
        form_data = FormData([("count", "not-a-number")])

        result = extract_entity_values(form_data, helper)

        assert result["count"] == "not-a-number"

    def test_none_values_removed_from_result(self) -> None:
        """None values are filtered out of the result dict."""
        helper = self._schema(
            [
                {"name": "title", "type": "string"},
                {"name": "description", "type": "string"},
            ]
        )
        form_data = FormData([("title", "Title"), ("description", "")])

        result = extract_entity_values(form_data, helper)

        assert "title" in result
        assert "description" not in result
