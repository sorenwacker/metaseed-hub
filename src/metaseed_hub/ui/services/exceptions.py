"""Custom exceptions for entity service operations.

These exceptions provide user-friendly error messages for common failure scenarios
when working with entities and their client.
"""

import html
from typing import Any

from fastapi.responses import HTMLResponse


class EntityServiceError(Exception):
    """Base exception with user-friendly message.

    All entity service errors inherit from this class. Each error carries both
    a technical message (for logging) and a user-friendly message (for display).

    Args:
        message: Technical error message for logging.
        user_message: User-friendly message for display. Defaults to message if not provided.
    """

    def __init__(self, message: str, user_message: str | None = None):
        super().__init__(message)
        self.message = message
        self.user_message = user_message or message


class ClientLoadError(EntityServiceError):
    """The dataset's ``MetaseedClient`` is not loaded.

    Raised when the service is asked about an entity type before
    ``ensure_state`` has loaded the client.
    """

    pass


class DatasetDataLoadError(EntityServiceError):
    """Stored dataset entity data could not be deserialized.

    Raised when the dataset's stored tree data cannot be loaded into the
    client. Load failures must never be treated as an empty dataset: a
    subsequent save would overwrite the stored entity tree.

    Args:
        message: Technical error message for logging.
        user_message: What the dataset's reader is told.
        repair_url: The Repair page of the draft that keeps it from loading,
            when that is the cause (metaseed #540).
    """

    def __init__(
        self, message: str, user_message: str | None = None, repair_url: str | None = None
    ) -> None:
        super().__init__(message, user_message)
        self.repair_url = repair_url


def handle_dataset_data_load_error(request: Any, exc: Exception) -> HTMLResponse:
    """Say why a dataset cannot be opened, with the repair when there is one.

    Registered app-wide: the dataset tree and its buttons answered a refused
    draft with a server error, saying nothing of the cause (metaseed #540).

    Args:
        request: Unused; the signature is Starlette's.
        exc: The raised :class:`DatasetDataLoadError`.

    Returns:
        A 409 fragment with the reason and, when a draft is the cause, a link
        to its Repair page.
    """
    del request
    assert isinstance(exc, DatasetDataLoadError)
    repair = (
        f' <a class="btn btn-secondary" href="{html.escape(exc.repair_url)}">'
        "Repair the specification</a>"
        if exc.repair_url
        else ""
    )
    return HTMLResponse(
        f"<div class='notification notification-error'>{html.escape(exc.user_message)}"
        f"{repair}</div>",
        status_code=409,
    )


class EntityTypeNotFoundError(EntityServiceError):
    """Entity type not found in the dataset's profile.

    Raised when trying to access an entity type that doesn't exist
    in the current profile's schema.
    """

    pass
