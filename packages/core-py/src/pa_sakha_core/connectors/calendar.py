"""Google Calendar for the user (#33): connect, sync, and the events of a day.

The connection row is the token vault: the refresh token, the sync token and the push
channel's token are sealed with the user's key. Events keep their times in the clear so a
day's events can be found without opening every row; titles and places are sealed. Sync is
incremental with Google's sync token, falls back to a full sync (the past day onward) when the
token dies, and marks the connection broken when Google revokes access, so the user is asked
to reconnect instead of the app failing quietly. Calendar content is untrusted (ADR 0010): it
informs plans and never becomes a preference or instruction.
"""

import asyncio
import logging
import secrets
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from typing import Literal
from uuid import UUID, uuid4, uuid7
from zoneinfo import ZoneInfo

from pydantic import BaseModel
from sqlalchemy import delete, select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from pa_sakha_core.connectors.google import (
    CHANNEL_LIFETIME,
    GoogleCalendar,
    GoogleError,
    GoogleEvent,
    GrantRevoked,
    SyncTokenGone,
)
from pa_sakha_core.db import undone
from pa_sakha_core.db.keyring import Keyring
from pa_sakha_core.db.models import CalendarEvent, Connection
from pa_sakha_core.db.session import user_session
from pa_sakha_core.memory.store import Sealer

log = logging.getLogger(__name__)
# How long an account's deletion waits on Google to revoke the calendar's grant.
LET_GO_WITHIN_S = 10.0

PROVIDER = "google_calendar"
FIRST_SYNC_FROM = timedelta(days=1)  # a full sync starts a day back, for today's early events
RECONCILE_EVERY = timedelta(hours=3)  # in case a push notification was dropped
RENEW_BEFORE = timedelta(days=1)
SyncResult = Literal["synced", "broken", "missing"]


class Vault(BaseModel):
    refresh_token: str
    sync_token: str | None = None
    channel_token: str | None = None


class EventContent(BaseModel):
    title: str
    location: str = ""


@dataclass(frozen=True)
class DayEvent:
    title: str
    location: str
    start: datetime  # in the asked time zone
    end: datetime
    all_day: bool

    def line(self) -> str:
        where = f" ({self.location})" if self.location else ""
        if self.all_day:
            return f"all day: {self.title}{where}"
        return f"{self.start:%H:%M}-{self.end:%H:%M} {self.title}{where}"


@dataclass(frozen=True)
class RosterRow:
    user_id: UUID
    connection_id: UUID
    status: str
    channel_expires_at: datetime | None
    synced_at: datetime | None


async def _vault(sealer: Sealer, row: Connection) -> Vault:
    return await sealer.open(Vault, "connections", row.id, row.content)


async def connect(
    session: AsyncSession, keyring: Keyring, user_id: UUID, refresh_token: str
) -> UUID:
    """Store (or replace) the user's Google Calendar connection; the cache starts afresh."""
    sealer = Sealer(session, keyring, user_id)
    row = await session.scalar(select(Connection).where(Connection.provider == PROVIDER))
    vault = Vault(refresh_token=refresh_token)
    if row is None:
        connection_id = uuid7()
        sealed = await sealer.seal("connections", connection_id, vault)
        row = Connection(id=connection_id, user_id=user_id, provider=PROVIDER, content=sealed)
        session.add(row)
    else:
        await session.execute(delete(CalendarEvent).where(CalendarEvent.connection_id == row.id))
        row.status, row.synced_at = "active", None
        # The old push channel's token went with the old vault: one kept here could never be
        # matched to the person, and was never renewed. The next sync opens a new one; the
        # old expires at Google on its own.
        row.channel_id = row.channel_resource_id = row.channel_expires_at = None
        row.content = await sealer.seal("connections", row.id, vault)
    await session.flush()
    return row.id


async def disconnect(
    sessions: async_sessionmaker[AsyncSession],
    keyring: Keyring,
    google: GoogleCalendar,
    user_id: UUID,
) -> bool:
    """Delete everything, then revoke at Google (best effort: our copy is gone either way).
    Google is asked after the deletion commits: asked inside it, up to three calls held a
    transaction and its connection open, as report 29 D5 found of the sync."""
    async with user_session(sessions, user_id) as session:
        row = await session.scalar(select(Connection).where(Connection.provider == PROVIDER))
        if row is None:
            return False
        vault = await _vault(Sealer(session, keyring, user_id), row)
        channel = (row.channel_id, row.channel_resource_id)
        # On record for a restore: a backup holds the connection and its cached events, and
        # its token may still work if the revoking below fails (`erasures.replay_items`).
        await undone.note(user_id, "connection", row.id)
        await session.delete(row)  # the events go with it
    try:
        if channel[0] and channel[1]:
            access = await google.access_token(vault.refresh_token)
            await google.stop(access, channel_id=channel[0], resource_id=channel[1])
        await google.revoke(vault.refresh_token)
    except GoogleError:
        pass  # revoked or unreachable; the token is deleted and unreadable after shred
    return True


async def let_go(
    sessions: async_sessionmaker[AsyncSession],
    keyring: Keyring,
    google: GoogleCalendar | None,
    user_id: UUID,
) -> None:
    """Before an account is deleted: the grant at Google revoked and the push channel
    stopped, as a disconnect does, or the person's Google account still lists Sakha with
    calendar access and Google keeps calling until the channel expires. Best effort and
    bounded: the deletion goes on whatever Google says."""
    if google is None:
        return
    try:
        async with asyncio.timeout(LET_GO_WITHIN_S):
            await disconnect(sessions, keyring, google, user_id)
    except Exception as exc:
        log.warning("the calendar was not let go of before a deletion: %s", type(exc).__name__)


async def _apply(
    session: AsyncSession,
    sealer: Sealer,
    user_id: UUID,
    row: Connection,
    events: list[GoogleEvent],
) -> None:
    stored = {
        e.external_id: e
        for e in await session.scalars(
            select(CalendarEvent).where(CalendarEvent.connection_id == row.id)
        )
    }
    for event in events:
        current = stored.get(event.id)
        if event.cancelled or event.start is None or event.end is None:
            if current is not None:
                await session.delete(current)
            continue
        content = EventContent(title=event.title, location=event.location)
        # Seal before the row joins the session: sealing may query, and an autoflush must never
        # meet a row without its content.
        event_id = current.id if current is not None else uuid7()
        sealed = await sealer.seal("calendar_events", event_id, content)
        if current is None:
            current = CalendarEvent(
                id=event_id,
                user_id=user_id,
                connection_id=row.id,
                external_id=event.id,
                content=sealed,
            )
            session.add(current)
            stored[event.id] = current
        current.start_at, current.end_at, current.all_day = event.start, event.end, event.all_day
        current.content = sealed


async def sync(
    sessions: async_sessionmaker[AsyncSession],
    keyring: Keyring,
    google: GoogleCalendar,
    user_id: UUID,
    *,
    webhook: str | None,
    now: datetime | None = None,
) -> SyncResult:
    """Bring the cache up to date, and keep a push channel open when a webhook is set.

    Google is asked with no transaction open. One transaction used to stay open, with its
    connection, across up to five calls of ten seconds each (report 29, D5): now the vault
    is read in one, Google is asked, and what came back is written in a second."""
    now = now or datetime.now(UTC)
    async with user_session(sessions, user_id) as session:
        row = await session.scalar(select(Connection).where(Connection.provider == PROVIDER))
        if row is None:
            return "missing"
        vault = await _vault(Sealer(session, keyring, user_id), row)
        started_from, grant = vault.sync_token, vault.refresh_token
        connection_id, old_channel = row.id, (row.channel_id, row.channel_resource_id)
        expiring = row.channel_expires_at is None or row.channel_expires_at < now + RENEW_BEFORE
    try:
        access = await google.access_token(vault.refresh_token)
    except GrantRevoked:
        async with user_session(sessions, user_id) as session:
            row = await session.get(Connection, connection_id)
            if row is not None:
                row.status = "broken"
        return "broken"
    start_over = False
    try:
        delta = await google.changes(
            access, sync_token=vault.sync_token, since=now - FIRST_SYNC_FROM
        )
    except SyncTokenGone:
        start_over = True
        delta = await google.changes(access, sync_token=None, since=now - FIRST_SYNC_FROM)
    channel, token = None, secrets.token_urlsafe(32)
    if webhook and expiring:
        if old_channel[0] and old_channel[1]:
            try:
                await google.stop(access, channel_id=old_channel[0], resource_id=old_channel[1])
            except GoogleError:
                pass  # it expires on its own
        try:
            channel = await google.watch(
                access,
                channel_id=str(uuid4()),
                address=webhook,
                token=token,
                until=now + CHANNEL_LIFETIME,
            )
        except GoogleError as error:
            # The changes are written all the same; without a channel the sweep keeps
            # asking. Raised, it threw the delta away on every sync, and the calendar
            # stood still while the connection said "connected".
            log.warning("a calendar's push channel was refused: %s", type(error).__name__)
    stored = overtaken = False
    try:
        async with user_session(sessions, user_id) as session:
            row = await session.scalar(
                select(Connection).where(Connection.id == connection_id).with_for_update()
            )
            sealer = Sealer(session, keyring, user_id)
            vault = None if row is None else await _vault(sealer, row)
            # None: disconnected while Google was being asked. A sync token that moved: a sync
            # beside this one wrote a newer state meanwhile, which this older answer would put
            # back (an event changed since, changed back), so it is dropped. Another grant:
            # connected again meanwhile, perhaps to another Google account, whose new vault
            # starts with no sync token as the first sync's did; the old grant's events are
            # not the new connection's.
            if (
                row is not None
                and vault is not None
                and vault.sync_token == started_from
                and vault.refresh_token == grant
            ):
                if start_over:
                    await session.execute(
                        delete(CalendarEvent).where(CalendarEvent.connection_id == row.id)
                    )
                    await session.flush()
                await _apply(session, sealer, user_id, row, delta.events)
                if delta.sync_token:
                    vault.sync_token = delta.sync_token
                if channel is not None:
                    row.channel_id, row.channel_resource_id = channel.id, channel.resource_id
                    row.channel_expires_at, vault.channel_token = channel.expires_at, token
                row.status, row.synced_at = "active", now
                row.content = await sealer.seal("connections", row.id, vault)
                stored = True
            overtaken = vault is not None and not stored
    finally:
        # A channel Google holds and nothing here records would send notifications nobody
        # can match to a person until it expires: it is closed again, as well as can be.
        if channel is not None and not stored:
            try:
                await google.stop(access, channel_id=channel.id, resource_id=channel.resource_id)
            except GoogleError:
                pass
    return "synced" if stored or overtaken else "missing"


async def events_on(
    session: AsyncSession, keyring: Keyring, user_id: UUID, day: date, zone: ZoneInfo
) -> list[DayEvent]:
    """The user's events that touch `day` in `zone`, all-day ones first. Inside user_session."""
    start = datetime.combine(day, time(), zone)
    end = start + timedelta(days=1)
    midnight = datetime(day.year, day.month, day.day, tzinfo=UTC)
    rows = await session.scalars(
        select(CalendarEvent).where(
            CalendarEvent.user_id == user_id,
            (
                (~CalendarEvent.all_day)
                & (CalendarEvent.start_at < end)
                & (CalendarEvent.end_at > start)
            )
            | (
                CalendarEvent.all_day
                & (CalendarEvent.start_at <= midnight)
                & (CalendarEvent.end_at > midnight)
            ),
        )
    )
    sealer = Sealer(session, keyring, user_id)
    out: list[DayEvent] = []
    for row in rows:
        content = await sealer.open(EventContent, "calendar_events", row.id, row.content)
        out.append(
            DayEvent(
                content.title,
                content.location,
                row.start_at.astimezone(zone),
                row.end_at.astimezone(zone),
                row.all_day,
            )
        )
    return sorted(out, key=lambda e: (not e.all_day, e.start))


async def status(session: AsyncSession) -> tuple[str, datetime | None] | None:
    """(status, last sync) of the user's calendar connection, or None. Inside user_session."""
    row = await session.scalar(select(Connection).where(Connection.provider == PROVIDER))
    return None if row is None else (row.status, row.synced_at)


async def roster(sessions: async_sessionmaker[AsyncSession]) -> list[RosterRow]:
    async with sessions() as db:
        rows = await db.execute(text("SELECT * FROM calendar_roster()"))
        return [RosterRow(*row) for row in rows]


def due_sync(row: RosterRow, now: datetime, *, push: bool) -> bool:
    """Reconcile every few hours, and renew a push channel a day before it expires."""
    if row.status != "active":
        return False
    if row.synced_at is None or row.synced_at < now - RECONCILE_EVERY:
        return True
    return push and (row.channel_expires_at is None or row.channel_expires_at < now + RENEW_BEFORE)


async def channel_owner(
    sessions: async_sessionmaker[AsyncSession],
    keyring: Keyring,
    channel_id: str,
    token: str,
) -> UUID | None:
    """The user a push notification is for, if its channel exists and its token matches."""
    async with sessions() as db:
        owner = (
            await db.execute(text("SELECT * FROM calendar_channel_owner(:c)"), {"c": channel_id})
        ).first()
    if owner is None:
        return None
    user_id = owner[0]
    async with user_session(sessions, user_id) as session:
        row = await session.get(Connection, owner[1])
        if row is None:
            return None
        vault = await _vault(Sealer(session, keyring, user_id), row)
    expected = vault.channel_token or ""
    return user_id if expected and secrets.compare_digest(expected, token) else None
