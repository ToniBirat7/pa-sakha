"""Turns that run as tasks of their own, so a stream only watches one (#125, report 28
section 4). Starlette cancels a streaming response when its client leaves; a turn run inside
the stream would stop there, with its tools half done and no reply stored. A turn started
here runs to its end whoever is listening, and the stored reply is what a client that lost
its stream reads (it sends the same message id again, ADR 0030)."""

import asyncio
import logging
from collections.abc import AsyncIterator, Coroutine
from typing import Any

from pydantic import BaseModel

log = logging.getLogger(__name__)

# A line the client ignores, sent while the turn has nothing to say: a proxy that cuts idle
# connections leaves this one alone.
ALIVE_EVERY_S = 15.0
ALIVE = ": \n\n"


def event(name: str, data: str) -> str:
    return f"event: {name}\ndata: {data}\n\n"


class Turns:
    """The turns under way in this process."""

    def __init__(self) -> None:
        self._running: set[asyncio.Task[Any]] = set()

    def start[T](self, turn: Coroutine[Any, Any, T]) -> asyncio.Task[T]:
        task = asyncio.create_task(turn)
        self._running.add(task)  # the loop keeps only a weak reference to a task
        task.add_done_callback(self._ended)
        return task

    def _ended(self, task: asyncio.Task[Any]) -> None:
        self._running.discard(task)
        if not task.cancelled() and (exc := task.exception()) is not None:
            # The message is stored with no reply: the sweep answers it (ADR 0030).
            log.error("a turn failed: %s", type(exc).__name__)

    async def finish(self) -> None:
        """Wait for every turn under way: a stop lets them end (each has its own deadline)."""
        if self._running:
            await asyncio.wait(self._running)


async def watch[T: BaseModel](
    turn: asyncio.Task[T], every: float = ALIVE_EVERY_S
) -> AsyncIterator[str]:
    """The turn as server-sent events: `done` with its result, or `failed`. Cancelling this
    (the client left) leaves the turn running: `asyncio.wait` does not cancel what it waits
    for, where awaiting the task would."""
    while not turn.done():
        done, _ = await asyncio.wait({turn}, timeout=every)
        if not done:
            yield ALIVE
    if turn.cancelled() or turn.exception() is not None:
        yield event("failed", "{}")
    else:
        yield event("done", turn.result().model_dump_json())
