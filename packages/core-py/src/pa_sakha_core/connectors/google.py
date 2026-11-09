"""Google Calendar over REST, read-only (#33, ADR 0012: our own OAuth client, no middleman).

Checked 2026-09-28 against Google's documentation:
- OAuth for web server apps: authorization at accounts.google.com/o/oauth2/v2/auth with
  `access_type=offline` for a refresh token, which comes only on the first exchange (so we ask
  `prompt=consent`); `invalid_grant` when it is revoked or expired
  (https://developers.google.com/identity/protocols/oauth2/web-server).
- Scope `calendar.events.readonly`, "View events on all your calendars", the narrowest that
  covers events others invite the user to
  (https://developers.google.com/workspace/calendar/api/auth).
- Incremental sync: the first `events.list` may bound time with `timeMin`; `nextSyncToken` is
  on the last page only; later requests send it with the same query parameters; 410 Gone means
  the token is dead and a full sync starts again
  (https://developers.google.com/workspace/calendar/api/guides/sync).
- Push: `events.watch` with `id`, `type=web_hook`, an HTTPS `address`, a `token` and an
  `expiration`; channels do not renew themselves; `channels.stop` takes `id` and `resourceId`
  (https://developers.google.com/workspace/calendar/api/guides/push).
"""

from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from typing import Any, Protocol, cast
from urllib.parse import urlencode

import httpx2

AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
REVOKE_URL = "https://oauth2.googleapis.com/revoke"
API = "https://www.googleapis.com/calendar/v3"
SCOPE = "https://www.googleapis.com/auth/calendar.events.readonly"


class GoogleError(RuntimeError):
    """Google refused or failed; carries the status only, never a response body."""


class GrantRevoked(GoogleError):
    """`invalid_grant`: the user revoked access, or the token expired; they must reconnect."""


class SyncTokenGone(GoogleError):
    """410: the sync token is no longer valid; start a full sync."""


@dataclass(frozen=True)
class Tokens:
    refresh_token: str | None
    access_token: str


@dataclass(frozen=True)
class GoogleEvent:
    id: str
    cancelled: bool
    title: str = ""
    location: str = ""
    start: datetime | None = None  # all-day events: midnight UTC of the date
    end: datetime | None = None
    all_day: bool = False


@dataclass(frozen=True)
class Delta:
    events: list[GoogleEvent]
    sync_token: str | None


@dataclass(frozen=True)
class Channel:
    id: str
    resource_id: str
    expires_at: datetime


class GoogleCalendar(Protocol):
    def authorization_url(self, *, state: str, redirect_uri: str) -> str: ...

    async def exchange(self, *, code: str, redirect_uri: str) -> Tokens: ...

    async def access_token(self, refresh_token: str) -> str: ...

    async def changes(
        self, access_token: str, *, sync_token: str | None, since: datetime
    ) -> Delta: ...

    async def watch(
        self, access_token: str, *, channel_id: str, address: str, token: str, until: datetime
    ) -> Channel: ...

    async def stop(self, access_token: str, *, channel_id: str, resource_id: str) -> None: ...

    async def revoke(self, token: str) -> None: ...


def _moment(value: dict[str, Any] | None) -> tuple[datetime | None, bool]:
    if not value:
        return None, False
    if "dateTime" in value:
        return datetime.fromisoformat(str(value["dateTime"])).astimezone(UTC), False
    if "date" in value:
        day = date.fromisoformat(str(value["date"]))
        return datetime(day.year, day.month, day.day, tzinfo=UTC), True
    return None, False


def parse_event(raw: dict[str, Any]) -> GoogleEvent:
    if raw.get("status") == "cancelled":
        return GoogleEvent(id=str(raw["id"]), cancelled=True)
    start, all_day = _moment(raw.get("start"))
    end, _ = _moment(raw.get("end"))
    return GoogleEvent(
        id=str(raw["id"]),
        cancelled=False,
        title=str(raw.get("summary") or "Busy"),
        location=str(raw.get("location") or ""),
        start=start,
        end=end,
        all_day=all_day,
    )


class HttpGoogleCalendar:
    """The real API. Credentials come from settings; nothing here logs a token or a body."""

    def __init__(self, client_id: str, client_secret: str, http: httpx2.AsyncClient) -> None:
        self._id, self._secret, self._http = client_id, client_secret, http

    def authorization_url(self, *, state: str, redirect_uri: str) -> str:
        query = {
            "client_id": self._id,
            "redirect_uri": redirect_uri,
            "response_type": "code",
            "scope": SCOPE,
            "access_type": "offline",
            "prompt": "consent",  # the refresh token comes only with a fresh consent
            "include_granted_scopes": "true",
            "state": state,
        }
        return f"{AUTH_URL}?{urlencode(query)}"

    async def _token(self, form: dict[str, str]) -> dict[str, Any]:
        response = await self._http.post(
            TOKEN_URL, data={"client_id": self._id, "client_secret": self._secret, **form}
        )
        try:
            body = response.json()
        except ValueError:  # a proxy's page: raised as itself, the callback answered 500
            body = None
        if response.status_code == 400 and isinstance(body, dict):
            if cast(dict[str, Any], body).get("error") == "invalid_grant":
                raise GrantRevoked("invalid_grant")
        if response.status_code != 200 or not isinstance(body, dict):
            raise GoogleError(f"token endpoint {response.status_code}")
        return cast(dict[str, Any], body)

    async def exchange(self, *, code: str, redirect_uri: str) -> Tokens:
        body = await self._token(
            {"code": code, "redirect_uri": redirect_uri, "grant_type": "authorization_code"}
        )
        return Tokens(body.get("refresh_token"), str(body["access_token"]))

    async def access_token(self, refresh_token: str) -> str:
        body = await self._token({"refresh_token": refresh_token, "grant_type": "refresh_token"})
        return str(body["access_token"])

    async def changes(self, access_token: str, *, sync_token: str | None, since: datetime) -> Delta:
        # The same parameters on every request, as incremental sync requires.
        base: dict[str, str] = {"singleEvents": "true", "maxResults": PAGE_SIZE}
        if sync_token:
            base["syncToken"] = sync_token  # timeMin and timeMax are refused beside it
        else:
            # A full sync reads a bounded window: with no end, a series that never ends was
            # expanded into instances past the page cap, and every sync after failed.
            base["timeMin"] = _rfc3339(since)
            base["timeMax"] = _rfc3339(since + FULL_SYNC_SPAN)
        events: list[GoogleEvent] = []
        page: str | None = None
        for _ in range(MAX_PAGES):
            params = {**base, **({"pageToken": page} if page else {})}
            response = await self._http.get(
                f"{API}/calendars/primary/events",
                params=params,
                headers={"Authorization": f"Bearer {access_token}"},
            )
            if response.status_code == 410:
                raise SyncTokenGone("410")
            if response.status_code != 200:
                raise GoogleError(f"events.list {response.status_code}")
            body = response.json()
            events += [parse_event(item) for item in body.get("items", [])]
            page = body.get("nextPageToken")
            if not page:
                return Delta(events, body.get("nextSyncToken"))
        raise GoogleError(f"events.list: more than {MAX_PAGES} pages")

    async def watch(
        self, access_token: str, *, channel_id: str, address: str, token: str, until: datetime
    ) -> Channel:
        response = await self._http.post(
            f"{API}/calendars/primary/events/watch",
            json={
                "id": channel_id,
                "type": "web_hook",
                "address": address,
                "token": token,
                "expiration": str(int(until.timestamp() * 1000)),
            },
            headers={"Authorization": f"Bearer {access_token}"},
        )
        if response.status_code != 200:
            raise GoogleError(f"events.watch {response.status_code}")
        body = response.json()
        expires = datetime.fromtimestamp(int(body.get("expiration", 0)) / 1000, UTC)
        return Channel(str(body["id"]), str(body["resourceId"]), expires)

    async def stop(self, access_token: str, *, channel_id: str, resource_id: str) -> None:
        response = await self._http.post(
            f"{API}/channels/stop",
            json={"id": channel_id, "resourceId": resource_id},
            headers={"Authorization": f"Bearer {access_token}"},
        )
        if response.status_code not in (200, 204, 404):
            raise GoogleError(f"channels.stop {response.status_code}")

    async def revoke(self, token: str) -> None:
        response = await self._http.post(REVOKE_URL, data={"token": token})
        if response.status_code not in (200, 400):  # 400: already revoked or expired
            raise GoogleError(f"revoke {response.status_code}")


CHANNEL_LIFETIME = timedelta(days=7)  # we ask for a week and renew a day ahead
# One read of changes follows at most this many pages of 250 events. A calendar that
# answers with more is not synced, where it used to be read for as long as it kept answering.
MAX_PAGES = 40
# Google's largest page (events.list, checked 2026-11-09:
# https://developers.google.com/workspace/calendar/api/v3/reference/events/list), so the
# cap is 100,000 instances and a full sync takes as few requests as it can.
PAGE_SIZE = "2500"
# How far a full sync reads ahead; the sync guide allows a full sync limited to a date range
# (https://developers.google.com/workspace/calendar/api/guides/sync, checked 2026-11-09).
FULL_SYNC_SPAN = timedelta(days=400)


def _rfc3339(at: datetime) -> str:
    return at.astimezone(UTC).isoformat().replace("+00:00", "Z")
