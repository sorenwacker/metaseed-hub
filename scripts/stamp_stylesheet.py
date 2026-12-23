"""Write each hub.css part's content hash into its import in hub.css.

Run after editing a part (``make stylesheet``; the pre-commit hook of the same
name runs it). The function is metaseed's, which splits its own style.css the
same way (docs/developer/architecture.md). Exits 1 when it changed
``hub.css``, so a commit stops for the file to be added.
"""

from __future__ import annotations

from pathlib import Path

from metaseed.ui_assets import stamp_stylesheet

HUB_CSS = Path(__file__).resolve().parents[1] / "src/metaseed_hub/ui/static/css/hub.css"


def main() -> None:
    """Stamp the hashes and report whether ``hub.css`` changed."""
    if stamp_stylesheet(HUB_CSS):
        print(f"{HUB_CSS}: part hashes updated, add it to the commit")
        raise SystemExit(1)


if __name__ == "__main__":
    main()
