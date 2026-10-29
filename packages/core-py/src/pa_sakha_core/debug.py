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

from pydantic import BaseModel, Field
from sqlalchemy import delete, func, select, text, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from pa_sakha_core.db import undone
from pa_sakha_core.db.keyring import Keyring
from pa_sakha_core.db.models import DebugCapture, DebugConsent, DebugRead, Message, ReplyReport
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


class ReportNote(BaseModel):
    note: str | None = Field(default=None, max_length=500)


@dataclass(frozen=True)
class ReportRecord:
    id: UUID
    message_id: UUID
    reason: str
    at: datetime
    crisis: bool
    read: bool


@dataclass(frozen=True)
class ReportReadRecord:
    report_id: UUID | None
    operator: str
    reason: str
    at: datetime


@dataclass(frozen=True)
class ReportContent:
    reply: str
    note: str | None


class CrisisReportError(ValueError):
    """A report of a crisis reply grants no access to its content."""


class AlreadyReportedError(ValueError):
    """This reply has an existing report whose consent must stay unchanged."""


@dataclass(frozen=True)
class Sharing:
    expires_at: datetime | None  # None: not sharing
    captures: int
    reads: list[ReadRecord]
    reports: list[ReportRecord]
    report_reads: list[ReportReadRecord]


async def _in_crisis_window(
    session: AsyncSession, user_id: UUID, at: datetime, marked: bool
) -> bool:
    """The same 24 hour window that prevents a turn's debug capture."""
    from pa_sakha_core.chat import CRISIS_MODE

    if marked:
        return True
    earlier = await session.scalar(
        select(Message.id)
        .where(
            Message.user_id == user_id,
            Message.crisis,
            Message.created_at > at - CRISIS_MODE,
            Message.created_at <= at,
        )
        .limit(1)
    )
    return earlier is not None


async def report_reply(
    session: AsyncSession,
    keyring: Keyring,
    user_id: UUID,
    message_id: UUID,
    reason: str,
    note: str | None,
) -> UUID | None:
    """Create one immutable report for an owned Sakha reply, or return None if ineligible.

    A duplicate raises AlreadyReportedError, including when two requests race on the unique index.
    """
    from pa_sakha_core.chat import REPLIES

    message = await session.scalar(
        select(Message).where(Message.id == message_id, Message.user_id == user_id)
    )
    if message is None or message.role != "assistant" or message.kind not in REPLIES:
        return None
    report_id = uuid7()
    content = await Sealer(session, keyring, user_id).seal(
        "reply_reports", report_id, ReportNote(note=note)
    )
    inserted = await session.scalar(
        pg_insert(ReplyReport)
        .values(
            id=report_id,
            user_id=user_id,
            message_id=message_id,
            reason=reason,
            content=content,
        )
        .on_conflict_do_nothing(index_elements=[ReplyReport.message_id])
        .returning(ReplyReport.id)
    )
    if inserted is None:
        raise AlreadyReportedError("this reply has already been reported")
    return inserted


async def withdraw_report(session: AsyncSession, user_id: UUID, message_id: UUID) -> bool:
    """Withdraw one report and record the deletion for backup replay."""
    gone = await session.scalar(
        delete(ReplyReport)
        .where(ReplyReport.user_id == user_id, ReplyReport.message_id == message_id)
        .returning(ReplyReport.id)
    )
    if gone is None:
        return False
    await undone.note(user_id, "report", gone)
    return True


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
    all_reads = list(
        await session.scalars(
            select(DebugRead).where(DebugRead.user_id == user_id).order_by(DebugRead.read_at)
        )
    )
    reads = [ReadRecord(r.operator, r.reason, r.read_at) for r in all_reads if r.kind == "capture"]
    report_reads = [
        ReportReadRecord(r.report_id, r.operator, r.reason, r.read_at)
        for r in all_reads
        if r.kind == "report"
    ]
    read_ids = {r.report_id for r in report_reads}
    reports: list[ReportRecord] = []
    for r, m in await session.execute(
        select(ReplyReport, Message)
        .join(Message, Message.id == ReplyReport.message_id)
        .where(ReplyReport.user_id == user_id)
        .order_by(ReplyReport.created_at)
    ):
        reports.append(
            ReportRecord(
                r.id,
                r.message_id,
                r.reason,
                r.created_at,
                await _in_crisis_window(session, user_id, m.created_at, m.crisis),
                r.id in read_ids,
            )
        )
    return Sharing(expires, count or 0, reads, reports, report_reads)


async def read_report(
    sessions: async_sessionmaker[AsyncSession],
    keyring: Keyring,
    report_id: UUID,
    operator: str,
    reason: str,
) -> ReportContent | None:
    """Record the operator read before opening one reply and its report note."""
    from pa_sakha_core.chat import MessageContent

    if not operator.strip() or not reason.strip():
        raise ValueError("a read needs the operator's name and a reason")
    async with sessions() as db:
        owner = await db.scalar(text("SELECT reply_report_owner(:r)"), {"r": report_id})
    if owner is None:
        return None
    async with user_session(sessions, owner) as db:
        flags = (
            await db.execute(
                select(Message.crisis, Message.created_at)
                .join(ReplyReport, ReplyReport.message_id == Message.id)
                .where(ReplyReport.id == report_id, ReplyReport.user_id == owner)
            )
        ).one_or_none()
        if flags is None:
            return None
        marked, at = flags
        if await _in_crisis_window(db, owner, at, marked):
            raise CrisisReportError("crisis reply cannot be read")
        db.add(
            DebugRead(
                id=uuid7(),
                user_id=owner,
                report_id=report_id,
                kind="report",
                operator=operator.strip(),
                reason=reason.strip(),
            )
        )
        await db.flush()
    # The read is committed before either sealed value is opened. A concurrent withdrawal
    # after that commit makes the report unavailable here.
    async with user_session(sessions, owner) as db:
        pair = (
            await db.execute(
                select(ReplyReport, Message)
                .join(Message, Message.id == ReplyReport.message_id)
                .where(ReplyReport.id == report_id, ReplyReport.user_id == owner)
            )
        ).one_or_none()
        if pair is None:
            return None
        report, message = pair
        if await _in_crisis_window(db, owner, message.created_at, message.crisis):
            raise CrisisReportError("crisis reply cannot be read")
        sealer = Sealer(db, keyring, owner)
        reply = await sealer.open(MessageContent, "messages", message.id, message.content)
        note = await sealer.open(ReportNote, "reply_reports", report.id, report.content)
        return ReportContent(reply.text, note.note)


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


async def _cli_read_report(report_id: UUID, operator: str, reason: str) -> None:
    from pa_sakha_core.db.session import create_app_engine, create_sessionmaker
    from pa_sakha_core.keys import create_key_wrapper
    from pa_sakha_core.settings import Settings

    settings = Settings()
    engine = create_app_engine(settings)
    try:
        keyring = Keyring(create_key_wrapper(settings))
        try:
            content = await read_report(
                create_sessionmaker(engine), keyring, report_id, operator, reason
            )
        except CrisisReportError:
            print("crisis reply cannot be read")
            return
    finally:
        await engine.dispose()
    if content is None:
        print("no such report (withdrawn or deleted)")
    else:
        print(f"Reply:\n{content.reply}\n\nNote:\n{content.note or ''}")


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m pa_sakha_core.debug")
    commands = parser.add_subparsers(dest="command", required=True)
    reader = commands.add_parser("read", help="break-glass read of one capture, recorded")
    reader.add_argument("capture_id", type=UUID)
    reader.add_argument("--operator", required=True)
    reader.add_argument("--reason", required=True)
    report_reader = commands.add_parser(
        "read-report", help="break-glass read of one reported reply, recorded"
    )
    report_reader.add_argument("report_id", type=UUID)
    report_reader.add_argument("--operator", required=True)
    report_reader.add_argument("--reason", required=True)
    args = parser.parse_args()
    if args.command == "read-report":
        asyncio.run(_cli_read_report(args.report_id, args.operator, args.reason))
    else:
        asyncio.run(_cli_read(args.capture_id, args.operator, args.reason))


if __name__ == "__main__":
    main()
