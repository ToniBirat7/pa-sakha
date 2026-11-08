"""Turns that run as tasks of their own, so a stream only watches one (#125, report 28
section 4). Starlette cancels a streaming response when its client leaves; a turn run inside
the stream would stop there, with its tools half done and no reply stored. A turn started
here runs to its end whoever is listening, and the stored reply is what a client that lost
its stream reads (it sends the same message id again, ADR 0030)."""

import asyncio
import json
import logging
from collections import Counter
from collections.abc import AsyncIterator, Callable, Coroutine
from typing import Any
from uuid import UUID

from pydantic import BaseModel

from pa_sakha_core.shown import Say

log = logging.getLogger(__name__)

# A line the client ignores, sent while the turn has nothing to say: a proxy that cuts idle
# connections leaves this one alone.
ALIVE_EVERY_S = 15.0
ALIVE = ": \n\n"
# How long a stop waits for turns under way, after the server's 80 seconds of grace
# (`pa_sakha_api.__main__`): with both, and time to stop the workflows and send the last
# spans, a stop ends inside the platform's 120 seconds.
FINISH_WITHIN_S = 25.0
# Turns one person may have running in this process at once. Talking over a reply leaves the
# older turn running to store its reply, so two are ordinary; more are a client gone wrong or
# someone taking the shared model keys from everyone else (hardening backlog B7).
MOST_TURNS = 3


def event(name: str, data: str) -> str:
    return f"event: {name}\ndata: {data}\n\n"


type Said = asyncio.Queue[str | type[Ended] | None]


class Ended:
    """Put after the last text of a turn: nothing more will be said."""


class TooManyTurnsError(Exception):
    """The person has `MOST_TURNS` turns running already; nothing was started or stored."""


class Turns:
    """The turns under way in this process."""

    def __init__(self, most: int = MOST_TURNS) -> None:
        self._running: set[asyncio.Task[Any]] = set()
        self._most = most
        self._theirs = Counter[UUID]()

    def start[T](
        self, owner: UUID, turn: Callable[[Say], Coroutine[Any, Any, T]], *, urgent: bool = False
    ) -> tuple[Said, asyncio.Task[T]]:
        """Start a turn of `owner`'s given what it says its reply into; returns that and the
        task. The queue has no bound and is as long as one reply at most. Raises
        `TooManyTurnsError` when they have `most` running already, unless the turn is
        `urgent`: words in crisis are answered whatever else is running (ADR 0011), by the
        crisis lines, which need no model."""
        if not urgent and self._theirs[owner] >= self._most:
            raise TooManyTurnsError
        said: Said = asyncio.Queue()
        task = asyncio.create_task(turn(said.put_nowait))
        self._running.add(task)  # the loop keeps only a weak reference to a task
        self._theirs[owner] += 1
        task.add_done_callback(self._ended)
        task.add_done_callback(lambda _: self._theirs.subtract((owner,)))
        task.add_done_callback(lambda _: said.put_nowait(Ended))
        return said, task

    def _ended(self, task: asyncio.Task[Any]) -> None:
        self._running.discard(task)
        if not task.cancelled() and (exc := task.exception()) is not None:
            # The message is stored with no reply: the sweep answers it (ADR 0030).
            log.error("a turn failed: %s", type(exc).__name__)

    async def finish(self, within: float = FINISH_WITHIN_S) -> int:
        """Wait for the turns under way, at most `within` seconds; how many were still
        running. A turn may take longer than the stop allows, and waiting for it past the
        kill would leave the workflows unstopped and the last spans unsent (report 29, D6).
        One left running has its message stored with no reply: the sweep answers it."""
        if not self._running:
            return 0
        _, left = await asyncio.wait(self._running, timeout=within)
        if left:
            log.warning("%d turns were still running at the stop", len(left))
        return len(left)


async def watch[T: BaseModel](
    said: Said, turn: asyncio.Task[T], every: float = ALIVE_EVERY_S
) -> AsyncIterator[str]:
    """The turn as server-sent events: `text` as the reply is written, `restart` when what was
    shown is withdrawn, then `done` with the result, or `failed`. Cancelling this (the client
    left) leaves the turn running: it only reads the queue and never awaits the task."""
    while True:
        try:
            text = await asyncio.wait_for(said.get(), every)
        except TimeoutError:
            yield ALIVE
            continue
        if text is Ended:
            break
        yield event("restart", "{}") if text is None else event("text", json.dumps({"add": text}))
    if turn.cancelled() or turn.exception() is not None:
        yield event("failed", "{}")
    else:
        yield event("done", turn.result().model_dump_json())
