"""Read-only REST routes for a dataset's members, comments, versions and releases.

Mounted under ``/api/datasets`` beside the dataset routes. Each admits whoever
``GET /api/datasets/{id}`` admits and answers 404 for anyone else. There are no
write routes here by decision: sharing, publishing and commenting are done in
the web interface (tests/test_dataset_history_is_readable.py gates it).
"""

from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from metaseed_hub import dataset_history
from metaseed_hub.access import get_dataset_for_user
from metaseed_hub.api.datasets import _shared
from metaseed_hub.auth import TokenUser, get_current_user
from metaseed_hub.database import get_session

router = APIRouter()

Caller = Annotated[TokenUser, Depends(get_current_user)]
Session = Annotated[AsyncSession, Depends(get_session)]


async def _readable_id(dataset_id: str, session: AsyncSession, user: TokenUser) -> str:
    dataset = await _shared(get_dataset_for_user, dataset_id, session, user)
    return dataset.id


@router.get("/{dataset_id}/members")
async def list_members(dataset_id: str, user: Caller, session: Session) -> dict[str, Any]:
    """Who has access to a dataset: people with their role, and collaboration grants."""
    return await dataset_history.members(session, await _readable_id(dataset_id, session, user))


@router.get("/{dataset_id}/comments")
async def list_comments(dataset_id: str, user: Caller, session: Session) -> list[dict[str, Any]]:
    """A dataset's comments, oldest first."""
    return await dataset_history.comments(session, await _readable_id(dataset_id, session, user))


@router.get("/{dataset_id}/versions")
async def list_versions(dataset_id: str, user: Caller, session: Session) -> list[dict[str, Any]]:
    """A dataset's versions, newest first, without their contents."""
    return await dataset_history.versions(session, await _readable_id(dataset_id, session, user))


@router.get("/{dataset_id}/versions/{number}")
async def get_version(
    dataset_id: str, number: int, user: Caller, session: Session
) -> dict[str, Any]:
    """One version of a dataset, with its stored contents; 404 for an unknown number."""
    readable = await _readable_id(dataset_id, session, user)
    try:
        return await dataset_history.version(session, readable, number)
    except dataset_history.NoSuchVersionError as missing:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(missing)) from missing


@router.get("/{dataset_id}/releases")
async def list_releases(dataset_id: str, user: Caller, session: Session) -> list[dict[str, Any]]:
    """A dataset's releases, newest first, withdrawn ones included."""
    return await dataset_history.releases(session, await _readable_id(dataset_id, session, user))
