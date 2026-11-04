import asyncio
import time

from sqlalchemy.exc import DBAPIError
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

from pa_sakha_core.db.session import connections_taken, timed_out

LOOK_EVERY_S = 0.05
# Never turned away: `/health` touches no database, and `/ready` answers for itself when the
# pool is busy, since a burst turning it away would take a healthy task out of the balancer.
OPEN = frozenset({"/health", "/ready"})
RETRY_AFTER_S = 5


def _come_back() -> JSONResponse:
    return JSONResponse({"detail": "busy"}, 503, headers={"retry-after": str(RETRY_AFTER_S)})


def answer_what_passes(app: Starlette, *passing: type[Exception]) -> None:
    """A request ended by one of our database deadlines (a lock that did not come free, a
    statement that ran too long) is told to come back, like one turned away at the door;
    its transaction is rolled back by the session. So is one whose connection was lost under
    it (the database restarted or failed over): nothing of that transaction was kept, and
    the next request gets a new connection. Any other database error stays a 500.
    So is one that met an error of a type in `passing`: something outside was unreachable."""

    async def answer(request: Request, error: Exception) -> JSONResponse:
        del request
        if timed_out(error) or getattr(error, "connection_invalidated", False):
            return _come_back()
        raise error

    async def later(request: Request, error: Exception) -> JSONResponse:
        del request, error
        return _come_back()

    app.add_exception_handler(DBAPIError, answer)
    for kind in passing:
        app.add_exception_handler(kind, later)


class TurnAwayWhenBusy:
    """Answers 503 at the door while every database connection stays taken (report 28).

    A request that arrives when the pool is exhausted would otherwise queue for a connection
    for 30 seconds, behind requests that are doing the same, and the caller would have left
    by then. It waits a short time for one to come free and is then told to come back, before
    it has done any work. Work already under way, and the workflows, keep the pool's own long
    wait: failing those in the middle would lose more than it saves. `/health` never touches
    the database, so it always answers."""

    def __init__(self, app: ASGIApp, *, most: int, wait_s: float) -> None:
        self.app = app
        self.most = most
        self.wait_s = wait_s

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http" and scope["path"] not in OPEN and await self._busy(scope):
            await _come_back()(scope, receive, send)
            return
        await self.app(scope, receive, send)

    async def _busy(self, scope: Scope) -> bool:
        sessions = scope["app"].state.sessions
        until = time.monotonic() + self.wait_s
        while connections_taken(sessions) >= self.most:
            if time.monotonic() >= until:
                return True
            await asyncio.sleep(LOOK_EVERY_S)
        return False
