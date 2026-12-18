"""A specification's documentation as a download (hub #402).

The file is metaseed's ``documentation_file``; the hub adds only the HTTP
response, so these check what the hub decides: the header and the refusal of a
format metaseed does not write.
"""

from __future__ import annotations

import pytest
from fastapi import HTTPException
from metaseed.specs.documentation import documentation_file
from metaseed.specs.loader import SpecLoader

from metaseed_hub.ui.services.documentation import documentation_response


@pytest.mark.parametrize("fmt", ["markdown", "csv", "xlsx"])
def test_the_download_is_metaseeds_file(fmt: str) -> None:
    spec = SpecLoader().load_profile("1.2", "miappe")
    file = documentation_file(spec, fmt)

    response = documentation_response(spec, fmt)

    assert response.body == file.content
    assert response.media_type == file.media_type
    assert response.headers["content-disposition"] == f'attachment; filename="{file.filename}"'


def test_a_quote_in_a_drafts_name_does_not_reach_the_header() -> None:
    spec = SpecLoader().load_profile("1.2", "miappe").model_copy(update={"name": 'my "draft"'})

    response = documentation_response(spec, "markdown")

    assert response.headers["content-disposition"] == 'attachment; filename="mydraft-1.2.md"'


def test_an_unknown_format_is_not_found() -> None:
    spec = SpecLoader().load_profile("1.2", "miappe")

    with pytest.raises(HTTPException, match="pdf") as refused:
        documentation_response(spec, "pdf")
    assert refused.value.status_code == 404
