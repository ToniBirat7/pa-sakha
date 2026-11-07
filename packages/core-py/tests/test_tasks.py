"""Tasks (report 52 section 4): rows for the work the brain does beside the conversation, and
a task's reply counted only for the message it names."""

from datetime import UTC, datetime
from uuid import UUID, uuid7

import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from pa_sakha_core import chat
from pa_sakha_core.chat import MessageContent, keep_said, reply_to, said_text
from pa_sakha_core.db.accounts import create_account
from pa_sakha_core.db.keyring import Keyring
from pa_sakha_core.db.models import Task
from pa_sakha_core.db.session import user_session
from pa_sakha_core.tasks import (
    MOST_QUEUED,
    TITLE_CHARS,
    TooManyTasksError,
    finish,
    list_tasks,
    mark,
    open_task,
    task_of,
    title_of,
    waiting,
)

Sessions = async_sessionmaker[AsyncSession]
NOW = datetime(2026, 11, 7, 14, 0, tzinfo=UTC)


async def test_a_task_is_opened_sealed_listed_and_finished_with_its_reply(
    sessions: Sessions, keyring: Keyring
) -> None:
    user = await create_account(sessions, keyring)
    message = await keep_said(sessions, keyring, user, "Bholi 7 baje samjhai deu.", now=NOW)
    async with user_session(sessions, user) as db:
        task = await open_task(
            db, keyring, user, kind="turn", source="talk", title="Bholi 7 baje samjhai deu.",
            tainted=False, turn_id=message, now=NOW,
        )  # fmt: skip
        assert await waiting(db, user) == 1
        await mark(db, user, task, "running", workflow_id=f"turn-{message}")
        row = await db.get(Task, task)
        assert row is not None and row.status == "running" and row.workflow_id == f"turn-{message}"
        assert b"Bholi" not in row.content  # sealed
        reply = await chat._store(  # pyright: ignore[reportPrivateUsage]
            db, keyring, user, "assistant", MessageContent(text="Reminder set."),
            at=NOW, kind="chat:task", turn_id=message,
        )  # fmt: skip
        await finish(db, keyring, user, task, "done", reply_id=reply, say="Reminder set.", now=NOW)
        listed = await list_tasks(db, keyring, user)
        assert await waiting(db, user) == 0
    assert [(t.status, t.title, t.say, t.reply_id, t.turn_id) for t in listed] == [
        ("done", "Bholi 7 baje samjhai deu.", "Reminder set.", reply, message)
    ]
    assert listed[0].finished_at == NOW
    said = await said_text(sessions, keyring, user, message)
    assert said is not None and said.text == "Bholi 7 baje samjhai deu."


async def test_at_most_five_tasks_wait_and_a_list_since_one_keeps_the_unfinished(
    sessions: Sessions, keyring: Keyring
) -> None:
    user = await create_account(sessions, keyring)
    opened: list[UUID] = []
    async with user_session(sessions, user) as db:
        for i in range(MOST_QUEUED):
            task = await open_task(
                db, keyring, user, kind="turn", source="chat", title=f"task {i}",
                tainted=False, turn_id=uuid7(),
            )  # fmt: skip
            opened.append(task)
        with pytest.raises(TooManyTasksError):
            await open_task(
                db, keyring, user, kind="turn", source="chat", title="one more",
                tainted=False, turn_id=uuid7(),
            )  # fmt: skip
        # A running one opened past the limit is listed, never queued.
        running = await open_task(
            db, keyring, user, kind="turn", source="talk", title="slow", tainted=False,
            turn_id=uuid7(), status="running",
        )  # fmt: skip
        await finish(db, keyring, user, opened[0], "failed")
        await finish(db, keyring, user, opened[1], "done")
        since = await list_tasks(db, keyring, user, since=opened[2])
        found = await task_of(db, keyring, user, running)
    # After the third: the fourth and fifth, the running one, and the first three only if
    # still waiting (the third is).
    assert [t.title for t in since] == ["task 2", "task 3", "task 4", "slow"]
    assert found is not None and found.status == "running" and found.source == "talk"


def test_a_title_is_the_persons_words_cut_short() -> None:
    assert title_of("  pay   the rent  ") == "pay the rent"
    long = "word " * 40
    assert len(title_of(long)) == TITLE_CHARS and title_of(long).endswith("…")


async def test_a_tasks_reply_answers_only_the_message_it_names(
    sessions: Sessions, keyring: Keyring
) -> None:
    """The person said more while the task ran: its reply, stored after their newer message,
    is the earlier message's answer and leaves the newer one waiting."""
    user = await create_account(sessions, keyring)
    first = await keep_said(sessions, keyring, user, "Remind me about the rent.", now=NOW)
    second = await keep_said(sessions, keyring, user, "And the dentist?", now=NOW)
    async with user_session(sessions, user) as db:
        reply = await chat._store(  # pyright: ignore[reportPrivateUsage]
            db, keyring, user, "assistant", MessageContent(text="Rent reminder set."),
            at=NOW, kind="chat:task", turn_id=first,
        )  # fmt: skip
        still = await chat._waiting(db, keyring, user)  # pyright: ignore[reportPrivateUsage]
        assert await reply_to(db, user, first) == reply
        assert await reply_to(db, user, second) is None
    assert still is not None and still[0].id == second and still[1] is False
