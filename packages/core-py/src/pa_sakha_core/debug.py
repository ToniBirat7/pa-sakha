"""Consented debug capture (#70, ADR 0020, research 11 section 6.4).

Traces carry metadata only. To debug a bad answer, a user can share their model turns for up
to seven days: while the consent holds, each successful model run is sealed with the user's
key into `debug_captures` (the span gets only its id), and expires after seven days. Turns the
model flags as a crisis, or made in crisis mode, are never captured. Revoking stops capture
and deletes what was shared. Reading a capture is break-glass: only through `read_capture`,
which records who read it and why, and the user sees every read.

Operators: `python -m pa_sakha_core.debug read <capture id> --operator <name> --reason <why>`.
"""

import argparse
import asyncio
from dataclasses import dataclass
from datetime import datetime, timedelta
from uuid import UUID, uuid7

from pydantic import BaseModel
from sqlalchemy import delete, func, select, text, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from pa_sakha_core.db import undone
from pa_sakha_core.db.keyring import Keyring
from pa_sakha_core.db.models import DebugCapture, DebugConsent, DebugRead
from pa_sakha_core.db.session import user_session
from pa_sakha_core.memory.store import Sealer

MAX_DAYS = 7
CAPTURE_TTL = timedelta(days=7)


class CaptureContent(BaseModel):
    """The run's messages as Pydantic AI serialises them: instructions, prompt, tool calls and
    returns, and the output."""

    messages: str


@dataclass(frozen=True)
class ReadRecord:
    operator: str
    reason: str
    at: datetime


@dataclass(frozen=True)
class Sharing:
    expires_at: datetime | None  # None: not sharing
    captures: int
    reads: list[ReadRecord]


async def active_consent(session: AsyncSession, user_id: UUID, now: datetime) -> UUID | None:
    return await session.scalar(
        select(DebugConsent.id)
        .where(
            DebugConsent.user_id == user_id,
            DebugConsent.revoked_at.is_(None),
            DebugConsent.expires_at > now,
        )
        .order_by(DebugConsent.expires_at.desc())
        .limit(1)
    )


async def grant(session: AsyncSession, user_id: UUID, days: int, now: datetime) -> datetime:
    """Start sharing for `days` (1 to 7); a new grant replaces a running one."""
    if not 1 <= days <= MAX_DAYS:
        raise ValueError(f"sharing lasts 1 to {MAX_DAYS} days")
    await _end(session, user_id, now)
    expires = now + timedelta(days=days)
    session.add(DebugConsent(id=uuid7(), user_id=user_id, granted_at=now, expires_at=expires))
    await session.flush()
    return expires


async def revoke(session: AsyncSession, user_id: UUID, now: datetime) -> int:
    """Stop sharing and delete everything shared; returns how many captures went."""
    await _end(session, user_id, now)
    gone = await session.execute(
        delete(DebugCapture).where(DebugCapture.user_id == user_id).returning(DebugCapture.id)
    )
    await undone.note(user_id, "sharing", user_id, now)
    return len(gone.all())


async def _end(session: AsyncSession, user_id: UUID, now: datetime) -> None:
    await session.execute(
        update(DebugConsent)
        .where(DebugConsent.user_id == user_id, DebugConsent.revoked_at.is_(None))
        .values(revoked_at=now)
    )


async def capture(
    session: AsyncSession,
    keyring: Keyring,
    user_id: UUID,
    consent_id: UUID,
    tier: str,
    messages: bytes,
    now: datetime,
) -> UUID:
    capture_id = uuid7()
    sealer = Sealer(session, keyring, user_id)
    content = CaptureContent(messages=messages.decode())
    session.add(
        DebugCapture(
            id=capture_id,
            user_id=user_id,
            consent_id=consent_id,
            tier=tier,
            created_at=now,
            expires_at=now + CAPTURE_TTL,
            content=await sealer.seal("debug_captures", capture_id, content),
        )
    )
    await session.flush()
    return capture_id


async def sharing(session: AsyncSession, user_id: UUID, now: datetime) -> Sharing:
    consent = await active_consent(session, user_id, now)
    expires = (
        await session.scalar(select(DebugConsent.expires_at).where(DebugConsent.id == consent))
        if consent
        else None
    )
    count = await session.scalar(
        select(func.count()).select_from(DebugCapture).where(DebugCapture.user_id == user_id)
    )
    reads = [
        ReadRecord(r.operator, r.reason, r.read_at)
        for r in await session.scalars(
            select(DebugRead).where(DebugRead.user_id == user_id).order_by(DebugRead.read_at)
        )
    ]
    return Sharing(expires, count or 0, reads)


async def read_capture(
    sessions: async_sessionmaker[AsyncSession],
    keyring: Keyring,
    capture_id: UUID,
    operator: str,
    reason: str,
) -> str | None:
    """Break-glass: the capture's messages, after recording the read for the user to see."""
    if not operator.strip() or not reason.strip():
        raise ValueError("a read needs the operator's name and a reason")
    async with sessions() as db:
        owner = await db.scalar(text("SELECT debug_capture_owner(:c)"), {"c": capture_id})
    if owner is None:
        return None
    async with user_session(sessions, owner) as db:
        row = await db.get(DebugCapture, capture_id)
        if row is None:
            return None
        db.add(
            DebugRead(
                id=uuid7(),
                user_id=owner,
                capture_id=capture_id,
                operator=operator.strip(),
                reason=reason.strip(),
            )
        )
        await db.flush()  # the record exists before anything is opened
        sealer = Sealer(db, keyring, owner)
        content = await sealer.open(CaptureContent, "debug_captures", row.id, row.content)
    return content.messages


async def purge(sessions: async_sessionmaker[AsyncSession]) -> int:
    """Delete expired captures for every user; returns how many went."""
    async with sessions() as db:
        gone = await db.scalar(text("SELECT purge_debug_captures()"))
        await db.commit()
    return gone or 0


async def _cli_read(capture_id: UUID, operator: str, reason: str) -> None:
    from pa_sakha_core.db.session import create_app_engine, create_sessionmaker
    from pa_sakha_core.keys import create_key_wrapper
    from pa_sakha_core.settings import Settings

    settings = Settings()
    engine = create_app_engine(settings)
    try:
        keyring = Keyring(create_key_wrapper(settings))
        messages = await read_capture(
            create_sessionmaker(engine), keyring, capture_id, operator, reason
        )
    finally:
        await engine.dispose()
    print(messages if messages is not None else "no such capture (expired, revoked or deleted)")


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m pa_sakha_core.debug")
    commands = parser.add_subparsers(dest="command", required=True)
    reader = commands.add_parser("read", help="break-glass read of one capture, recorded")
    reader.add_argument("capture_id", type=UUID)
    reader.add_argument("--operator", required=True)
    reader.add_argument("--reason", required=True)
    args = parser.parse_args()
    asyncio.run(_cli_read(args.capture_id, args.operator, args.reason))


if __name__ == "__main__":
    main()
