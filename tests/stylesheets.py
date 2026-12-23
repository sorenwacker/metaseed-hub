"""The hub's stylesheet as tests read it.

``hub.css`` holds only ``@import`` rules for its parts (#434), so a test that
read the file would find no rule, and a test that checks a rule is absent would
pass whatever the parts say. Tests read the rules here, joined in import order
by metaseed's ``stylesheet_text``; ``tests/test_stylesheets_are_read_whole.py``
fails on a test that opens a stylesheet file itself.
"""

from __future__ import annotations

from pathlib import Path

from metaseed.ui_assets import stylesheet_text

HUB_CSS = Path(__file__).resolve().parents[1] / "src/metaseed_hub/ui/static/css/hub.css"


def hub_css() -> str:
    """The hub's rules as a browser applies them, its parts joined in order."""
    return stylesheet_text(HUB_CSS)
