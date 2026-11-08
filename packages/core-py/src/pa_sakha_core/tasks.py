"""Tasks: work the brain does beside the conversation (report 52 section 4, the evening replan
of 2026-11-07, Phase 1).

A turn Talk's front was told is under way is a task row: one past the process's limit on
turns at once is `queued` and run by the API's `run_task` workflow (two at a time for a
person, at most `MOST_QUEUED` waiting); one past Talk's cap is `running` while the turn goes
on in the process that took it. What the task is about (`title`, the person's words) and what
it said (`say`) are sealed; the kind, status, source and times are in the clear. The reply
that carries a task's result is a message of kind `chat:task` naming the task's `turn_id`
(the person's message), stored by `chat.take_turn(task=True)`.

The work Sakha does on its own beside the conversation is a task row too (`work`): a dump's
sorting (`sort`), a picture's reading (`read`) and the morning plan (`plan`, source `sakha`),
opened `running` as the work starts and finished as it ends, so the chat screens can say what
is being done (`workLine` in ts-core) with no word of it sent anywhere.
"""

import logging
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager, suppress
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid7

from pydantic import BaseModel
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from pa_sakha_core.db.keyring import Keyring
from pa_sakha_core.db.models import Task
from pa_sakha_core.db.session import user_session
from pa_sakha_core.memory.store import Sealer

log = logging.getLogger(__name__)
# Tasks one person may have waiting to run at once: a sixth is refused in words, since a
# model that calls twice is a documented chance (report 52 section 2).
MOST_QUEUED = 5
# A turn task still queued or running this long was left by a process that stopped or a
# session that closed mid-turn: five queued, each tried for about 35 minutes, end in three
# hours. Such a row is marked failed before a new one is counted against the person.
STALE_AFTER = timedelta(hours=6)
# A title is the person's words, cut so a list of tasks stays a list.
TITLE_CHARS = 120
# What is listed: the day's tasks, newest last.
LISTED = 50


class TaskContent(BaseModel):
    """The sealed part of a task row."""

    title: str
    say: str | None = None


@dataclass(frozen=True)
class OpenTask:
    id: UUID
    kind: str
    status: str
    source: str
    title: str
    say: str | None
    tainted: bool
    created_at: datetime
    finished_at: datetime | None
    reply_id: UUID | None
    turn_id: UUID | None


class TooManyTasksError(Exception):
    """The person has `MOST_QUEUED` tasks waiting already; nothing was opened."""


def title_of(said: str) -> str:
    said = " ".join(said.split())
    return said if len(said) <= TITLE_CHARS else said[: TITLE_CHARS - 1].rstrip() + "…"


async def waiting(db: AsyncSession, user_id: UUID) -> int:
    """How many of the person's turns are queued or running as tasks; the work Sakha does on
    its own (`work`) is not counted against them."""
    count = await db.scalar(
        select(func.count())
        .select_from(Task)
        .where(Task.user_id == user_id, Task.kind == "turn")
        .where(Task.status.in_(("queued", "running")))
    )
    return int(count or 0)


async def retire_stale(db: AsyncSession, user_id: UUID, now: datetime) -> int:
    """The person's turn tasks left queued or running past `STALE_AFTER`, marked failed so
    they no longer hold places in the queue: how many."""
    done = await db.execute(
        update(Task)
        .where(Task.user_id == user_id, Task.kind == "turn")
        .where(Task.status.in_(("queued", "running")), Task.created_at < now - STALE_AFTER)
        .values(status="failed", finished_at=now)
    )
    return int(getattr(done, "rowcount", 0) or 0)


async def open_task(
    db: AsyncSession,
    keyring: Keyring,
    user_id: UUID,
    *,
    kind: str,
    source: str,
    title: str,
    tainted: bool,
    turn_id: UUID | None,
    status: str = "queued",
    now: datetime | None = None,
) -> UUID:
    """A task row, `queued` unless told otherwise: its id. Raises `TooManyTasksError` past
    `MOST_QUEUED` waiting, before anything is written."""
    if status == "queued":
        await retire_stale(db, user_id, now or datetime.now(UTC))
    if status == "queued" and await waiting(db, user_id) >= MOST_QUEUED:
        raise TooManyTasksError
    task_id = uuid7()
    content = TaskContent(title=title_of(title))
    db.add(
        Task(
            id=task_id,
            user_id=user_id,
            kind=kind,
            status=status,
            source=source,
            tainted=tainted,
            turn_id=turn_id,
            content=await Sealer(db, keyring, user_id).seal("tasks", task_id, content),
            created_at=now or datetime.now(UTC),
        )
    )
    await db.flush()
    return task_id


class Work:
    """Background work under way: its task row, and the status it ends with (`done` unless
    the work sets another, `failed` when it raises)."""

    def __init__(self, task_id: UUID | None) -> None:
        self.task_id = task_id  # None when no row could be opened
        self.status = "done"


@asynccontextmanager
async def work(
    sessions: async_sessionmaker[AsyncSession],
    keyring: Keyring,
    user_id: UUID,
    *,
    kind: str,
    source: str,
    title: str,
) -> AsyncGenerator[Work]:
    """A task row for work Sakha does on its own: `running` while the block runs, finished
    with the block's status after. An error in the block is the caller's; the row says
    `failed`. The row is a courtesy to the screens: one that cannot be opened or finished
    (the account's keys gone) is logged by its kind and the work runs all the same."""
    task_id: UUID | None = None
    try:
        async with user_session(sessions, user_id) as db:
            task_id = await open_task(
                db, keyring, user_id,
                kind=kind, source=source, title=title, tainted=False, turn_id=None,
                status="running",
            )  # fmt: skip
    except Exception as exc:
        log.warning("no task row for %s: %s", kind, type(exc).__name__)
    job = Work(task_id)
    try:
        yield job
    except BaseException:
        job.status = "failed"
        raise
    finally:
        if task_id is not None:
            with suppress(Exception):
                async with user_session(sessions, user_id) as db:
                    await finish(db, keyring, user_id, task_id, job.status)


async def mark(
    db: AsyncSession, user_id: UUID, task_id: UUID, status: str, *, workflow_id: str | None = None
) -> None:
    """The task's status now; with `workflow_id`, which workflow runs it."""
    values: dict[str, object] = {"status": status}
    if workflow_id is not None:
        values["workflow_id"] = workflow_id
    await db.execute(
        update(Task).where(Task.id == task_id, Task.user_id == user_id).values(**values)
    )


async def finish(
    db: AsyncSession,
    keyring: Keyring,
    user_id: UUID,
    task_id: UUID,
    status: str,
    *,
    reply_id: UUID | None = None,
    say: str | None = None,
    now: datetime | None = None,
) -> None:
    """The task is over: `done`, `held`, `needs_approval` or `failed`, with the reply that
    carries its result and what it said, sealed with the rest."""
    row = await db.get(Task, task_id)
    if row is None or row.user_id != user_id:
        return
    sealer = Sealer(db, keyring, user_id)
    content = await sealer.open(TaskContent, "tasks", row.id, row.content)
    if say is not None:
        content.say = say
    row.status = status
    row.reply_id = reply_id
    row.finished_at = now or datetime.now(UTC)
    row.content = await sealer.seal("tasks", row.id, content)
    await db.flush()


async def task_of(
    db: AsyncSession, keyring: Keyring, user_id: UUID, task_id: UUID
) -> OpenTask | None:
    row = await db.get(Task, task_id)
    if row is None or row.user_id != user_id:
        return None
    c = await Sealer(db, keyring, user_id).open(TaskContent, "tasks", row.id, row.content)
    return _open(row, c)


async def list_tasks(
    db: AsyncSession, keyring: Keyring, user_id: UUID, *, since: UUID | None = None
) -> list[OpenTask]:
    """The person's tasks, oldest first: those opened after `since` (a task id) and every one
    still queued or running, at most `LISTED`."""
    query = select(Task).where(Task.user_id == user_id)
    if since is not None:
        query = query.where((Task.id > since) | Task.status.in_(("queued", "running")))
    rows = list(
        await db.scalars(query.order_by(Task.created_at.desc(), Task.id.desc()).limit(LISTED))
    )
    sealer = Sealer(db, keyring, user_id)
    return [
        _open(row, await sealer.open(TaskContent, "tasks", row.id, row.content))
        for row in reversed(rows)
    ]


def _open(row: Task, c: TaskContent) -> OpenTask:
    return OpenTask(
        row.id,
        row.kind,
        row.status,
        row.source,
        c.title,
        c.say,
        row.tainted,
        row.created_at,
        row.finished_at,
        row.reply_id,
        row.turn_id,
    )
