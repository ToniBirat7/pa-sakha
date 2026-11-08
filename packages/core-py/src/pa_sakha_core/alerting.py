"""Alerts that reach a person (#126, Q-56).

An alert was a log line nobody is woken by. `Alerts` passes a line on to a sender, the same
alert at most once in `gap` and at most `hourly` of any kind in an hour, so a fault that
repeats does not become a flood. With no sender it sends nothing and the log line stays the
alert.

What leaves is written by code: endpoint ids, counts and percentages from the watches, and
of an error-level log record only its logger and its message template, never the values
put into it, so nothing a person wrote and no user id goes to the sender's service.

Pushover is the one sender (report 31; the channel is the founder's choice, Q-56): it is on
when both of its settings are present.
"""

import asyncio
import logging
import time
from collections import deque
from collections.abc import Callable, Sequence
from typing import Protocol

import httpx2

from pa_sakha_core.settings import Settings

log = logging.getLogger(__name__)

GAP_S = 6 * 3600.0
HOURLY = 10
PUSHOVER = "https://api.pushover.net/1/messages.json"
MESSAGE_LIMIT = 1024  # Pushover's limit on a message, in characters


class Sender(Protocol):
    async def send(self, message: str, *, urgent: bool) -> None: ...


class Alerts:
    def __init__(
        self,
        sender: Sender | None,
        *,
        gap: float = GAP_S,
        hourly: int = HOURLY,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._sender, self._gap, self._hourly, self._clock = sender, gap, hourly, clock
        self._last: dict[str, float] = {}
        self._sent: deque[float] = deque()

    async def tell(
        self,
        message: str,
        *,
        key: str | None = None,
        keys: Sequence[str] = (),
        urgent: bool = False,
    ) -> bool:
        """Send, unless an alert with this `key` (the message itself when None) went out
        within the gap or the hour is full. With `keys`, one for each finding the message
        holds, it is sent while any of them has not gone out within the gap, so a finding
        that goes on never hides a new one. True when it was sent. Never raises: an alert
        that cannot be sent is a warning in the log."""
        if self._sender is None:
            return False
        now = self._clock()
        before = {k: self._last.get(k) for k in (keys or [key or message])}
        while self._sent and now - self._sent[0] >= 3600:
            self._sent.popleft()
        told = all(last is not None and now - last < self._gap for last in before.values())
        if told or len(self._sent) >= self._hourly:
            return False
        self._last.update(dict.fromkeys(before, now))
        self._sent.append(now)
        try:
            await self._sender.send(message[:MESSAGE_LIMIT], urgent=urgent)
        except Exception as exc:
            log.warning("an alert was not sent: %s", type(exc).__name__)
            # Nobody was told, so the next finding tries again; the try still counts toward
            # the hour. A refusal is left to wait out the gap: the same request would be
            # refused again, and Pushover blocks an address that keeps sending those.
            refused = isinstance(exc, httpx2.HTTPStatusError) and exc.response.status_code < 500
            if not refused:
                for k, last in before.items():
                    if last is None:
                        del self._last[k]
                    else:
                        self._last[k] = last
            return False
        return True


class Pushover:
    def __init__(self, http: httpx2.AsyncClient, token: str, user: str) -> None:
        self._http, self._token, self._user = http, token, user

    async def send(self, message: str, *, urgent: bool) -> None:
        # Priority 1 sounds through the phone's quiet hours; 0 follows the phone's settings.
        form = {
            "token": self._token,
            "user": self._user,
            "title": "Sakha",
            "message": message,
            "priority": "1" if urgent else "0",
        }
        (await self._http.post(PUSHOVER, data=form)).raise_for_status()


def create_alerts(settings: Settings, http: httpx2.AsyncClient) -> Alerts:
    token, user = settings.alert_pushover_token, settings.alert_pushover_user
    if token is None or user is None:
        return Alerts(None)
    return Alerts(Pushover(http, token.get_secret_value(), user.get_secret_value()))


class ErrorsToAlerts(logging.Handler):
    """An error-level record becomes an urgent alert: its logger and message template."""

    def __init__(self, alerts: Alerts) -> None:
        super().__init__(logging.ERROR)
        self._alerts = alerts
        self._sending: set[asyncio.Task[bool]] = set()

    def emit(self, record: logging.LogRecord) -> None:
        if record.name == __name__:
            return
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            return  # logged outside the event loop: the log line is the alert
        said = record.msg if isinstance(record.msg, str) else type(record.msg).__name__
        task = loop.create_task(self._alerts.tell(f"{record.name}: {said}", urgent=True))
        self._sending.add(task)
        task.add_done_callback(self._sending.discard)
