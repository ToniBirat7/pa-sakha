"""Which API processes are alive, so the work a dead one left is taken up and no other is.

DBOS takes up at its start every workflow left running under its own executor id, and gives
every process the same id unless told otherwise. One process alone is served well by that. A
second one starting beside it (a deploy that overlaps, a second task) would take the first
one's running workflows as left behind and run each again while it was still going: measured
on 2026-10-11, eight captures in flight were sorted twice and six people had a task twice
(report 28 section 12.6).

So each process runs under an id of its own and holds a Postgres advisory lock named after
it, on a connection it keeps open: the lock is gone the moment the process is, with no clock
to trust. `take_over` asks, for every other id that has work running, whether its lock is
free; if it is, that process is dead and its work goes back on the queue.

A process whose connection dropped holds no lock until it has one again (`EVERY` at most),
and in that time another may take up work it is still doing. Work is therefore still written
to be safe when run twice at once. When the database itself fails over every process loses
its lock together, so a process that has just got its own back takes nothing at that look.
"""

import asyncio
import logging
import time
from collections.abc import Awaitable, Callable, Iterable
from contextlib import suppress
from uuid import uuid4

from dbos import DBOS
from sqlalchemy import func, select, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine, create_async_engine
from sqlalchemy.pool import NullPool

from pa_sakha_core.turn import lock_key

log = logging.getLogger(__name__)

EVERY = 30.0  # seconds between looks for work a dead process left
# A look this long ago means the watcher, or every way it has of taking its lock again, has
# failed: the process no longer knows that it holds its lock, and stops taking traffic.
LATE = 3 * EVERY

_OTHERS = text(
    "SELECT DISTINCT executor_id FROM dbos.workflow_status "
    "WHERE status = 'PENDING' AND executor_id <> :me"
)


class Alive:
    def __init__(
        self, database_url: str, also: Callable[[Alive], Awaitable[int]] | None = None
    ) -> None:
        self.executor_id = str(uuid4())
        self._also = also  # what else of a dead process's is taken up at each look
        self._engine: AsyncEngine = create_async_engine(
            database_url, poolclass=NullPool, isolation_level="AUTOCOMMIT"
        )
        self._held: AsyncConnection | None = None
        self._was_held = False
        self._watch: asyncio.Task[None] | None = None
        self._looked = 0.0  # when a look last ended well

    async def hold(self) -> AsyncConnection:
        """The connection that holds this process's lock, opened and locked again when it
        was lost. Called before DBOS starts anything under this id."""
        if self._held is not None:
            try:
                await self._held.execute(select(1))
            except DBAPIError:
                log.warning("the connection holding this process's lock was lost")
                lost, self._held = self._held, None
                with suppress(DBAPIError):
                    await lost.close()
            else:
                return self._held
        held = await self._engine.connect()
        try:
            await held.execute(select(func.pg_advisory_lock(lock_key(self.executor_id))))
        except BaseException:
            await held.close()
            raise
        self._held, self._was_held = held, True
        return held

    async def take_over(self) -> int:
        """Put the work of dead processes back on the queue; how many workflows that was."""
        before, had_one = self._held, self._was_held
        held = await self.hold()
        if had_one and held is not before:
            # Whatever took this process's connection (a database that failed over) took
            # the others' too, and each has its lock again only at its next look: to this
            # one they would all seem dead, with their work still running.
            return 0
        taken = 0
        others = (await held.scalars(_OTHERS, {"me": self.executor_id})).all()
        for other in await self.dead(others):
            # DBOS's own recovery, the call its admin server makes for a dead executor. Safe
            # when two processes get here for the same one: a workflow is put back only
            # while it is still running under the dead id.
            handles = await asyncio.to_thread(
                DBOS._recover_pending_workflows,  # pyright: ignore[reportPrivateUsage]
                [other],
            )
            taken += len(handles)
        if self._also is not None:
            taken += await self._also(self)
        if taken:
            log.warning("took up %d workflows and turns a dead process left", taken)
        return taken

    async def dead(self, executor_ids: Iterable[str]) -> set[str]:
        """Which of these processes are gone: their lock is free. Asked shared, as a message
        sent again asks, so askers at the same moment do not refuse each other."""
        held = await self.hold()
        gone = set[str]()
        for other in set(executor_ids) - {self.executor_id}:
            key = lock_key(other)
            if await held.scalar(select(func.pg_try_advisory_lock_shared(key))):
                await held.execute(select(func.pg_advisory_unlock_shared(key)))
                gone.add(other)
        return gone

    def watch(self) -> None:
        self._looked = time.monotonic()
        self._watch = asyncio.create_task(self._look())

    def well(self) -> bool:
        """Whether the watcher runs and its last look, which takes the lock again when it was
        lost, ended well within `LATE`."""
        return (
            self._watch is not None
            and not self._watch.done()
            and time.monotonic() - self._looked < LATE
        )

    async def _look(self) -> None:
        while True:
            try:
                await self.take_over()
                self._looked = time.monotonic()
            except Exception as exc:
                log.warning("could not look for a dead process's work: %s", type(exc).__name__)
            await asyncio.sleep(EVERY)

    async def stop_watching(self) -> None:
        if self._watch is not None:
            self._watch.cancel()
            await asyncio.gather(self._watch, return_exceptions=True)
            self._watch = None

    async def close(self) -> None:
        """Let the lock go. Only once nothing runs under this id any more: from here on
        another process takes this one's work as left behind."""
        await self.stop_watching()
        if self._held is not None:
            await self._held.close()
            self._held = None
        await self._engine.dispose()
