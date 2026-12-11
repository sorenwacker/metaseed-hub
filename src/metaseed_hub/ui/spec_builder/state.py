"""State management for the Spec Builder in Metaseed Hub.

Contains dataclasses for managing spec builder state including the working
specification, current editing context, and change tracking.
"""

from __future__ import annotations

import html
from dataclasses import dataclass
from typing import Any, Self

from fastapi import Request
from fastapi.responses import HTMLResponse
from metaseed.specs.schema import ProfileSpec
from pydantic import ValidationError


def spec_to_dict(spec: ProfileSpec) -> dict[str, Any]:
    """Convert a ProfileSpec to a JSON-serializable dict.

    Uses the Pydantic model's own serialization so every schema field is
    preserved (lossless), rather than hand-mapping a subset of fields.
    """
    result: dict[str, Any] = spec.model_dump(mode="json", exclude_none=True)
    return result


class StoredSpecError(Exception):
    """A stored specification that the installed metaseed refuses.

    A rule added to the specification format applies to every stored spec,
    including those saved before it existed. Letting the ``ValidationError``
    escape turned each such draft into a server error on the very page its
    author needed to fix it from (metaseed #540); this carries what is wrong,
    in the author's terms, so the page can show it and offer the repair.

    Attributes:
        problems: One line per error, naming the entity and field it is in.
        data: The stored payload, as found.
        repair_url: Where the draft is repaired, set when a draft row was read.
    """

    def __init__(self, error: ValidationError, data: dict[str, Any]) -> None:
        self.data = data
        self.problems = [_problem(e, data) for e in error.errors()]
        self.repair_url: str | None = None
        super().__init__("; ".join(self.problems))


def handle_stored_spec_error(request: Any, exc: Exception) -> HTMLResponse:
    """List why a stored specification is refused, and where to repair it.

    Registered app-wide, so every page that reads a refused draft (its checks,
    its settings, a dataset built on it) says the same thing instead of
    answering with a server error (metaseed #540).

    Args:
        request: Unused; the signature is Starlette's.
        exc: The raised :class:`StoredSpecError`.

    Returns:
        A 400 fragment listing the problems, with a link to the Repair page
        when a draft was read.
    """
    del request
    assert isinstance(exc, StoredSpecError)
    items = "".join(f"<li>{html.escape(p)}</li>" for p in exc.problems)
    repair = (
        f'<p><a class="btn btn-secondary" href="{html.escape(exc.repair_url)}">'
        "Repair the specification</a></p>"
        if exc.repair_url
        else "<p>A published specification is not changed in place: publish a "
        "corrected version.</p>"
    )
    return HTMLResponse(
        "<div class='notification notification-error'><strong>This specification "
        "no longer meets the rules of the specification format.</strong>"
        f"<ul>{items}</ul>{repair}</div>",
        status_code=400,
    )


class SpecNotSavedError(Exception):
    """A specification kept out of storage because it would not load again.

    Routes change a ``ProfileSpec`` in place, and Pydantic runs a model's
    validators when the model is built, not when an attribute is assigned. The
    field editor could therefore set a pattern on a ``list`` field without an
    item type and store a draft that every later read refused (metaseed #540).

    Attributes:
        problems: One line per broken rule, naming the entity and field.
    """

    def __init__(self, problems: list[str]) -> None:
        self.problems = problems
        super().__init__("Not saved: " + "; ".join(problems))


def checked_spec_data(state: SpecBuilderState) -> dict[str, Any]:
    """The stored form of ``state``, once it is known to load again.

    Every row that stores a specification takes its ``spec_data`` from here,
    so nothing is written that :func:`dict_to_spec` would refuse on the next
    read.

    Args:
        state: The state to store.

    Returns:
        ``state.to_dict()``.

    Raises:
        SpecNotSavedError: If the serialised spec breaks a rule of the
            specification format.
    """
    from metaseed_hub.ui.spec_builder.versioning import SpecVersionError

    data = state.to_dict()
    if data["spec"] is not None:
        try:
            dict_to_spec(data["spec"])
        except StoredSpecError as error:
            raise SpecNotSavedError(error.problems) from None
        except SpecVersionError as error:
            raise SpecNotSavedError([str(error)]) from None
    return data


def handle_spec_not_saved(request: Request, exc: Exception) -> HTMLResponse:
    """Say that a change was not saved, and which rules it breaks.

    Registered app-wide for the spec-builder routes that do not show the
    refusal in their own form. htmx swaps only a successful response, so an
    htmx request gets the notification in the page's notification area, as the
    refused draft deletion does; any other caller gets 422.

    Args:
        request: The request whose save was refused.
        exc: The raised :class:`SpecNotSavedError`.

    Returns:
        A notification listing the problems.
    """
    assert isinstance(exc, SpecNotSavedError)
    items = "".join(f"<li>{html.escape(p)}</li>" for p in exc.problems)
    content = (
        "<div class='notification notification-error'><strong>Not saved: the change "
        "breaks a rule of the specification format.</strong>"
        f"<ul>{items}</ul><p>The draft keeps what it held before.</p></div>"
    )
    if request.headers.get("HX-Request") == "true":
        return HTMLResponse(
            content,
            headers={"HX-Reswap": "beforeend", "HX-Retarget": "#notification-container"},
        )
    return HTMLResponse(content, status_code=422)


def _problem(error: Any, data: dict[str, Any]) -> str:
    """``Entity.field: message`` for one validation error of a stored spec."""
    loc = list(error.get("loc", ()))
    where = ".".join(str(p) for p in loc)
    if len(loc) >= 4 and loc[0] == "entities" and loc[2] == "fields":
        entity = (data.get("entities") or {}).get(loc[1]) or {}
        fields = entity.get("fields") or []
        index = loc[3]
        if isinstance(index, int) and index < len(fields):
            where = f"{loc[1]}.{fields[index].get('name', index)}"
    message = str(error.get("msg", "")).removeprefix("Value error, ")
    return f"{where}: {message}"


def dict_to_spec(data: dict[str, Any]) -> ProfileSpec:
    """Convert a stored dict back to a ProfileSpec.

    Uses Pydantic validation so the round-trip is lossless. Older drafts stored
    with a subset of fields still load because missing fields fall back to their
    schema defaults.

    Args:
        data: A serialized ``ProfileSpec``.

    Returns:
        The deserialized specification.

    Raises:
        SpecVersionError: If the payload's ``version`` is not ``MAJOR.MINOR``.
            Rows written before that rule existed would otherwise surface as a
            server error on the very page the author needs to fix them from.
            Every reader of stored spec data goes through here, so they all
            report it the same way.
        StoredSpecError: If the payload is unusable for any other reason.
    """
    from metaseed_hub.ui.spec_builder.versioning import SpecVersionError

    try:
        return ProfileSpec.model_validate(data)
    except ValidationError as error:
        problem = SpecVersionError.in_stored_spec(data)
        if problem is not None:
            raise problem from None
        raise StoredSpecError(error, data) from None


@dataclass
class SpecBuilderState:
    """Server-side state for the Spec Builder.

    Attributes:
        spec: The ProfileSpec being edited, or None if not started.
        editing_entity: Name of entity currently being edited, or None.
        editing_field_idx: Index of field being edited within current entity.
        editing_rule_idx: Index of validation rule being edited.
        template_source: Tuple of (profile, version) if cloned from template.
    """

    spec: ProfileSpec | None = None
    editing_entity: str | None = None
    editing_field_idx: int | None = None
    editing_rule_idx: int | None = None
    template_source: tuple[str, str] | None = None

    def reset_to_empty(self: Self, name: str, version: str) -> None:
        """Reset to an empty spec keyed to a draft, clearing editing pointers.

        The spec becomes a fresh empty ``ProfileSpec`` keeping the draft's
        name/version. The editing pointers MUST be cleared too, or the
        persisted state keeps referencing an entity/field that no longer
        exists.
        """
        self.spec = ProfileSpec(
            name=name,
            version=version,
            root_entity="",
            entities={},
            validation_rules=[],
        )
        self.editing_entity = None
        self.editing_field_idx = None
        self.editing_rule_idx = None

    def to_dict(self: Self) -> dict[str, Any]:
        """Serialize state to a dict for database storage."""
        return {
            "spec": spec_to_dict(self.spec) if self.spec else None,
            "editing_entity": self.editing_entity,
            "editing_field_idx": self.editing_field_idx,
            "editing_rule_idx": self.editing_rule_idx,
            "template_source": list(self.template_source) if self.template_source else None,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Self:
        """Load state from a dict (from database)."""
        spec = None
        if data.get("spec"):
            spec = dict_to_spec(data["spec"])
        template_source = None
        if data.get("template_source"):
            template_source = tuple(data["template_source"])
        return cls(
            spec=spec,
            editing_entity=data.get("editing_entity"),
            editing_field_idx=data.get("editing_field_idx"),
            editing_rule_idx=data.get("editing_rule_idx"),
            template_source=template_source,
        )
