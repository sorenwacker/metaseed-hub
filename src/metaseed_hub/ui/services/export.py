"""The dataset as the YAML file the New Dataset import reads back.

Everything else a download needs is metaseed's: the workbook is
``metaseed.workbook.export.workbook_bytes`` (or ``build_workbook_from_client``
where the hub adds a sheet), and the file name is
``MetaseedClient.export_filename``, which names the root by its identifier
field. The hub kept copies of the three until #397.
"""

from __future__ import annotations

import yaml
from metaseed import MetaseedClient

__all__ = ["export_to_yaml"]


def export_to_yaml(client: MetaseedClient) -> str:
    """The dataset as a YAML document: profile, version and a flat entity list.

    The document is what ``MetaseedClient.serialize`` returns, which is the
    form the New Dataset screen's file import rebuilds a dataset from, so an
    exported file reads back in as the same entities and tree.

    Args:
        client: The client holding the dataset's entities.

    Returns:
        The YAML text, keys in the order the profile declares them.
    """
    document = client.serialize()
    return yaml.safe_dump(document, sort_keys=False, allow_unicode=True)
