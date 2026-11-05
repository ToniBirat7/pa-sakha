"""One sentence of a reply waiting to be streamed in Sakha's voice (report 43 step 4).

A phone's player can only open an address, with headers but with no body, and the browser's
`Audio` not even headers, so the sentence is handed over first and its stream is asked for by
a random ticket. The sentence is kept sealed with the person's key in `speech_tickets` until its
stream is opened once or five minutes pass, so any API task can stream it (hardening backlog
B3: it was one process's memory). The address carries no content and only the ticket's hash
is stored; nothing of the sentence is logged.
"""

import hashlib
import secrets
from uuid import UUID, uuid7

from pydantic import BaseModel
from sqlalchemy import delete, func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from pa_sakha_core.db.keyring import Keyring
from pa_sakha_core.db.models import SpeechTicket
from pa_sakha_core.memory.store import Sealer

TTL_S = 300  # a reply's later sentences wait behind its first
MOST = 50  # tickets one person holds at once; the oldest goes first
TABLE = "speech_tickets"


class _Said(BaseModel):
    text: str


def _hash(ticket: str) -> str:
    return hashlib.sha256(ticket.encode()).hexdigest()


async def put(
    db: AsyncSession, keyring: Keyring, user_id: UUID, said: str, ticket: str | None = None
) -> str:
    """A ticket for `said`, written in the caller's transaction (inside `user_session`); with
    `ticket`, the same one again (`give_back`)."""
    mine = SpeechTicket.user_id == user_id
    await db.execute(delete(SpeechTicket).where(mine, SpeechTicket.expires_at <= func.now()))
    held = list(await db.scalars(select(SpeechTicket.id).where(mine).order_by(SpeechTicket.id)))
    if len(held) >= MOST:  # ids are UUIDv7, so the first are the oldest
        await db.execute(
            delete(SpeechTicket).where(SpeechTicket.id.in_(held[: len(held) - MOST + 1]))
        )
    ticket, row_id = ticket or secrets.token_urlsafe(18), uuid7()
    sealed = await Sealer(db, keyring, user_id).seal(TABLE, row_id, _Said(text=said))
    db.add(
        SpeechTicket(
            id=row_id,
            user_id=user_id,
            code_hash=_hash(ticket),
            expires_at=func.now() + text(f"interval '{TTL_S} seconds'"),
            content=sealed,
        )
    )
    return ticket


async def give_back(
    db: AsyncSession, keyring: Keyring, user_id: UUID, ticket: str, said: str
) -> None:
    """The sentence back under its ticket when no voice started it, so the player's retry of
    the same address gets a fresh try instead of 404 (report 48 D16); a stream that started
    keeps the ticket spent."""
    await put(db, keyring, user_id, said, ticket)


async def take(db: AsyncSession, keyring: Keyring, user_id: UUID, ticket: str) -> str | None:
    """The sentence, once, to the person who handed it over (row security keeps it theirs)."""
    found = (
        await db.execute(
            delete(SpeechTicket)
            .where(
                SpeechTicket.user_id == user_id,
                SpeechTicket.code_hash == _hash(ticket),
                SpeechTicket.expires_at > func.now(),
            )
            .returning(SpeechTicket.id, SpeechTicket.content)
        )
    ).first()
    if found is None:
        return None
    row_id, sealed = found
    return (await Sealer(db, keyring, user_id).open(_Said, TABLE, row_id, sealed)).text
