"""Task contexts: the shared record of a task as the planner understands it (report 57 section
3.3, step 3.2 of the evening replan of 2026-11-07).

The planner (step 3.3) writes the record and nothing else; a turn reads it once at its start
and writes nothing to it; `questions.settle` writes an answer into the question it belongs
to; the person's acceptance on the plan card moves it to `confirmed`, and promotion into
memory (step 3.6) to `promoted`. Every write carries the version it read and is refused when
the row moved, so two planner runs never mix two plans; the refused run is queued again.

What the record never holds: someone else's words (ADR 0030). A record built in a tainted
turn carries `tainted`, and every promotion from it needs approval (ADR 0010). "Drop it" is a
withdrawal short of the account, so it is noted for a restore (`db.undone`).
"""

from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, Literal
from uuid import UUID, uuid7

from pydantic import BaseModel
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from pa_sakha_core.db import undone
from pa_sakha_core.db.keyring import Keyring
from pa_sakha_core.db.models import TASK_CONTEXT_STATUSES, TaskContext
from pa_sakha_core.memory.store import Sealer

AssumptionStatus = Literal["unconfirmed", "confirmed", "rejected"]
ConfirmedBy = Literal["tap", "typed", "said"]
QuestionStatus = Literal["open", "asked", "answered", "delegated", "skipped"]
# The record's status moves forward only; a write that names an earlier one is a planner run
# that read a stale row, and `write` refuses it with the version check.
STATUS_ORDER = {s: n for n, s in enumerate(TASK_CONTEXT_STATUSES)}


class Assumption(BaseModel):
    text: str
    facts: list[UUID] = []  # the facts it rests on
    status: AssumptionStatus = "unconfirmed"
    confirmed_by: ConfirmedBy | None = None


class PlannedQuestion(BaseModel):
    text: str
    options: list[str] = []  # two to four
    rank: int = 0  # by whether the answer changes the plan
    status: QuestionStatus = "open"
    answer: str | None = None
    question_id: UUID | None = None  # the card, once raised by code


class ProposedStep(BaseModel):
    title: str
    kind: str = "task"
    parent_id: UUID | None = None
    approval_id: UUID | None = None  # the `suggest_step` card, once proposed


class TaskContextContent(BaseModel):
    """The sealed part of a record: the plan in the planner's words and the person's."""

    goal: str
    assumptions: list[Assumption] = []
    questions: list[PlannedQuestion] = []
    steps: list[ProposedStep] = []
    wont: list[str] = []  # what Sakha will not do and why
    prompt_hash: str | None = None  # the planner's writer (ADR 0030)
    registry_version: int | None = None


@dataclass(frozen=True)
class Context:
    id: UUID
    status: str
    version: int
    tainted: bool
    capture_id: UUID | None
    message_ids: list[UUID]
    question_id: UUID | None
    content: TaskContextContent
    updated_at: datetime


class StaleContextError(Exception):
    """The row moved since the version the write carries: nothing was written."""


def _as_context(row: TaskContext, content: TaskContextContent) -> Context:
    return Context(
        row.id, row.status, row.version, row.tainted, row.capture_id, list(row.message_ids),
        row.question_id, content, row.updated_at,
    )  # fmt: skip


async def open_context(
    db: AsyncSession,
    keyring: Keyring,
    user_id: UUID,
    content: TaskContextContent,
    *,
    tainted: bool = False,
    capture_id: UUID | None = None,
    message_ids: list[UUID] | None = None,
) -> Context:
    """A new record, `drafting`, at version 1. Call inside `user_session`."""
    row_id = uuid7()
    row = TaskContext(
        id=row_id, user_id=user_id, tainted=tainted, capture_id=capture_id,
        message_ids=list(message_ids or []),
        content=await Sealer(db, keyring, user_id).seal("task_contexts", row_id, content),
    )  # fmt: skip
    db.add(row)
    await db.flush()
    await db.refresh(row)
    return _as_context(row, content)


async def read_context(
    db: AsyncSession, keyring: Keyring, user_id: UUID, context_id: UUID
) -> Context | None:
    row = await db.get(TaskContext, context_id)
    if row is None:
        return None
    content = await Sealer(db, keyring, user_id).open(
        TaskContextContent, "task_contexts", row.id, row.content
    )
    return _as_context(row, content)


async def open_contexts(db: AsyncSession, keyring: Keyring, user_id: UUID) -> list[Context]:
    """The person's records still in play (not promoted or dropped), oldest first."""
    rows = await db.scalars(
        select(TaskContext)
        .where(TaskContext.status.not_in(("promoted", "dropped")))
        .order_by(TaskContext.created_at)
    )
    sealer = Sealer(db, keyring, user_id)
    return [
        _as_context(
            row, await sealer.open(TaskContextContent, "task_contexts", row.id, row.content)
        )
        for row in rows
    ]


async def write_context(
    db: AsyncSession,
    keyring: Keyring,
    user_id: UUID,
    context_id: UUID,
    read_version: int,
    content: TaskContextContent,
    *,
    status: str | None = None,
    question_id: UUID | None = None,
    message_ids: list[UUID] | None = None,
    now: datetime | None = None,
) -> Context:
    """The record as the writer now has it, written only when the row is still at the version
    the writer read (`StaleContextError` otherwise); the status may stay or move forward."""
    row = await db.get(TaskContext, context_id)
    if row is None:
        raise StaleContextError("no such record")
    if status is not None and STATUS_ORDER[status] < STATUS_ORDER[row.status]:
        raise StaleContextError(f"a record that is {row.status} does not go back to {status}")
    sealed = await Sealer(db, keyring, user_id).seal("task_contexts", context_id, content)
    values: dict[str, Any] = {
        "version": read_version + 1, "content": sealed, "updated_at": now or datetime.now(UTC),
    }  # fmt: skip
    if status is not None:
        values["status"] = status
    if question_id is not None:
        values["question_id"] = question_id
    if message_ids is not None:
        values["message_ids"] = list(message_ids)
    moved = await db.scalar(
        update(TaskContext)
        # The status read too: a drop moves no version, and a write that read the row
        # before it must not bring a dropped record back.
        .where(
            TaskContext.id == context_id,
            TaskContext.version == read_version,
            TaskContext.status == row.status,
        )
        .values(**values)
        .returning(TaskContext.id)
    )
    if moved is None:
        raise StaleContextError(f"the record moved past version {read_version}")
    await db.refresh(row)
    return _as_context(row, content)


async def drop_context(db: AsyncSession, user_id: UUID, context_id: UUID) -> bool:
    """ "Drop it": the record is `dropped` and the drop is noted for a restore. False when
    there is no such record or it is dropped already."""
    done = await db.scalar(
        update(TaskContext)
        .where(TaskContext.id == context_id, TaskContext.status != "dropped")
        .values(status="dropped", updated_at=datetime.now(UTC))
        .returning(TaskContext.id)
    )
    if done is None:
        return False
    await undone.note(user_id, "task_context", context_id)
    return True
