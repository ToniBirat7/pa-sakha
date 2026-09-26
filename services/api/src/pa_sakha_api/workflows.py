"""Durable workflows on DBOS (ADR 0005): the brain dump warm path (#28).

DBOS checkpoints workflow inputs, step outputs and step errors in its own `dbos` schema,
unsealed and outside crypto-shred. So workflows take ids and a time zone only, steps return a
status code, and step errors are replaced by their type name before DBOS stores them.
"""

import asyncio
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from uuid import UUID

from dbos import DBOS, SetWorkflowID
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from pa_sakha_core.db.keyring import Keyring
from pa_sakha_core.dump.extract import extract_event, record_status
from pa_sakha_core.llm.runtime import LlmRuntime
from pa_sakha_core.settings import Settings

QUEUE = "extract"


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
async def record_failure(user_id: str, event_id: str) -> None:
    deps = _get()
    await record_status(deps.sessions, UUID(user_id), UUID(event_id), "failed", "error")


@DBOS.workflow()
async def extract_dump(user_id: str, event_id: str, timezone: str) -> str:
    try:
        return await sort_event(user_id, event_id, timezone)
    except Exception:
        await record_failure(user_id, event_id)
        return "failed"


async def enqueue_extraction(user_id: UUID, event_id: UUID, timezone: str) -> None:
    """At most one extraction per event: the workflow id is derived from the event id."""
    with SetWorkflowID(f"extract-{event_id}"):
        await DBOS.enqueue_workflow_async(
            QUEUE, extract_dump, str(user_id), str(event_id), timezone
        )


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


def stop() -> None:
    global _deps
    DBOS.destroy()
    _deps = None
    # DBOS made its thread pool the loop's default executor and has just shut it down.
    asyncio.get_running_loop().set_default_executor(ThreadPoolExecutor())
