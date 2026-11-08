"""Durable workflows on DBOS (ADR 0005): the brain dump warm path (#28), rituals (#29),
nightly consolidation (#31), the WorkOS side of account deletion (#65), and chat turns that
were held or never answered (ADR 0030).

Everything that writes a user's memory (extraction, consolidation) runs on `MEMORY_QUEUE`,
partitioned by user with a concurrency of one, so two writers never race on one user's fact
versions (ADR 0026); after each run the user's retrieval cache is rebuilt here, off the
request path.

DBOS checkpoints workflow inputs, step outputs and step errors in its own `dbos` schema,
unsealed and outside crypto-shred. So workflows take ids and a time zone only, steps return a
status code, and step errors are replaced by their type name before DBOS stores them.
"""

import asyncio
import contextlib
import logging
import math
import re
from collections.abc import Awaitable, Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from typing import Any, cast
from uuid import UUID

from dbos import DBOS, DBOSContextSetAuth, SetEnqueueOptions, SetWorkflowID
from dbos._error import DBOSConflictingWorkflowError
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from workos import WorkOSError

from pa_sakha_api.alive import Alive
from pa_sakha_api.auth import AuthProvider
from pa_sakha_core import tasks
from pa_sakha_core.alerting import Alerts
from pa_sakha_core.blob_sweep import sweep as sweep_blobs
from pa_sakha_core.chat import (
    LOST,
    TurnResult,
    answer_held,
    answering_alone,
    cut_off,
    keep_spoken,
    reply_to,
    said_text,
    say_lost,
    take_turn,
    unanswered,
)
from pa_sakha_core.connectors.calendar import due_sync
from pa_sakha_core.connectors.calendar import roster as calendar_roster
from pa_sakha_core.connectors.calendar import sync as calendar_sync
from pa_sakha_core.connectors.google import GoogleCalendar
from pa_sakha_core.consolidate import consolidate, due_night
from pa_sakha_core.consolidate import roster as night_roster
from pa_sakha_core.crypto import DecryptionError, KeyShreddedError
from pa_sakha_core.db import erasures, undone
from pa_sakha_core.db.accounts import identity_deletion_queued, owed_identity_deletions
from pa_sakha_core.db.events import read_event_text
from pa_sakha_core.db.keyring import Keyring
from pa_sakha_core.db.models import DailyRitual, Message, RitualKind, User
from pa_sakha_core.db.session import user_session
from pa_sakha_core.debug import purge as purge_debug
from pa_sakha_core.documents import BlobStore
from pa_sakha_core.dump.extract import (
    CHAT,
    EXTRACT_TIER,
    due_for_replay,
    extract_event,
    record_status,
    replayable,
)
from pa_sakha_core.llm.registry import Tier
from pa_sakha_core.llm.router import MissingApiKeyError, NoZdrRouteError
from pa_sakha_core.llm.runtime import LlmRuntime
from pa_sakha_core.memory.areas import label_areas, label_backlog
from pa_sakha_core.memory.pages import compile_pages
from pa_sakha_core.memory.retrieve import store_index
from pa_sakha_core.ops import KEEP as ATTEMPTS_KEPT
from pa_sakha_core.ops import alerts, health, level_lines, levels
from pa_sakha_core.reading import READ_TIER, read_picture, still_unread, unread_pictures
from pa_sakha_core.rituals import (
    DueReminder,
    deliver_reminder,
    due_reminders,
    due_rituals,
    made_rituals,
    roster,
    run_ritual,
)
from pa_sakha_core.settings import Settings
from pa_sakha_core.turn import run_as

log = logging.getLogger(__name__)
QUEUE = "extract"
MEMORY_QUEUE = "memory"  # one partition per user, one workflow at a time in each
# Workflows that mostly sleep: a chat message held while every model was busy, a turn to
# finish, a deletion at WorkOS that is tried again for hours. A sleeping workflow keeps its
# place in its queue, so on `QUEUE` eight of them stopped every ritual, reminder and
# calendar sync until they were through (report 29, D7).
WAIT_QUEUE = "waiting"
# The quiet minute before filing a capture's facts (`file_when_quiet`): one sleeper per chat
# message, so in a queue of its own a burst of messages never holds a turn being finished or a
# deletion behind it.
QUIET_QUEUE = "quiet"
# The wait to read a person's words once they have been quiet (`read_when_quiet`): one sleeper
# for every message, typed or said in Talk, so on `WAIT_QUEUE` a few people talking would hold a
# cut-off turn's answer and a deletion behind them (a second reader's finding, 2026-11-05).
# One wait a stretch was tried and undone the same night: a wait that failed kept its name, so
# the rest of that sitting was never read, and its clock was the database's against the app's.
STRETCH_QUEUE = "stretches"
# Turns run as tasks (report 52 section 4): two at a time for a person, so one person's
# queue never crowds the others.
TASK_QUEUE = "tasks"
REPLAY_EVERY = "0 */10 * * * *"  # cron with seconds: every 10 minutes
RITUALS_EVERY = "30 */5 * * * *"  # every 5 minutes, off the minute
NIGHTS_EVERY = "45 */15 * * * *"  # every 15 minutes
PURGE_EVERY = "0 15 3 * * *"  # daily, 03:15 UTC
CALENDAR_EVERY = "20 */30 * * * *"  # every 30 minutes
LEDGER_EVERY = "0 45 3 * * *"  # daily, 03:45 UTC
BLOBS_EVERY = "0 15 4 * * *"  # daily, 04:15 UTC
WATCH_EVERY = "0 5 * * * *"  # hourly, five past
UNANSWERED_EVERY = "10 */5 * * * *"  # every 5 minutes
PICTURES_EVERY = "0 25 * * * *"  # hourly, twenty-five past
LATE_EVERY = 300.0  # seconds between tries at a chat message held while every model was busy
LATE_TRIES = 6  # so within half an hour, inside chat.LATE_WINDOW
# A held message is told its tries are over only when it is at least this old: one held after
# the message that started a late answer has that long still to go in its own.
HELD_FOR = timedelta(seconds=LATE_EVERY * (LATE_TRIES - 1))


# Errors no retry can fix: the user's data key is shredded or cannot be unwrapped.
PERMANENT = (KeyShreddedError, DecryptionError)


class StepError(RuntimeError):
    """A step failed; carries the original exception's type name and nothing else."""


@dataclass(frozen=True)
class Deps:
    runtime: LlmRuntime
    sessions: async_sessionmaker[AsyncSession]
    keyring: Keyring
    provider: AuthProvider
    google: GoogleCalendar | None = None
    calendar_webhook: str | None = None  # push channels only when a public URL is set
    blobs: BlobStore | None = None  # where uploaded files are kept; None: pictures stay unread
    alerts: Alerts | None = None  # None: an alert is its log line
    # A task's result, handed to the person's open Talk sessions in this process (user id,
    # the turn's result, what they had said); None: the chat screens' poll shows it.
    land: Callable[[UUID, TurnResult, str], Awaitable[None]] | None = None


_deps: Deps | None = None
_alive: Alive | None = None


def _get() -> Deps:
    if _deps is None:
        raise RuntimeError("workflows are not started")
    return _deps


@DBOS.step(retries_allowed=True, max_attempts=3, interval_seconds=2.0)
async def sort_event(user_id: str, event_id: str, timezone: str) -> str:
    deps = _get()
    who = UUID(user_id)
    try:
        # A task row while it runs (report 52 section 4), titled by the person's own words.
        async with user_session(deps.sessions, who) as db:
            title = await read_event_text(db, deps.keyring, UUID(event_id)) or "What you said"
        async with tasks.work(
            deps.sessions, deps.keyring, who, kind="sort", source="chat", title=title
        ) as job:
            result = await extract_event(
                deps.runtime, deps.sessions, deps.keyring, who, UUID(event_id), timezone
            )
            if result.status != "done":
                job.status = "held"  # skipped, paused or waiting: nothing was read in
    except PERMANENT:
        # The account's keys are gone, or this capture cannot be opened: three tries held a
        # memory slot each, and the replay sweep sent it again every ten minutes. Held as
        # unreadable, it is never replayed.
        with contextlib.suppress(Exception):  # an account deleted meanwhile has no row
            await record_status(deps.sessions, who, UUID(event_id), "held", "unreadable", timezone)
        return "held"
    except Exception as exc:
        raise StepError(type(exc).__name__) from None
    return result.status


@DBOS.step()
async def record_failure(user_id: str, event_id: str, timezone: str) -> None:
    deps = _get()
    await record_status(deps.sessions, UUID(user_id), UUID(event_id), "failed", "error", timezone)


@DBOS.step()
async def warm_memory(user_id: str) -> None:
    """Rebuild the user's retrieval cache now, so their next question does not pay for it,
    and seal a new index segment when theirs has drifted, so other processes do not either
    (ADR 0026), and compile their pages. Best effort: a cold cache or a missing page only
    costs the next question some time."""
    deps = _get()
    try:
        async with user_session(deps.sessions, UUID(user_id)) as session:
            await store_index(session, deps.keyring, UUID(user_id))
        # The pages too: a capture that changed a fact dropped the pages citing it, and the
        # next turn would compile them all on the request path (report 29, G7).
        async with user_session(deps.sessions, UUID(user_id)) as session:
            await compile_pages(session, deps.keyring, UUID(user_id))
    except Exception as exc:
        log.warning("warming memory failed: %s", type(exc).__name__)


# Filing runs on the decider tier, Qwen on Groq first, whose 8,000 tokens a minute hold about
# one chat request: it waits until a minute has passed since the person's last message, so it
# does not spend the minute their next turn needs (report 45, I10), and never longer than
# QUIET_MOST_S in all while they keep talking. The wait is a workflow of its own on
# QUIET_QUEUE: asleep in the memory queue, eight people talking would hold its eight places
# and stop everyone else's captures.
QUIET_S = 60.0
QUIET_MOST_S = 180.0


@DBOS.step()
async def quiet_left(user_id: str) -> int:
    """Whole seconds until `QUIET_S` has passed since the person's last message; 0 when it
    has, and 0 when it cannot be read: filing then goes ahead rather than not at all."""
    try:
        async with user_session(_get().sessions, UUID(user_id)) as db:
            last = await db.scalar(
                select(func.max(Message.created_at)).where(
                    Message.user_id == UUID(user_id), Message.role == "user"
                )
            )
    except Exception as exc:
        log.warning("reading the quiet minute failed: %s", type(exc).__name__)
        return 0
    left = QUIET_S - (datetime.now(UTC) - last).total_seconds() if last else 0.0
    return max(math.ceil(left), 0)


@DBOS.step()
async def file_facts(user_id: str) -> int:
    """File the person's new facts under life areas (ADR 0029); `file_and_warm` builds the
    index again after it. Best effort: unfiled facts only show under "About you" until the
    next capture."""
    deps = _get()
    try:
        return await label_areas(deps.runtime, deps.sessions, deps.keyring, UUID(user_id))
    except Exception as exc:
        log.warning("filing facts failed: %s", type(exc).__name__)
        return 0


@DBOS.workflow()
async def file_when_quiet(user_id: str, event_id: str) -> int:
    """Wait for a quiet minute, then file the person's facts in their memory partition; the
    seconds waited."""
    waited = 0
    while waited < QUIET_MOST_S and (left := await quiet_left(user_id)) > 0:
        pause = min(left, math.ceil(QUIET_MOST_S) - waited)
        await DBOS.sleep_async(pause)
        waited += pause
    # An account deleted during the wait had its workflows listed and cancelled already: one
    # queued after that would outlive it.
    if await still_here(user_id):
        await _enqueue_memory(f"file-{event_id}", user_id, file_and_warm, user_id)
    return waited


@DBOS.step()
async def still_here(user_id: str) -> bool:
    async with user_session(_get().sessions, UUID(user_id)) as db:
        return await db.scalar(select(User.id).where(User.id == UUID(user_id))) is not None


@DBOS.workflow()
async def file_and_warm(user_id: str) -> None:
    await file_facts(user_id)
    await warm_memory(user_id)


@DBOS.workflow()
async def warm_only(user_id: str) -> None:
    await warm_memory(user_id)


async def enqueue_warm(user_id: UUID, turn_id: UUID | str) -> None:
    """The index and the pages rebuilt after a turn whose tools wrote memory, so the next turn
    finds them ready instead of compiling on its request path (report 48 D12)."""
    await _enqueue_memory(f"warm-{turn_id}", str(user_id), warm_only, str(user_id))


@DBOS.workflow()
async def extract_dump(user_id: str, event_id: str, timezone: str) -> str:
    try:
        status = await sort_event(user_id, event_id, timezone)
    except Exception:
        await record_failure(user_id, event_id, timezone)
        return "failed"
    if status == "done":
        # A step added to a workflow that may be in flight at a deploy goes behind a patch.
        if await DBOS.patch_async("file-facts-under-areas"):
            if await DBOS.patch_async("file-facts-when-quiet"):
                with SetWorkflowID(f"quiet-{event_id}"), _theirs(user_id):
                    await DBOS.enqueue_workflow_async(
                        QUIET_QUEUE, file_when_quiet, user_id, event_id
                    )
            else:
                await file_facts(user_id)
        await warm_memory(user_id)
    return status


def _theirs(user_id: UUID | str) -> DBOSContextSetAuth:
    """A workflow about one person is recorded as theirs (DBOS's `authenticated_user`, a user
    id and nothing else), so deleting their account finds it (`forget_workflows`)."""
    return DBOSContextSetAuth(str(user_id), None)


async def _enqueue_memory(workflow_id: str, user_id: str, func: Any, *args: str) -> None:
    with (
        SetWorkflowID(workflow_id),
        SetEnqueueOptions(queue_partition_key=user_id),
        _theirs(user_id),
    ):
        await DBOS.enqueue_workflow_async(MEMORY_QUEUE, func, *args)


def _workflow_id(event_id: UUID | str, attempt: int) -> str:
    return f"extract-{event_id}" if attempt == 1 else f"extract-{event_id}-{attempt}"


async def enqueue_extraction(
    user_id: UUID, event_id: UUID, timezone: str, *, attempt: int = 1
) -> None:
    """At most one run per event and attempt: the workflow id is derived from both."""
    await _enqueue_memory(
        _workflow_id(event_id, attempt), str(user_id), extract_dump,
        str(user_id), str(event_id), timezone,
    )  # fmt: skip


def _can_route(intimate: bool, tier: Tier = EXTRACT_TIER) -> bool:
    try:
        _get().runtime.router.model(tier, intimate=intimate)
    except NoZdrRouteError, MissingApiKeyError:
        return False
    return True


@DBOS.step()
async def find_replays() -> list[tuple[str, str, str, int]]:
    """Ids, time zone and next attempt for each extraction whose reason to stop has gone."""
    now = datetime.now(UTC)
    return [
        (str(row.user_id), str(row.event_id), row.timezone or "", row.attempts + 1)
        for row in await replayable(_get().sessions)
        if due_for_replay(row, now, _can_route)
    ]


@DBOS.workflow()
async def replay_extractions(scheduled_at: datetime, context: object) -> None:
    """Every 10 minutes: queue held and failed extractions again (#28)."""
    del scheduled_at, context
    due = await find_replays()
    for user_id, event_id, timezone, attempt in due:
        await enqueue_extraction(UUID(user_id), UUID(event_id), timezone, attempt=attempt)


@DBOS.step()
async def find_due() -> tuple[list[tuple[str, str, str]], list[tuple[str, str, str, str]]]:
    """Ids, kinds, days and times only: DBOS stores step outputs unsealed."""
    now = datetime.now(UTC)
    sessions = _get().sessions
    made = await made_rituals(sessions, now.date() - timedelta(days=2))
    rituals = [
        (str(row.user_id), kind, day.isoformat())
        for row in await roster(sessions)
        for kind, day in due_rituals(row, now)
        if (row.user_id, kind, day) not in made
    ]
    reminders = [
        (str(r.user_id), str(r.item_id), r.remind_at.isoformat(), r.timezone)
        for r in await due_reminders(sessions)
    ]
    return rituals, reminders


@DBOS.step(retries_allowed=True, max_attempts=3, interval_seconds=5.0)
async def make_ritual(user_id: str, kind: str, day: str) -> bool:
    deps = _get()
    try:
        if kind == "morning" and await _made_already(deps, user_id, kind, day):
            return False  # a second queueing of today's plan: no task row says "held" for it
        if kind == "morning":  # a task row while the plan is written (report 52 section 4)
            async with tasks.work(
                deps.sessions, deps.keyring, UUID(user_id),
                kind="plan", source="sakha", title="Your morning plan",
            ) as job:  # fmt: skip
                made = await _ritual(deps, user_id, kind, day)
                if made is None:
                    job.status = "held"  # already made today
        else:
            made = await _ritual(deps, user_id, kind, day)
    except PERMANENT:
        return False  # the account's keys are gone: retrying only holds a worker
    except Exception as exc:
        raise StepError(type(exc).__name__) from None
    return made is not None


async def _made_already(deps: Deps, user_id: str, kind: str, day: str) -> bool:
    async with user_session(deps.sessions, UUID(user_id)) as db:
        made = await db.scalar(
            select(DailyRitual.id).where(
                DailyRitual.user_id == UUID(user_id),
                DailyRitual.kind == kind,
                DailyRitual.local_day == date.fromisoformat(day),
            )
        )
    return made is not None


async def _ritual(deps: Deps, user_id: str, kind: str, day: str) -> UUID | None:
    return await run_ritual(
        deps.runtime,
        deps.sessions,
        deps.keyring,
        UUID(user_id),
        cast(RitualKind, kind),
        date.fromisoformat(day),
    )


@DBOS.workflow()
async def ritual(user_id: str, kind: str, day: str) -> bool:
    return await make_ritual(user_id, kind, day)


@DBOS.step(retries_allowed=True, max_attempts=3, interval_seconds=5.0)
async def remind(user_id: str, item_id: str, remind_at: str, timezone: str) -> bool:
    deps = _get()
    due = DueReminder(UUID(user_id), UUID(item_id), datetime.fromisoformat(remind_at), timezone)
    try:
        return await deliver_reminder(deps.sessions, deps.keyring, due)
    except PERMANENT:
        return False
    except Exception as exc:
        raise StepError(type(exc).__name__) from None


@DBOS.workflow()
async def reminder(user_id: str, item_id: str, remind_at: str, timezone: str) -> bool:
    return await remind(user_id, item_id, remind_at, timezone)


# A ritual or reminder that failed is queued again under a new id once this much time has
# passed, for as long as the roster still names it. One id for the whole day meant that a
# short database fault at seven lost that morning's plan: every later sweep was told the
# work was already done (report 29, L1). Within one slot the id still keeps a second sweep,
# as after a redeploy, from queueing the same work twice.
RETRY_SLOT = 900


@DBOS.workflow()
async def ritual_sweep(scheduled_at: datetime, context: object) -> None:
    """Every 5 minutes: queue the rituals not made yet and the reminders not delivered yet.
    The database constraints are what make either impossible to send twice."""
    del context
    slot = int(scheduled_at.timestamp() // RETRY_SLOT)
    rituals, reminders = await find_due()
    for user_id, kind, day in rituals:
        with SetWorkflowID(f"ritual-{user_id}-{kind}-{day}-{slot}"), _theirs(user_id):
            await DBOS.enqueue_workflow_async(QUEUE, ritual, user_id, kind, day)
    for user_id, item_id, remind_at, timezone in reminders:
        with SetWorkflowID(f"reminder-{item_id}-{remind_at}-{slot}"), _theirs(user_id):
            await DBOS.enqueue_workflow_async(
                QUEUE, reminder, user_id, item_id, remind_at, timezone
            )


@DBOS.step()
async def find_nights() -> list[tuple[str, str]]:
    """User ids and local days due a consolidation; nothing else leaves the database."""
    now = datetime.now(UTC)
    rows = await night_roster(_get().sessions)
    return [(str(r.user_id), day.isoformat()) for r in rows if (day := due_night(r, now))]


@DBOS.step(retries_allowed=True, max_attempts=3, interval_seconds=30.0)
async def run_night(user_id: str, day: str) -> bool:
    deps = _get()
    try:
        run = await consolidate(deps.sessions, deps.keyring, UUID(user_id), date.fromisoformat(day))
    except PERMANENT:
        # The account's keys are gone: two more tries 30 s apart held a memory slot each,
        # and eight such nights at once stopped every capture's sorting behind them.
        return False
    except Exception as exc:
        raise StepError(type(exc).__name__) from None
    return run is not None


@DBOS.step()
async def file_backlog(user_id: str) -> int:
    """File the facts no capture's filing reached (ADR 0029). Best effort, like `file_facts`."""
    deps = _get()
    try:
        return await label_backlog(deps.runtime, deps.sessions, deps.keyring, UUID(user_id))
    except Exception as exc:
        log.warning("filing the backlog failed: %s", type(exc).__name__)
        return 0


@DBOS.workflow()
async def night(user_id: str, day: str) -> bool:
    ran = await run_night(user_id, day)
    if ran:
        if await DBOS.patch_async("file-backlog-at-night"):
            await file_backlog(user_id)
        await warm_memory(user_id)
    return ran


@DBOS.workflow()
async def consolidation_sweep(scheduled_at: datetime, context: object) -> None:
    """Every 15 minutes: queue tonight's consolidation for users in their night window. A run
    that failed is queued again in the next slot, while the night window lasts: its claim
    rolled back with it, so the roster still names it (one id for the night lost the night to
    a short fault, as one id for the day lost a morning's plan, report 29 L1)."""
    del context
    slot = int(scheduled_at.timestamp() // RETRY_SLOT)
    for user_id, day in await find_nights():
        await _enqueue_memory(f"night-{user_id}-{day}-{slot}", user_id, night, user_id, day)


# WorkOS side of an account deletion: our data is already gone; the workflow input is the
# WorkOS user id and session id, which no longer lead to anything of ours.
WORKOS_FIRST_RETRY = 30.0  # seconds, doubling to WORKOS_MAX_RETRY
WORKOS_MAX_RETRY = 3600.0
WORKOS_ALERT_AFTER = 24 * 3600.0


@DBOS.step()
async def delete_in_workos(subject: str, session_id: str) -> bool:
    """True once WorkOS has no such user (deleted now, or already gone)."""
    provider = _get().provider
    with contextlib.suppress(WorkOSError):  # the session may have expired or gone with the user
        await provider.revoke(session_id)
    try:
        await provider.delete_user(subject)
    except WorkOSError:
        return False
    return True


@DBOS.step()
async def find_owed_deletions() -> list[tuple[str, str]]:
    """WorkOS user and session ids of deleted accounts whose WorkOS deletion is not queued."""
    return await owed_identity_deletions(_get().sessions)


@DBOS.step()
async def deletion_queued(subject: str) -> None:
    await identity_deletion_queued(_get().sessions, subject)


@DBOS.workflow()
async def owed_deletions(scheduled_at: datetime, context: object) -> None:
    """Every 10 minutes: queue the WorkOS deletions an account deletion left owed, when its
    request ended before it could queue them (report 29, L5). Queueing twice is harmless:
    the workflow id is derived from the WorkOS user."""
    del scheduled_at, context
    for subject, session_id in await find_owed_deletions():
        await enqueue_workos_deletion(subject, session_id)
        await deletion_queued(subject)


@DBOS.step()
async def alert_pending_deletion() -> None:
    # An error-level record is the alert; it names no user.
    log.error("a WorkOS user deletion has been pending for over 24 hours (#65)")


@DBOS.workflow()
async def forget_in_workos(subject: str, session_id: str) -> bool:
    """Retry until WorkOS confirms, with durable sleeps that survive restarts."""
    delay, waited, alerted = WORKOS_FIRST_RETRY, 0.0, False
    while not await delete_in_workos(subject, session_id):
        if waited >= WORKOS_ALERT_AFTER and not alerted:
            await alert_pending_deletion()
            alerted = True
        await DBOS.sleep_async(delay)
        waited += delay
        delay = min(delay * 2, WORKOS_MAX_RETRY)
    return True


@DBOS.step()
async def purge_expired_captures() -> int:
    return await purge_debug(_get().sessions)


@DBOS.step()
async def purge_expired_calendar_handoffs() -> int:
    async with _get().sessions.begin() as db:
        return await db.scalar(text("SELECT purge_calendar_handoffs()")) or 0


@DBOS.step()
async def purge_pending_calendar_connections() -> int:
    async with _get().sessions.begin() as db:
        return await db.scalar(text("SELECT purge_pending_calendar_connections()")) or 0


@DBOS.step()
async def purge_speech_tickets() -> int:
    async with _get().sessions.begin() as db:
        return await db.scalar(text("SELECT purge_speech_tickets()")) or 0


@DBOS.workflow()
async def debug_purge(scheduled_at: datetime, context: object) -> None:
    """Daily: delete expired debug captures, Calendar connection codes and sentences no
    stream was opened for."""
    del scheduled_at, context
    await purge_expired_captures()
    if await DBOS.patch_async("purge-calendar-handoffs"):
        await purge_expired_calendar_handoffs()
    if await DBOS.patch_async("purge-pending-calendar-connections"):
        await purge_pending_calendar_connections()
    if await DBOS.patch_async("purge-speech-tickets"):
        await purge_speech_tickets()


@DBOS.step(retries_allowed=True, max_attempts=3, interval_seconds=10.0)
async def sync_calendar(user_id: str) -> str:
    deps = _get()
    if deps.google is None:
        return "missing"
    try:
        return await calendar_sync(
            deps.sessions, deps.keyring, deps.google, UUID(user_id), webhook=deps.calendar_webhook
        )
    except PERMANENT:
        return "unreadable"  # the account's keys are gone: retrying only holds a worker
    except Exception as exc:
        raise StepError(type(exc).__name__) from None


@DBOS.workflow()
async def calendar(user_id: str) -> str:
    return await sync_calendar(user_id)


async def enqueue_calendar_sync(user_id: UUID, key: str) -> None:
    """One sync per user and key: pushes within a minute, or one sweep slot, coalesce."""
    with SetWorkflowID(f"calendar-{user_id}-{key}"), _theirs(user_id):
        await DBOS.enqueue_workflow_async(QUEUE, calendar, str(user_id))


async def enqueue_calendar_push(user_id: UUID, now: float) -> None:
    """Pushes coalesce while their sync waits in the queue. Once it has started it may have
    read the calendar before the change this push is about, so the push gets a sync of its
    own: under one id a minute, an event moved seconds after a sync stayed as it was until
    the next push or the three-hour reconcile."""
    key = f"push-{int(now // 60)}"
    waiting = await DBOS.get_workflow_status_async(f"calendar-{user_id}-{key}")
    if waiting is not None and waiting.status != "ENQUEUED":
        key = f"push-{int(now)}"  # a second's burst still becomes one sync
    await enqueue_calendar_sync(user_id, key)


@DBOS.step()
async def find_calendars() -> list[str]:
    deps = _get()
    if deps.google is None:
        return []
    now, push = datetime.now(UTC), deps.calendar_webhook is not None
    return [
        str(r.user_id) for r in await calendar_roster(deps.sessions) if due_sync(r, now, push=push)
    ]


@DBOS.workflow()
async def calendar_sweep(scheduled_at: datetime, context: object) -> None:
    """Every 30 minutes: reconcile calendars and renew push channels before they expire."""
    del context
    slot = int(scheduled_at.timestamp() // 1800)
    for user_id in await find_calendars():
        await enqueue_calendar_sync(UUID(user_id), f"sweep-{slot}")


def _the_uploads_try() -> bool:
    return (DBOS.workflow_id or "").endswith("-added")  # `enqueue_picture`'s key


@DBOS.step()
async def read_kept_picture(user_id: str, attachment_id: str) -> str:
    """One try, with no retry of its own: a try can cost a day's scarce tokens, and the
    hourly sweep asks again for what is still unread."""
    deps = _get()
    blobs = deps.blobs
    if blobs is None or not _can_route(True, READ_TIER):
        return "waiting"
    who, which = UUID(user_id), UUID(attachment_id)

    async def read() -> str:
        return await read_picture(deps.runtime, deps.sessions, deps.keyring, blobs, who, which)

    try:
        async with user_session(deps.sessions, who) as db:
            if not await still_unread(db, which):  # gone, or read by another try
                return "skipped"
        # The screens show the upload's own try; the hourly sweep's tries again open no row
        # each, or a picture no route could read left one for every hour of its day.
        if not _the_uploads_try():
            return await read()
        async with tasks.work(
            deps.sessions, deps.keyring, who,
            kind="read", source="chat", title="The picture you sent",
        ) as job:  # fmt: skip
            outcome = await read()
            if outcome == "skipped":  # read meanwhile by another try
                job.status = "held"
    except Exception as exc:
        raise StepError(type(exc).__name__) from None
    return outcome


@DBOS.workflow()
async def picture(user_id: str, attachment_id: str) -> str:
    return await read_kept_picture(user_id, attachment_id)


async def enqueue_picture(user_id: UUID, attachment_id: UUID, key: str = "added") -> None:
    """One reading per picture and key: the upload's, or one sweep slot's."""
    with SetWorkflowID(f"picture-{attachment_id}-{key}"), _theirs(user_id):
        await DBOS.enqueue_workflow_async(QUEUE, picture, str(user_id), str(attachment_id))


@DBOS.step()
async def find_pictures() -> list[tuple[str, str]]:
    deps = _get()
    if deps.blobs is None or not _can_route(True, READ_TIER):
        return []
    return [(str(user), str(one)) for user, one in await unread_pictures(deps.sessions)]


@DBOS.workflow()
async def picture_sweep(scheduled_at: datetime, context: object) -> None:
    """Every hour: read the pictures a queueing that failed or a busy model left unread."""
    del context
    slot = int(scheduled_at.timestamp() // 3600)
    for user_id, attachment_id in await find_pictures():
        await enqueue_picture(UUID(user_id), UUID(attachment_id), f"sweep-{slot}")


@DBOS.step()
async def retire_ledger() -> int:
    async with _get().sessions() as db:
        retired = await db.scalar(text("SELECT retire_old_ledger()"))
        await db.commit()
    return retired or 0


@DBOS.step()
async def purge_attempts() -> int:
    async with _get().sessions() as db:
        gone = await db.execute(
            text("DELETE FROM provider_attempts WHERE at < now() - :kept RETURNING 1"),
            {"kept": ATTEMPTS_KEPT},
        )
        # Voice timings (migration 0058) are kept as long as attempts.
        await db.execute(
            text("DELETE FROM voice_timings WHERE at < now() - :kept"), {"kept": ATTEMPTS_KEPT}
        )
        await db.commit()
    return len(gone.all())


@DBOS.step()
async def remove_orphaned_blobs() -> tuple[int, int, int]:
    deps = _get()
    if deps.blobs is None:
        return 0, 0, 0
    try:
        counts = await sweep_blobs(deps.sessions, deps.blobs, apply=True)
        # In the same step, so the workflow's steps are unchanged: the records of what people
        # deleted, past any backup, which the writes no longer prune (backlog B6).
        now = datetime.now(UTC)
        await asyncio.to_thread(erasures.prune, deps.blobs, now)
        await asyncio.to_thread(undone.prune, deps.blobs, now)
    except Exception as exc:
        raise StepError(type(exc).__name__) from None
    return counts.scanned, counts.orphaned, counts.deleted


@DBOS.workflow()
async def blob_sweep(scheduled_at: datetime, context: object) -> None:
    """Daily: remove uploaded files that no attachment row names after the grace period."""
    del scheduled_at, context
    await remove_orphaned_blobs()


# A finished workflow's record keeps its id and inputs in schema `dbos`: ids only, but ids
# that name a user, and they stayed for ever, also after the account was deleted (report 19
# row 15). Thirty days is the horizon backups already set for a deletion to be complete
# (ADR 0017), and longer than anything looks back for a once-only key: the unanswered sweep
# looks back a day, and rituals and nights are also held by constraints in our own tables.
WORKFLOWS_KEPT = timedelta(days=30)
PURGE_BATCH = 1000
PURGE_BATCHES = 100  # a day's most; the schedules alone finish about 900 workflows a day


async def purge_workflows() -> int:
    """Delete the records of workflows that finished more than `WORKFLOWS_KEPT` ago; how
    many went. Run from a workflow, each call is a step of its own."""
    before = (datetime.now(UTC) - WORKFLOWS_KEPT).isoformat()
    old = await DBOS.list_workflows_async(
        completed_before=before, limit=PURGE_BATCH, load_input=False, load_output=False
    )
    if old:
        await DBOS.delete_workflows_async([w.workflow_id for w in old])
    return len(old)


@DBOS.workflow()
async def ledger_retention(scheduled_at: datetime, context: object) -> None:
    """Daily: ledger rows older than 13 months become totals with no user in them (#71),
    provider attempts older than 30 days go (migration 0022), and so do the records of
    workflows that finished more than 30 days ago."""
    del scheduled_at, context
    await retire_ledger()
    await purge_attempts()
    if await DBOS.patch_async("purge-old-workflows"):
        gone = await purge_workflows()
        # One batch a day fell behind as soon as a day finished more than a batch: the
        # records then grew without end, the ids of deleted accounts among them.
        if await DBOS.patch_async("purge-until-through"):
            for _ in range(PURGE_BATCHES - 1):
                if gone < PURGE_BATCH:
                    break
                gone = await purge_workflows()


@DBOS.step()
async def check_providers() -> int:
    deps = _get()
    async with deps.sessions() as db:
        endpoints, slots = await health(db, deps.runtime.registry)
    found = alerts(endpoints, slots)
    for line in found:  # endpoints and slot numbers, no user
        log.warning("provider watch: %s", line)
    await _tell("provider watch", found)
    return len(found)


@DBOS.step()
async def check_levels() -> int:
    async with _get().sessions() as db:
        found = await levels(db)
    below = [level for level in found if level.below]
    lines = [line.strip() for line in level_lines(below, 24)[1:]]  # counts only, never a user
    for line in lines:
        log.warning("service level: %s", line)
    await _tell("service level", lines)
    return len(below)


async def _tell(watch: str, lines: list[str]) -> None:
    """One alert for a watch's findings, and not again while it goes on finding the same ones
    (`alerting.GAP_S`); a finding of a new kind goes out at once. A finding's kind is its line
    with the figures taken out, which change every hour."""
    alerts = _get().alerts
    if alerts is not None and lines:
        kinds = [f"{watch}: {re.sub(r'[0-9]+', '#', line)}" for line in lines]
        await alerts.tell("\n".join([f"{watch}:", *lines]), keys=kinds)


@DBOS.workflow()
async def provider_watch(scheduled_at: datetime, context: object) -> None:
    """Hourly: the `python -m pa_sakha_core.ops health --check` and `levels --check` alerts,
    as log warnings."""
    del scheduled_at, context
    try:
        await check_providers()
        if await DBOS.patch_async("service-levels"):
            await check_levels()
    except Exception as exc:
        # DBOS logs it under its own logger, which reaches nobody: a watch that cannot look
        # says so where alerts are read.
        log.error("the provider watch failed: %s", type(exc).__name__)
        raise


@DBOS.step()
async def try_late_answer(user_id: str, timezone: str) -> str:
    """ "answered", "waiting" (every model still busy) or "gone" (nothing waits any more)."""
    deps = _get()
    try:
        result = await answer_held(
            deps.runtime, deps.sessions, deps.keyring, UUID(user_id), timezone
        )
    except Exception as exc:
        raise StepError(type(exc).__name__) from None
    if result is None:
        return "gone"
    return "waiting" if result.held else "answered"


@DBOS.workflow()
async def late_answer(user_id: str, timezone: str) -> str:
    """A chat message held because every model was busy gets its answer when one is free;
    the reply lands in the conversation as a late message."""
    outcome = "waiting"
    try:
        for _ in range(LATE_TRIES):
            await DBOS.sleep_async(LATE_EVERY)
            outcome = await try_late_answer(user_id, timezone)
            if outcome != "waiting":
                break
    except Exception:  # the answer itself broke: said so, as when the tries run out
        outcome = "failed"
    if outcome in ("waiting", "failed") and await DBOS.patch_async("held-last-word"):
        # The tries are over or broke: said, never left silent (A-109).
        await tell_gave_up(user_id, outcome)
    return outcome


@DBOS.step()
async def tell_lost(user_id: str, message_id: str = "") -> None:
    """The last word on a message that could not be answered: said once, never left silent,
    and only while it is the message waiting (`say_lost`'s `only`)."""
    deps = _get()
    only = UUID(message_id) if message_id else None
    await say_lost(deps.sessions, deps.keyring, UUID(user_id), only=only)


@DBOS.step()
async def tell_gave_up(user_id: str, outcome: str = "waiting") -> None:
    """The last word on a held message whose tries are over ("waiting"), or broke ("failed").
    A message held later than this workflow's own has tries of its own left and is not told
    yet."""
    deps = _get()
    if outcome == "failed":
        await say_lost(
            deps.sessions, deps.keyring, UUID(user_id), held_for=timedelta(0), words=LOST
        )
    else:
        await say_lost(deps.sessions, deps.keyring, UUID(user_id), held_for=HELD_FOR)


def _message_of_this_workflow() -> str:
    """The message a workflow under `turn-<id>` or `cut-off-<id>` answers; "" for another."""
    workflow_id = DBOS.workflow_id or ""
    for prefix in ("turn-", "cut-off-"):
        if workflow_id.startswith(prefix):
            return workflow_id.removeprefix(prefix)
    return ""


@DBOS.workflow()
async def finish_turn(user_id: str, timezone: str) -> str:
    """A message that got no reply at all, because the process that took it died, is answered
    now (ADR 0030); if every model is busy it is tried again like a held one. The workflow
    runs once for a message, so it always ends with something said: the answer, or that the
    message was lost."""
    outcome = "waiting"
    try:
        outcome = await try_late_answer(user_id, timezone)
        for _ in range(LATE_TRIES):
            if outcome != "waiting":
                break
            await DBOS.sleep_async(LATE_EVERY)
            outcome = await try_late_answer(user_id, timezone)
    except Exception:  # the answer itself failed again: say so rather than nothing
        outcome = "failed"
    if outcome in ("waiting", "failed"):
        await tell_lost(user_id, _message_of_this_workflow())
    return outcome


@DBOS.step()
async def find_unanswered() -> list[tuple[str, str, str]]:
    """User, message and time zone of each message nobody answered: ids only."""
    return [
        (str(row.user_id), str(row.message_id), row.timezone or "UTC")
        for row in await unanswered(_get().sessions)
    ]


@DBOS.workflow()
async def unanswered_sweep(scheduled_at: datetime, context: object) -> None:
    """Every 5 minutes: finish the turns a crash or a deploy cut short. The workflow id is the
    message's, so two sweeps, or two instances, start one answer."""
    del scheduled_at, context
    for user_id, message_id, timezone in await find_unanswered():
        try:
            with SetWorkflowID(f"turn-{message_id}"), _theirs(user_id):
                await DBOS.enqueue_workflow_async(WAIT_QUEUE, finish_turn, user_id, timezone)
        except DBOSConflictingWorkflowError:
            pass  # a task owns the message under the same id (`enqueue_task`) and answers it
        except Exception as exc:  # one message's trouble never leaves the rest unanswered
            log.error("an unanswered message was not queued: %s", type(exc).__name__)


@DBOS.step()
async def try_answer_of(user_id: str, message_id: str, timezone: str) -> str:
    """As `try_late_answer`, for one message and without the sweep's wait: the caller knows
    its turn is not running."""
    deps = _get()
    try:
        result = await answer_held(
            deps.runtime, deps.sessions, deps.keyring, UUID(user_id), timezone,
            only=UUID(message_id),
        )  # fmt: skip
    except Exception as exc:
        raise StepError(type(exc).__name__) from None
    if result is None:
        return "gone"
    return "waiting" if result.held else "answered"


@DBOS.workflow()
async def finish_cut_off(user_id: str, message_id: str, timezone: str) -> str:
    """A message whose process died before it replied is answered as soon as another
    process sees that, where the sweep would come to it minutes later. Ends as
    `finish_turn` does: with the answer, or with the person told it was lost."""
    outcome = "waiting"
    try:
        outcome = await try_answer_of(user_id, message_id, timezone)
        for _ in range(LATE_TRIES):
            if outcome != "waiting":
                break
            await DBOS.sleep_async(LATE_EVERY)
            outcome = await try_answer_of(user_id, message_id, timezone)
    except Exception:
        outcome = "failed"
    if outcome in ("waiting", "failed"):
        await tell_lost(user_id, _message_of_this_workflow())
    return outcome


@DBOS.step()
async def try_task(user_id: str, task_id: str, timezone: str) -> str:
    """The task's turn on the message it answers: "answered", "waiting" (every model busy)
    or "gone" (the task or its message is no longer there). The reply is a `chat:task`
    message naming that message, and it lands in the person's open Talk sessions here."""
    deps = _get()
    who, which = UUID(user_id), UUID(task_id)
    async with user_session(deps.sessions, who) as db:
        task = await tasks.task_of(db, deps.keyring, who, which)
        if task is None or task.status not in ("queued", "running") or task.turn_id is None:
            return "gone"
        await tasks.mark(db, who, which, "running")
    said = await said_text(deps.sessions, deps.keyring, who, task.turn_id)
    if said is None:
        async with user_session(deps.sessions, who) as db:
            await tasks.finish(db, deps.keyring, who, which, "failed")
        return "gone"
    try:
        async with answering_alone(deps.sessions, task.turn_id) as alone:
            if not alone:  # another late turn has the message (`chat.answering_alone`)
                return "waiting"
            result = await take_turn(
                deps.runtime, deps.sessions, deps.keyring, who, said.text, timezone,
                late=True, tainted=task.tainted or said.tainted, turn_id=task.turn_id,
                spoken=task.source == "talk", task=True,
                provider_data=bool(said.provider_data),
            )  # fmt: skip
    except Exception as exc:
        log.error("a task's turn failed: %s", type(exc).__name__)
        async with user_session(deps.sessions, who) as db:
            await tasks.finish(db, deps.keyring, who, which, "failed")
        raise StepError(type(exc).__name__) from None
    if result.held:
        return "waiting"
    async with user_session(deps.sessions, who) as db:
        reply = await reply_to(db, who, task.turn_id)
        status = "needs_approval" if result.approvals else "done"
        await tasks.finish(db, deps.keyring, who, which, status, reply_id=reply, say=result.reply)
    if deps.land is not None:
        try:
            await deps.land(who, result, said.text)
        except Exception as exc:
            log.warning("a task's result did not reach Talk: %s", type(exc).__name__)
    return "answered"


@DBOS.step()
async def give_up_task(user_id: str, task_id: str) -> None:
    async with user_session(_get().sessions, UUID(user_id)) as db:
        await tasks.finish(db, _get().keyring, UUID(user_id), UUID(task_id), "held")


@DBOS.workflow()
async def run_task(user_id: str, task_id: str, timezone: str) -> str:
    """A turn queued as a task (`tasks.open_task`): run when its place in the person's queue
    comes, tried again as a held message is when every model is busy, and marked held when
    none came free. The workflow's id is the message's (`turn-<message id>`), so the sweep
    for unanswered messages, which queues a late answer under the same id, starts no second
    answer to it."""
    outcome = "waiting"
    try:
        outcome = await try_task(user_id, task_id, timezone)
        for _ in range(LATE_TRIES):
            if outcome != "waiting":
                break
            await DBOS.sleep_async(LATE_EVERY)
            outcome = await try_task(user_id, task_id, timezone)
    except Exception:
        outcome = "failed"
    if outcome == "waiting":
        await give_up_task(user_id, task_id)
    if outcome in ("waiting", "failed"):
        await tell_lost(user_id, _message_of_this_workflow())
    return outcome


async def enqueue_task(user_id: UUID, task_id: UUID, message_id: UUID, timezone: str) -> str:
    """A task queued once for its message, in the person's partition of `TASK_QUEUE`: the
    workflow's id."""
    workflow_id = f"turn-{message_id}"
    with (
        SetWorkflowID(workflow_id),
        SetEnqueueOptions(queue_partition_key=str(user_id)),
        _theirs(user_id),
    ):
        await DBOS.enqueue_workflow_async(
            TASK_QUEUE, run_task, str(user_id), str(task_id), timezone
        )
    return workflow_id


async def answer_cut_off(alive: Alive) -> int:
    """At each look for a dead process's work: the messages one took and never answered
    are queued for their answer, once each; how many were found."""
    left = await cut_off(_get().sessions, alive.executor_id)
    dead = await alive.dead({one.taken_by for one in left})
    mine = [one for one in left if one.taken_by in dead]
    for one in mine:
        with SetWorkflowID(f"cut-off-{one.message_id}"), _theirs(one.user_id):
            await DBOS.enqueue_workflow_async(
                WAIT_QUEUE, finish_cut_off,
                str(one.user_id), str(one.message_id), one.timezone or "UTC",
            )  # fmt: skip
    return len(mine)


# A person's chat is read into memory a stretch at a time, once they have been quiet this long
# (replan 2.1), as Talk's is.
STRETCH_QUIET_S = 600


@DBOS.step()
async def newest_unread(user_id: str) -> str | None:
    """The person's newest message still to be read, if any."""
    async with user_session(_get().sessions, UUID(user_id)) as db:
        newest = await db.scalar(
            select(Message.id)
            .where(Message.user_id == UUID(user_id), Message.to_read)
            .order_by(Message.created_at.desc(), Message.id.desc())
            .limit(1)
        )
    return str(newest) if newest else None


@DBOS.step()
async def read_stretch(user_id: str, timezone: str) -> str | None:
    """What the person said since their stretch was last read, as one capture."""
    deps = _get()
    capture = await keep_spoken(deps.sessions, deps.keyring, UUID(user_id), timezone, source=CHAT)
    return str(capture) if capture else None


@DBOS.workflow()
async def read_when_quiet(user_id: str, message_id: str, timezone: str) -> str:
    """Once the person has been quiet `STRETCH_QUIET_S` after `message_id`, read what they said
    in that sitting into memory as one capture; a message they sent later has its own wait,
    which reads it instead. Safe twice at once: the stretch's rows are taken once."""
    await DBOS.sleep_async(STRETCH_QUIET_S)
    newest = await newest_unread(user_id)
    if newest is None:
        return "read"  # by Talk, or by a wait that ran before this one
    if newest != message_id:
        return "later"  # said more since: that message's wait reads the stretch
    if not await still_here(user_id):
        return "gone"
    capture = await read_stretch(user_id, timezone)
    if capture is None:
        return "short"
    await enqueue_extraction(UUID(user_id), UUID(capture), timezone)
    return "queued"


async def enqueue_stretch(user_id: UUID, message_id: UUID, timezone: str) -> None:
    """The wait for one message; its id is the message's, so it is queued once."""
    with SetWorkflowID(f"stretch-{message_id}"), _theirs(user_id):
        await DBOS.enqueue_workflow_async(
            STRETCH_QUEUE, read_when_quiet, str(user_id), str(message_id), timezone
        )


@DBOS.step()
async def read_talk_stretch(user_id: str, timezone: str) -> str | None:
    """As `read_stretch`, for words said in Talk, read as Talk's are (`dump.extract.TALK`)."""
    deps = _get()
    capture = await keep_spoken(deps.sessions, deps.keyring, UUID(user_id), timezone)
    return str(capture) if capture else None


@DBOS.workflow()
async def read_talk_when_quiet(user_id: str, message_id: str, timezone: str) -> str:
    """`read_when_quiet` for something said in Talk that its front answered: the session
    reads its words itself, but one whose process stopped (a restart, a deploy) left them
    waiting until the person opened Talk again, maybe never (report 49 section 5.6)."""
    await DBOS.sleep_async(STRETCH_QUIET_S)
    newest = await newest_unread(user_id)
    if newest is None:
        return "read"  # by the session, as it usually is
    if newest != message_id:
        return "later"
    if not await still_here(user_id):
        return "gone"
    capture = await read_talk_stretch(user_id, timezone)
    if capture is None:
        return "short"
    await enqueue_extraction(UUID(user_id), UUID(capture), timezone)
    return "queued"


async def enqueue_talk_stretch(user_id: UUID, message_id: UUID, timezone: str) -> None:
    """The wait for one thing said in Talk, queued once, as `enqueue_stretch`."""
    with SetWorkflowID(f"talk-stretch-{message_id}"), _theirs(user_id):
        await DBOS.enqueue_workflow_async(
            STRETCH_QUEUE, read_talk_when_quiet, str(user_id), str(message_id), timezone
        )


async def enqueue_late_answer(user_id: UUID, timezone: str, key: str) -> None:
    """One late answer per user and key: several held messages in a minute share one."""
    with SetWorkflowID(f"late-{user_id}-{key}"), _theirs(user_id):
        await DBOS.enqueue_workflow_async(WAIT_QUEUE, late_answer, str(user_id), timezone)


# What a workflow can still be doing; anything else has stopped and only its record is left.
_UNDER_WAY = ("ENQUEUED", "PENDING", "DELAYED")


async def forget_workflows(user_id: UUID) -> int:
    """At account deletion: the person's workflows that are still to run are cancelled, and
    the records of those that had stopped or not started are deleted, so their own workflow
    records leave schema `dbos` with the account rather than `WORKFLOWS_KEPT` later. One
    running at that moment is cancelled at its next step and its record is left to the
    purge: deleting it under a step that is still working makes DBOS fail to write the
    step's result. Not reached here, and left to the purge too: the sweeps' own records,
    whose step outputs list the user ids they queued. Returns how many records went."""
    theirs = str(user_id)
    mine = await DBOS.list_workflows_async(user=theirs, load_input=False, load_output=False)
    under_way = [w.workflow_id for w in mine if w.status in _UNDER_WAY]
    if under_way:
        await DBOS.cancel_workflows_async(under_way)
    # Cancelling marks a running one as cancelled at once; it was running if either list
    # saw it so (one may have started between the two).
    after = await DBOS.list_workflows_async(user=theirs, load_input=False, load_output=False)
    running = {w.workflow_id for w in [*mine, *after] if w.status == "PENDING"}
    stopped = [w.workflow_id for w in after if w.workflow_id not in running]
    if stopped:
        await DBOS.delete_workflows_async(stopped)
    return len(stopped)


async def forget_owner(user_id: UUID) -> None:
    """`forget_workflows` from a deletion request: the account is already gone, so a fault
    here is logged and left to the 30-day purge, never answered as a failed deletion."""
    if not running():
        return
    try:
        await forget_workflows(user_id)
    except Exception as exc:
        log.warning("deleted account's workflows left to the purge: %s", type(exc).__name__)


async def enqueue_workos_deletion(subject: str, session_id: str) -> None:
    """Once per WorkOS user: the workflow id is derived from the subject."""
    with SetWorkflowID(f"workos-delete-{subject}"):
        await DBOS.enqueue_workflow_async(WAIT_QUEUE, forget_in_workos, subject, session_id)


async def start(settings: Settings, deps: Deps, *, polling_interval_sec: float = 1.0) -> None:
    """Launch DBOS on the application database (schema `dbos`, as the database owner)."""
    global _deps, _alive
    _deps = deps
    # Under an id of its own, and seen to be alive before anything runs under it: with the
    # id every process shares by default, one that starts takes the running work of the
    # others as left behind (`alive`).
    _alive = Alive(settings.database_url, answer_cut_off)
    await _alive.hold()
    run_as(_alive.executor_id)
    DBOS(
        config={
            "name": "pa-sakha",
            "executor_id": _alive.executor_id,
            "system_database_url": settings.database_url,
            "sys_db_pool_size": settings.database_dbos_pool_size,
            "dbos_system_schema": "dbos",
            "log_level": "WARNING",
            # One fixed application version (ADR 0030). The default names the version after
            # a hash of the workflow code and recovers only that version's work, so any edit
            # here would strand what was in flight at the deploy. The price: a change to
            # the steps of an existing workflow goes behind `DBOS.patch_async`.
            "enable_patching": True,
        }
    )
    DBOS.launch()
    await DBOS.register_queue_async(
        QUEUE, worker_concurrency=8, polling_interval_sec=polling_interval_sec
    )
    await DBOS.register_queue_async(
        WAIT_QUEUE, worker_concurrency=200, polling_interval_sec=polling_interval_sec
    )
    await DBOS.register_queue_async(
        QUIET_QUEUE, worker_concurrency=1000, polling_interval_sec=polling_interval_sec
    )
    await DBOS.register_queue_async(
        STRETCH_QUEUE, worker_concurrency=2000, polling_interval_sec=polling_interval_sec
    )
    await DBOS.register_queue_async(
        MEMORY_QUEUE,
        worker_concurrency=8,
        partition_concurrency=1,
        polling_interval_sec=polling_interval_sec,
    )
    await DBOS.register_queue_async(
        TASK_QUEUE,
        worker_concurrency=8,
        partition_concurrency=2,
        polling_interval_sec=polling_interval_sec,
    )
    await DBOS.apply_schedules_async(
        [
            {
                "schedule_name": "replay-extractions",
                "workflow_fn": replay_extractions,
                "schedule": REPLAY_EVERY,
            },
            {
                "schedule_name": "ritual-sweep",
                "workflow_fn": ritual_sweep,
                "schedule": RITUALS_EVERY,
            },
            {
                "schedule_name": "consolidation-sweep",
                "workflow_fn": consolidation_sweep,
                "schedule": NIGHTS_EVERY,
            },
            {
                "schedule_name": "debug-capture-purge",
                "workflow_fn": debug_purge,
                "schedule": PURGE_EVERY,
            },
            {
                "schedule_name": "calendar-sweep",
                "workflow_fn": calendar_sweep,
                "schedule": CALENDAR_EVERY,
            },
            {
                "schedule_name": "ledger-retention",
                "workflow_fn": ledger_retention,
                "schedule": LEDGER_EVERY,
            },
            {
                "schedule_name": "blob-sweep",
                "workflow_fn": blob_sweep,
                "schedule": BLOBS_EVERY,
            },
            {
                "schedule_name": "unanswered-turns",
                "workflow_fn": unanswered_sweep,
                "schedule": UNANSWERED_EVERY,
            },
            {
                "schedule_name": "picture-sweep",
                "workflow_fn": picture_sweep,
                "schedule": PICTURES_EVERY,
            },
            {
                "schedule_name": "owed-deletions",
                "workflow_fn": owed_deletions,
                "schedule": REPLAY_EVERY,
            },
            {
                "schedule_name": "provider-watch",
                "workflow_fn": provider_watch,
                "schedule": WATCH_EVERY,
            },
        ]
    )
    _alive.watch()  # at once, which takes up what the process before this one left


def running() -> bool:
    """Started, and still holding this process's lock as far as it knows (`Alive.well`)."""
    return _deps is not None and (_alive is None or _alive.well())


async def stop() -> None:
    global _deps, _alive
    # In this order: no more looks for others' work, then this process's own work stopped,
    # and only then its lock let go, or another process would take up work still running.
    if _alive is not None:
        await _alive.stop_watching()
    DBOS.destroy()
    if _alive is not None:
        await _alive.close()
    run_as(None)
    _deps, _alive = None, None
    # DBOS made its thread pool the loop's default executor and has just shut it down.
    asyncio.get_running_loop().set_default_executor(ThreadPoolExecutor())
