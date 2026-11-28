"""Comments on a release, and who is told about a release.

See docs/datasets/publishing.md, *Viewing a release* and *Notifications*.
"""

from __future__ import annotations

from sqlalchemy import select

from metaseed_hub.models import Notification, ThreadComment
from tests.release_helpers import (
    CROPXR,
    dataset_of,
    get_page,
    person,
    post_form,
    publish_release,
    set_title,
)


async def _told(session, user_id: str) -> list[Notification]:
    return list(
        (await session.execute(select(Notification).where(Notification.user_id == user_id)))
        .scalars()
        .all()
    )


class TestTheThread:
    async def test_a_reader_comments_and_the_author_is_told(self, session, app_db) -> None:
        owner = await person(session, [CROPXR])
        member = await person(session, [CROPXR])
        dataset = await dataset_of(session, owner)
        release = await publish_release(session, dataset, owner, audience_urn=CROPXR)

        posted = post_form(
            f"/hub/releases/{release.id}/comments", member.token, {"content": "Which sieve size?"}
        )

        assert posted.status_code == 200, posted.text
        assert "Which sieve size?" in posted.text
        assert (
            "Which sieve size?"
            in get_page(f"/hub/releases/{release.id}/comments", owner.token).text
        )
        told = [
            (n.kind, n.resource_kind, n.resource_id)
            for n in await _told(session, owner.id)
            if n.kind == "comment"
        ]
        assert told == [("comment", "release", release.id)]

    async def test_a_reply_tells_the_author_of_the_comment(self, session, app_db) -> None:
        owner = await person(session)
        reader = await person(session)
        dataset = await dataset_of(session, owner)
        release = await publish_release(session, dataset, owner)
        post_form(f"/hub/releases/{release.id}/comments", reader.token, {"content": "Question"})
        comment = (await session.execute(select(ThreadComment))).scalars().all()[-1]

        post_form(
            f"/hub/releases/{release.id}/comments",
            owner.token,
            {"content": "Answer", "parent_id": comment.id},
        )

        assert [n.kind for n in await _told(session, reader.id)] == ["reply"]

    async def test_someone_outside_the_audience_can_neither_read_nor_write(
        self, session, app_db
    ) -> None:
        owner = await person(session, [CROPXR])
        outsider = await person(session)
        dataset = await dataset_of(session, owner)
        release = await publish_release(session, dataset, owner, audience_urn=CROPXR)

        assert get_page(f"/hub/releases/{release.id}/comments", outsider.token).status_code == 404
        written = post_form(
            f"/hub/releases/{release.id}/comments", outsider.token, {"content": "x"}
        )
        assert written.status_code == 404

    async def test_each_release_has_its_own_thread(self, session, app_db) -> None:
        owner = await person(session)
        dataset = await dataset_of(session, owner)
        first = await publish_release(session, dataset, owner)
        await set_title(session, dataset, owner, "Sand cores")
        second = await publish_release(session, dataset, owner)

        post_form(f"/hub/releases/{first.id}/comments", owner.token, {"content": "On the first"})

        assert (
            "On the first" not in get_page(f"/hub/releases/{second.id}/comments", owner.token).text
        )

    async def test_a_withdrawn_release_has_no_thread(self, session, app_db) -> None:
        owner = await person(session)
        dataset = await dataset_of(session, owner)
        release = await publish_release(session, dataset, owner)
        post_form(f"/hub/releases/{release.id}/comments", owner.token, {"content": "Kept?"})
        post_form(f"/hub/releases/{release.id}/unpublish", owner.token, {"reason": "Wrong"})

        assert get_page(f"/hub/releases/{release.id}/comments", owner.token).status_code == 404
        assert "Kept?" not in get_page(f"/hub/releases/{release.id}", owner.token).text

    async def test_the_release_page_carries_the_thread(self, session, app_db) -> None:
        owner = await person(session)
        dataset = await dataset_of(session, owner)
        release = await publish_release(session, dataset, owner)

        html = get_page(f"/hub/releases/{release.id}", owner.token).text

        assert f'hx-get="/hub/releases/{release.id}/comments"' in html
        assert f'hx-post="/hub/releases/{release.id}/comments"' in html


class TestPublishingTellsTheCollaboration:
    async def test_members_are_told_with_a_link_to_the_release(self, session, app_db) -> None:
        owner = await person(session, [CROPXR])
        member = await person(session, [CROPXR])
        dataset = await dataset_of(session, owner)

        release = await publish_release(session, dataset, owner, audience_urn=CROPXR)

        [entry] = await _told(session, member.id)
        assert (entry.kind, entry.resource_kind, entry.resource_id) == (
            "published_to_collaboration",
            "release",
            release.id,
        )
        assert entry.resource_title == f"{dataset.name}, release 1"
        page = get_page("/hub/notifications", member.token).text
        assert f'href="/hub/releases/{release.id}"' in page

    async def test_publishing_to_everyone_tells_nobody(self, session, app_db) -> None:
        owner = await person(session)
        bystander = await person(session)
        dataset = await dataset_of(session, owner)

        await publish_release(session, dataset, owner)

        assert await _told(session, bystander.id) == []
