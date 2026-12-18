"""The hub's single import boundary to metaseed's web package, ``metaseed.ui``.

The hub uses metaseed through its public API and the names metaseed declares
for an integrator (``metaseed.integration_surface.DECLARED``). Of the web
package it needs only the asset directories packaged with metaseed's
standalone interface, which the hub mounts and adds to its template loader:

- ``METASEED_STATIC_DIR``: metaseed's browser scripts and styles.
- ``METASEED_TEMPLATES_DIR``: the templates the hub renders beside its own.

``tests/test_metaseed_coupling.py`` fails if any other module under
``src/metaseed_hub`` imports ``metaseed.ui``.
"""

from pathlib import Path

import metaseed.ui

_METASEED_UI_DIR = Path(metaseed.ui.__file__).parent

METASEED_STATIC_DIR = _METASEED_UI_DIR / "static"
METASEED_TEMPLATES_DIR = _METASEED_UI_DIR / "templates"

__all__ = ["METASEED_STATIC_DIR", "METASEED_TEMPLATES_DIR"]
