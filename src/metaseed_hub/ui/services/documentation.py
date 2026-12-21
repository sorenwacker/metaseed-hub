"""A specification's documentation as an HTTP download.

The file, its media type and its name are metaseed's
:func:`metaseed.specs.documentation.documentation_file`, the one the standalone
explorer, ``metaseed spec export`` and the ``spec_export`` MCP tool serve. The
hub adds the response, named through metaseed's ``attachment_headers`` since a
draft's name is the user's text, and a format metaseed does not write is not
found.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from fastapi import HTTPException, Response
from metaseed.specs.documentation import DOCUMENTATION_FORMATS, documentation_file
from metaseed.web.downloads import attachment_headers

if TYPE_CHECKING:
    from metaseed.specs.schema import ProfileSpec


def documentation_response(spec: ProfileSpec, format_type: str) -> Response:
    """The specification's documentation in ``format_type``, as an attachment.

    Args:
        spec: The specification.
        format_type: ``markdown``, ``csv`` or ``xlsx``.

    Returns:
        The download.

    Raises:
        HTTPException: 404 for any other format.
    """
    if format_type not in DOCUMENTATION_FORMATS:
        raise HTTPException(
            status_code=404,
            detail=f"No {format_type} documentation; "
            f"use one of {', '.join(DOCUMENTATION_FORMATS)}.",
        )
    file = documentation_file(spec, format_type)
    return Response(
        content=file.content,
        media_type=file.media_type,
        headers=attachment_headers(file.filename),
    )
