"""Durable workflows on DBOS (ADR 0005): the brain dump warm path (#28).

DBOS checkpoints workflow inputs, step outputs and step errors in its own `dbos` schema,
unsealed and outside crypto-shred. So workflows take ids and a time zone only, steps return a
status code, and step errors are replaced by their type name before DBOS stores them.
"""

import asyncio
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID

from dbos import DBOS, SetWorkflowID
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from pa_sakha_core.db.keyring import Keyring
from pa_sakha_core.dump.extract import (
    EXTRACT_TIER,
    due_for_replay,
    extract_event,
    record_status,
    replayable,
)
from pa_sakha_core.llm.router import MissingApiKeyError, NoZdrRouteError
from pa_sakha_core.llm.runtime import LlmRuntime
from pa_sakha_core.settings import Settings

QUEUE = "extract"
REPLAY_EVERY = "0 */10 * * * *"  # cron with seconds: every 10 minutes


class StepError(RuntimeError):
    """A step failed; carries the original exception's type name and nothing else."""


@dataclass(frozen=True)
class Deps:
    runtime: LlmRuntime
    sessions: async_sessionmaker[AsyncSession]
    keyring: Keyring


_deps: Deps | None = None


def _get() -> Deps:
    if _deps is None:
        raise RuntimeError("workflows are not started")
    return _deps


@DBOS.step(retries_allowed=True, max_attempts=3, interval_seconds=2.0)
async def sort_event(user_id: str, event_id: str, timezone: str) -> str:
    deps = _get()
    try:
        result = await extract_event(
            deps.runtime, deps.sessions, deps.keyring, UUID(user_id), UUID(event_id), timezone
        )
    except Exception as exc:
        raise StepError(type(exc).__name__) from None
    return result.status


@DBOS.step()
async def record_failure(user_id: str, event_id: str, timezone: str) -> None:
    deps = _get()
    await record_status(deps.sessions, UUID(user_id), UUID(event_id), "failed", "error", timezone)


@DBOS.workflow()
async def extract_dump(user_id: str, event_id: str, timezone: str) -> str:
    try:
        return await sort_event(user_id, event_id, timezone)
    except Exception:
        await record_failure(user_id, event_id, timezone)
        return "failed"


def _workflow_id(event_id: UUID | str, attempt: int) -> str:
    return f"extract-{event_id}" if attempt == 1 else f"extract-{event_id}-{attempt}"


async def enqueue_extraction(
    user_id: UUID, event_id: UUID, timezone: str, *, attempt: int = 1
) -> None:
    """At most one run per event and attempt: the workflow id is derived from both."""
    with SetWorkflowID(_workflow_id(event_id, attempt)):
        await DBOS.enqueue_workflow_async(
            QUEUE, extract_dump, str(user_id), str(event_id), timezone
        )


def _can_route(intimate: bool) -> bool:
    try:
        _get().runtime.router.model(EXTRACT_TIER, intimate=intimate)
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


async def start(settings: Settings, deps: Deps, *, polling_interval_sec: float = 1.0) -> None:
    """Launch DBOS on the application database (schema `dbos`, as the database owner)."""
    global _deps
    _deps = deps
    DBOS(
        config={
            "name": "pa-sakha",
            "system_database_url": settings.database_url,
            "dbos_system_schema": "dbos",
            "log_level": "WARNING",
        }
    )
    DBOS.launch()
    await DBOS.register_queue_async(
        QUEUE, worker_concurrency=8, polling_interval_sec=polling_interval_sec
    )
    await DBOS.apply_schedules_async(
        [
            {
                "schedule_name": "replay-extractions",
                "workflow_fn": replay_extractions,
                "schedule": REPLAY_EVERY,
            }
        ]
    )


def stop() -> None:
    global _deps
    DBOS.destroy()
    _deps = None
    # DBOS made its thread pool the loop's default executor and has just shut it down.
    asyncio.get_running_loop().set_default_executor(ThreadPoolExecutor())
