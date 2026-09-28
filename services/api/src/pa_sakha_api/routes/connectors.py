"""Connecting Google Calendar (#33): consent in the browser, a sealed token vault, today's events.

`connect` puts `state` and the return path in a short-lived sealed cookie and sends the
browser to Google; the callback checks `state`, exchanges the code, stores the refresh token
sealed with the user's key and queues the first sync. Disconnecting revokes at Google and
deletes the connection and every cached event.
"""

import hmac
import secrets
from datetime import UTC, datetime
from uuid import uuid4
from zoneinfo import ZoneInfo

from fastapi import APIRouter, HTTPException, Request, status
from fastapi.responses import RedirectResponse
from pydantic import BaseModel

from pa_sakha_api import workflows
from pa_sakha_api.deps import (
    AdultPrincipalDep,
    CookiesDep,
    GoogleDep,
    KeyringDep,
    SessionsDep,
    SettingsDep,
)
from pa_sakha_api.web_session import FLOW_SECONDS, safe_next
from pa_sakha_core.connectors.calendar import connect as store_connection
from pa_sakha_core.connectors.calendar import disconnect, events_on
from pa_sakha_core.connectors.calendar import status as connection_status
from pa_sakha_core.connectors.google import GoogleError
from pa_sakha_core.db.models import UserSettings
from pa_sakha_core.db.session import user_session

router = APIRouter(tags=["connectors"])
FLOW_COOKIE = "pa_sakha_google"
FLOW_PATH = "/v1/connectors/google"


class ConnectorOut(BaseModel):
    provider: str
    status: str  # connected, broken (reconnect), or not_connected
    synced_at: datetime | None


class CalendarEventOut(BaseModel):
    title: str
    location: str
    start: datetime
    end: datetime
    all_day: bool


@router.get("/v1/connectors")
async def connectors(principal: AdultPrincipalDep, sessions: SessionsDep) -> list[ConnectorOut]:
    async with user_session(sessions, principal.user_id) as db:
        found = await connection_status(db)
    state, synced = ("not_connected", None) if found is None else found
    shown = {"active": "connected", "broken": "broken"}.get(state, state)
    return [ConnectorOut(provider="google_calendar", status=shown, synced_at=synced)]


@router.get("/v1/connectors/google/connect")
def connect(
    principal: AdultPrincipalDep,
    google: GoogleDep,
    settings: SettingsDep,
    cookies: CookiesDep,
    next: str = "/settings",
) -> RedirectResponse:
    del principal  # signed in and 18+; the callback checks the same session
    state = secrets.token_urlsafe(24)
    url = google.authorization_url(state=state, redirect_uri=settings.google_redirect_uri)
    response = RedirectResponse(url, status_code=status.HTTP_302_FOUND)
    cookies.set(
        response, FLOW_COOKIE, {"state": state, "next": safe_next(next)}, FLOW_SECONDS, FLOW_PATH
    )
    return response


@router.get("/v1/connectors/google/callback")
async def callback(
    request: Request,
    principal: AdultPrincipalDep,
    google: GoogleDep,
    sessions: SessionsDep,
    keyring: KeyringDep,
    settings: SettingsDep,
    cookies: CookiesDep,
    code: str = "",
    state: str = "",
    error: str = "",
) -> RedirectResponse:
    flow = cookies.open(request.cookies.get(FLOW_COOKIE), FLOW_SECONDS)
    if flow is None or not state or not hmac.compare_digest(str(flow["state"]), state):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "connecting expired; start again")
    back = settings.web_origin + safe_next(str(flow["next"]))
    outcome = "connected"
    if error or not code:
        outcome = "declined"  # the user said no on Google's page
    else:
        try:
            tokens = await google.exchange(code=code, redirect_uri=settings.google_redirect_uri)
        except GoogleError:
            tokens = None
        if tokens is None or tokens.refresh_token is None:
            outcome = "failed"
        else:
            async with user_session(sessions, principal.user_id) as db:
                await store_connection(db, keyring, principal.user_id, tokens.refresh_token)
            await workflows.enqueue_calendar_sync(principal.user_id, f"connect-{uuid4()}")
    response = RedirectResponse(f"{back}?calendar={outcome}", status_code=status.HTTP_302_FOUND)
    cookies.clear(response, FLOW_COOKIE, path=FLOW_PATH)
    return response


@router.delete("/v1/connectors/google", status_code=status.HTTP_204_NO_CONTENT)
async def disconnect_google(
    principal: AdultPrincipalDep, google: GoogleDep, sessions: SessionsDep, keyring: KeyringDep
) -> None:
    async with user_session(sessions, principal.user_id) as db:
        if not await disconnect(db, keyring, google, principal.user_id):
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Google Calendar is not connected")


@router.get("/v1/calendar/today")
async def todays_events(
    principal: AdultPrincipalDep, sessions: SessionsDep, keyring: KeyringDep
) -> list[CalendarEventOut]:
    async with user_session(sessions, principal.user_id) as db:
        settings = await db.get(UserSettings, principal.user_id)
        if settings is None:
            return []
        zone = ZoneInfo(settings.timezone)
        today = datetime.now(UTC).astimezone(zone).date()
        events = await events_on(db, keyring, principal.user_id, today, zone)
    return [
        CalendarEventOut(
            title=e.title, location=e.location, start=e.start, end=e.end, all_day=e.all_day
        )
        for e in events
    ]
