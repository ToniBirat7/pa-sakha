"""An in-memory Google Calendar for local development, tests and the end-to-end server.

It keeps Google's contract where our code depends on it: refresh tokens that can be revoked
(`invalid_grant`), sync tokens that return only what changed since, cancelled events in a
delta, and a 410 when a sync token has been invalidated. It never talks to Google.
"""

from dataclasses import dataclass, field
from datetime import datetime
from urllib.parse import urlencode
from uuid import uuid4

from pa_sakha_core.connectors.google import (
    Channel,
    Delta,
    GoogleEvent,
    GrantRevoked,
    SyncTokenGone,
    Tokens,
)


@dataclass
class FakeGoogleCalendar:
    consent_url: str = "https://accounts.google.invalid/o/oauth2/v2/auth"
    events: dict[str, GoogleEvent] = field(default_factory=dict[str, GoogleEvent])
    revoked: set[str] = field(default_factory=set[str])
    stopped: list[str] = field(default_factory=list[str])
    watched: list[str] = field(default_factory=list[str])
    tokens_gone: bool = False  # the next incremental sync gets a 410
    _codes: dict[str, str] = field(default_factory=dict[str, str])
    _changed: list[str] = field(default_factory=list[str])  # event ids, in change order

    def put(self, event: GoogleEvent) -> None:
        self.events[event.id] = event
        self._changed.append(event.id)

    def cancel(self, event_id: str) -> None:
        self.events[event_id] = GoogleEvent(id=event_id, cancelled=True)
        self._changed.append(event_id)

    def issue_code(self) -> str:
        code = f"code-{uuid4().hex}"
        self._codes[code] = f"refresh-{uuid4().hex}"
        return code

    def authorization_url(self, *, state: str, redirect_uri: str) -> str:
        return f"{self.consent_url}?{urlencode({'state': state, 'redirect_uri': redirect_uri})}"

    async def exchange(self, *, code: str, redirect_uri: str) -> Tokens:
        del redirect_uri
        refresh = self._codes.pop(code, None)
        if refresh is None:
            raise GrantRevoked("invalid_grant")
        return Tokens(refresh, f"access-{refresh}")

    async def access_token(self, refresh_token: str) -> str:
        if refresh_token in self.revoked:
            raise GrantRevoked("invalid_grant")
        return f"access-{refresh_token}"

    async def changes(self, access_token: str, *, sync_token: str | None, since: datetime) -> Delta:
        del access_token
        position = len(self._changed)
        if sync_token is None:
            live = [e for e in self.events.values() if not e.cancelled and e.end and e.end > since]
            return Delta(live, f"sync-{position}")
        if self.tokens_gone:
            self.tokens_gone = False
            raise SyncTokenGone("410")
        seen = int(sync_token.removeprefix("sync-"))
        ids = dict.fromkeys(self._changed[seen:])
        return Delta([self.events[i] for i in ids], f"sync-{position}")

    async def watch(
        self, access_token: str, *, channel_id: str, address: str, token: str, until: datetime
    ) -> Channel:
        del access_token, address, token
        self.watched.append(channel_id)
        return Channel(channel_id, f"resource-{channel_id}", until)

    async def stop(self, access_token: str, *, channel_id: str, resource_id: str) -> None:
        del access_token, resource_id
        self.stopped.append(channel_id)

    async def revoke(self, token: str) -> None:
        self.revoked.add(token)
