"""Notes a person sends the team from Settings, "Tell the team" (ADR 0039, report 51).

A note is the person's own words for people to read, not for Sakha: it is sealed with their
key, no model ever sees it, and only `python -m pa_sakha_core.beta feedback` opens it, which
marks it read. The reporting role sees when a note was sent and read, never its words.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta
from uuid import UUID, uuid7

from pydantic import BaseModel, Field
from sqlalchemy import func, select, text, update
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from pa_sakha_core.db.keyring import Keyring
from pa_sakha_core.db.models import TeamNote
from pa_sakha_core.db.session import user_session
from pa_sakha_core.memory.store import Sealer

MAX_CHARS = 2000
PER_DAY = 10  # a person's notes in any 24 hours; enough to tell, too few to flood


class NoteContent(BaseModel):
    text: str = Field(max_length=MAX_CHARS)


class TooManyNotesError(Exception):
    """The person has sent PER_DAY notes in the last 24 hours."""


async def send(
    session: AsyncSession, keyring: Keyring, user_id: UUID, words: str, now: datetime
) -> UUID:
    words = words.strip()
    if not words:
        raise ValueError("a note needs words")
    sent = await session.scalar(
        select(func.count())
        .select_from(TeamNote)
        .where(TeamNote.user_id == user_id, TeamNote.created_at > now - timedelta(days=1))
    )
    if (sent or 0) >= PER_DAY:
        raise TooManyNotesError
    note_id = uuid7()
    content = await Sealer(session, keyring, user_id).seal(
        "team_notes", note_id, NoteContent(text=words)
    )
    session.add(TeamNote(id=note_id, user_id=user_id, content=content, created_at=now))
    await session.flush()
    return note_id


@dataclass(frozen=True)
class Note:
    id: UUID
    user_id: UUID
    at: datetime
    text: str


@dataclass(frozen=True)
class Report:
    """A reported reply, opened only by a recorded read (`pa_sakha_core.debug read-report`)."""

    id: UUID
    reason: str
    at: datetime


async def unread(
    reporting: AsyncEngine, sessions: async_sessionmaker[AsyncSession], keyring: Keyring
) -> list[Note]:
    """Every note not yet read, oldest first, each marked read as it is opened."""
    async with reporting.connect() as db:
        waiting = (
            await db.execute(
                text("SELECT id, user_id FROM team_notes WHERE read_at IS NULL ORDER BY created_at")
            )
        ).all()
    notes: list[Note] = []
    for note_id, user_id in waiting:
        async with user_session(sessions, user_id) as session:
            row = await session.scalar(
                update(TeamNote)
                .where(TeamNote.id == note_id, TeamNote.read_at.is_(None))
                .values(read_at=func.now())
                .returning(TeamNote)
            )
            if row is None:  # read by another run meanwhile, or the account is gone
                continue
            opened = await Sealer(session, keyring, user_id).open(
                NoteContent, "team_notes", row.id, row.content
            )
            notes.append(Note(row.id, user_id, row.created_at, opened.text))
    return notes


async def reports(reporting: AsyncEngine) -> list[Report]:
    async with reporting.connect() as db:
        rows = await db.execute(
            text("SELECT id, reason, created_at FROM reply_reports ORDER BY created_at")
        )
        return [Report(*row) for row in rows]
