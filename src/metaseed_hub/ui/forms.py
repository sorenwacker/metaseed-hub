"""Form processing utilities for Hub UI routes."""

from typing import TYPE_CHECKING, Any

from starlette.datastructures import FormData

if TYPE_CHECKING:
    from metaseed import EntitySchema


def parse_form_field(value: str, field_type: str) -> Any:
    """Convert form string value to appropriate Python type.

    Args:
        value: Raw string value from form.
        field_type: Type name from schema (string, integer, float, boolean).

    Returns:
        Converted value of appropriate type.

    Raises:
        ValueError: If conversion fails.
    """
    if not value:
        return None

    if field_type == "integer":
        return int(value)
    elif field_type == "float":
        return float(value)
    elif field_type == "boolean":
        return value.lower() in ("true", "1", "yes", "on")
    else:
        # string, date, datetime, uri, etc. stay as strings
        return value


def extract_entity_values(
    form_data: FormData,
    schema: "EntitySchema",
    existing_values: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Extract and type-convert form values for an entity.

    Args:
        form_data: FastAPI form data from request.
        schema: The entity type's schema, from the client.
        existing_values: Optional dict of existing values for update.

    Returns:
        Dictionary of field names to typed values.
    """
    values: dict[str, Any] = {}

    # Start with existing values if provided (for updates)
    # This preserves both simple fields and nested fields (list/entity types)
    # because nested fields are edited separately via inline table routes
    if existing_values:
        for field_name in schema.all_field_names:
            if field_name in existing_values:
                values[field_name] = existing_values[field_name]

    # Override with form values
    for field_name in schema.all_field_names:
        raw_value = form_data.get(field_name)
        if raw_value is None:
            continue

        raw_str = str(raw_value)

        if raw_str == "":
            # An empty value clears the field. The fields naming the parent are
            # not in the form, so they are kept from the existing values.
            values[field_name] = None
            continue

        field_type = schema.field(field_name).type

        try:
            values[field_name] = parse_form_field(raw_str, field_type)
        except ValueError:
            # Keep original string if conversion fails
            values[field_name] = raw_str

    # Remove None values
    return {k: v for k, v in values.items() if v is not None}
