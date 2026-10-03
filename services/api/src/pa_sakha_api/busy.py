import asyncio
import time

from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

from pa_sakha_core.db.session import connections_taken

LOOK_EVERY_S = 0.05
RETRY_AFTER_S = 5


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
        if scope["type"] == "http" and scope["path"] != "/health" and await self._busy(scope):
            response = JSONResponse(
                {"detail": "busy"}, 503, headers={"retry-after": str(RETRY_AFTER_S)}
            )
            await response(scope, receive, send)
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
