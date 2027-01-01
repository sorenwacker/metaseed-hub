"""Form processing utilities for Hub UI routes."""

from typing import TYPE_CHECKING, Any

from metaseed.forms import form_value
from starlette.datastructures import FormData

if TYPE_CHECKING:
    from metaseed import EntitySchema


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

        info = schema.field(field_name)
        values[field_name] = form_value(raw_str, info.type, info.items)

    # Remove None values
    return {k: v for k, v in values.items() if v is not None}
