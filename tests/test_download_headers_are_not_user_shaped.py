"""A dataset or specification name must not shape a download header (metaseed #863).

Routes built `Content-Disposition: attachment; filename="{name}"` from text
their owners typed. A quote closes the filename and lets the rest add
parameters, such as a `filename*` a browser prefers; a newline splits the
header. Every hub download names its file through metaseed's
``attachment_headers``, which keeps ASCII letters, digits, ``.``, ``_`` and ``-``.
"""

from __future__ import annotations

from pathlib import Path
from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient

from metaseed_hub.auth import TokenUser
from metaseed_hub.main import create_app
from metaseed_hub.ui.helpers.dataset_state import ensure_dataset_facade, save_dataset_state

_TOKEN = TokenUser(sub="kc-1", email="u@example.org", name="U", roles=[])
EVIL = "x\"; filename*=UTF-8''evil.html"
SRC = Path(__file__).resolve().parent.parent / "src" / "metaseed_hub"


async def _miappe_dataset(session):
    """An empty MIAPPE dataset, whose root carries the ``unique_id`` the file is named by."""
    from metaseed_hub.ui.dependencies import tenant_slug_for
    from tests.factories import make_dataset, make_tenant, make_user

    tenant = make_tenant(slug=tenant_slug_for(_TOKEN.sub))
    session.add(tenant)
    await session.flush()
    session.add(make_user(tenant=tenant, keycloak_id=_TOKEN.sub, email=_TOKEN.email))
    dataset = make_dataset(tenant=tenant, profile="miappe", version="1.2", name="test-headers")
    session.add(dataset)
    await session.commit()
    return dataset


async def test_a_root_identifier_cannot_add_a_header_parameter(app_db, session) -> None:
    dataset = await _miappe_dataset(session)
    state = await ensure_dataset_facade(dataset, session)
    state.add_node("Investigation", {"unique_id": EVIL, "title": "T"}, skip_validation=True)
    await save_dataset_state(session, dataset, state, _TOKEN)

    with patch(
        "metaseed_hub.ui.dependencies.get_current_user_from_cookie",
        AsyncMock(return_value=_TOKEN),
    ):
        response = TestClient(create_app()).get(f"/hub/datasets/{dataset.id}/export/yaml")

    disposition = response.headers["content-disposition"]
    assert "filename*" not in disposition
    assert disposition.count('"') == 2, disposition


def test_no_hub_route_writes_the_download_header_itself() -> None:
    offenders = [
        f"{path.relative_to(SRC)}:{number}"
        for path in sorted(SRC.rglob("*.py"))
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1)
        if "Content-Disposition" in line
    ]

    assert offenders == [], "use metaseed.web.downloads.attachment_headers: " + ", ".join(offenders)
