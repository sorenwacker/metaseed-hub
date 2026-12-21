"""Exports through metaseed's integration adapters, for datasets and releases alike.

Formats are declared in metaseed's adapter registry; a new exporter appears in
both places by declaring itself upstream, not by editing a route.
"""

from __future__ import annotations

import zipfile
from io import BytesIO
from pathlib import PurePosixPath
from typing import Any

from fastapi import HTTPException, Request
from fastapi.responses import StreamingResponse
from metaseed.web.downloads import attachment_headers

from metaseed_hub.features import feature_of_action, granted


def not_granted(feature: str | None) -> str:
    """What to tell a person who has not switched a feature on."""
    return (
        f"The {feature or 'requested'} integration is off; "
        "switch it on under Integrations on your profile page."
    )


def adapter_export_options(profile: str, features: set[str]) -> list[dict[str, str]]:
    """[{key, label}] adapter exports offered for a profile, from the registry,
    kept to those whose feature the person has switched on.

    The registry says what exists; the groups say who may use it. (A hub table
    of grants sat here once and hid every export, because nothing wrote to
    it; the groups are SRAM's, and their admins write them.)
    """
    from metaseed import adapters

    return [
        {"key": action.key, "label": action.label}
        for action in adapters.actions_for_profile(profile, kind="export")
        if feature_of_action(action.key) in features
    ]


def export_action(request: Request, fmt: str) -> Any:
    """The export action ``fmt`` names, once the person has its feature switched on.

    Checked before anything is loaded, so a hand-typed format costs nothing.

    Raises:
        HTTPException: 404 for an unknown format, 403 for a feature that is off.
    """
    from metaseed import adapters

    action = adapters.find_action(fmt)
    # An adapter the hub has no integration for (DCAT) is not offered at all.
    if action is None or action.kind != "export" or feature_of_action(fmt) is None:
        raise HTTPException(status_code=404, detail=f"Unknown export format: {fmt}")
    if feature_of_action(fmt) not in granted(request):
        raise HTTPException(status_code=403, detail=not_granted(feature_of_action(fmt)))
    return action


def require_offered(action: Any, fmt: str, profile: str) -> None:
    """Refuse an export the profile does not offer.

    The same predicate renders the buttons, so a hand-typed format cannot run
    an exporter against a profile it was never meant for.

    Raises:
        HTTPException: 404.
    """
    from metaseed import adapters

    if action not in adapters.actions_for_profile(profile, kind="export"):
        raise HTTPException(
            status_code=404,
            detail=f"{fmt} export is not available for the {profile} profile.",
        )


def adapter_zip(action: Any, fmt: str, client: Any, stem: str) -> StreamingResponse:
    """Run the export over ``client`` and answer with a zip of its files.

    Raises:
        HTTPException: 400 or 500 when the export cannot run or yields nothing.
    """
    try:
        export_fn = action.resolve()
    except ModuleNotFoundError as exc:  # optional extra not installed
        raise HTTPException(
            status_code=400,
            detail=f"{fmt} export requires the matching metaseed extra.",
        ) from exc
    except (ImportError, AttributeError) as exc:
        raise HTTPException(status_code=500, detail=f"{fmt} export is misconfigured.") from exc

    try:
        files: dict[str, str] = export_fn(client)
    except Exception as exc:  # a plugin failure degrades to an error, not a 500 stack
        raise HTTPException(status_code=500, detail=f"{fmt} export failed: {exc}") from exc

    if not files:
        raise HTTPException(
            status_code=400,
            detail=f"Nothing to export for {fmt}: the dataset is empty or does "
            f"not match this format's expected structure.",
        )

    buffer = BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, content in files.items():
            # Never let an exporter-supplied name escape the archive root.
            archive.writestr(PurePosixPath(name).name, content)
    buffer.seek(0)
    return StreamingResponse(
        buffer,
        media_type="application/zip",
        headers=attachment_headers(f"{stem}-{fmt}.zip"),
    )
