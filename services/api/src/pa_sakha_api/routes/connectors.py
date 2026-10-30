"""Connecting Google Calendar (#33): consent in the browser, a sealed token vault, today's events.

`connect` puts `state` and the return path in a short-lived sealed cookie and sends the
browser to Google; the callback checks `state` and exchanges the code. A web callback stores
the connection; a phone hand-off holds the token sealed until that phone finishes with bearer
auth. Disconnecting revokes at Google and deletes the connection and every cached event.
"""

import hashlib
import hmac
import secrets
from datetime import UTC, datetime
from typing import Annotated
from urllib.parse import urlencode
from uuid import UUID, uuid4, uuid7
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from fastapi.responses import RedirectResponse
from pydantic import BaseModel
from sqlalchemy import func, insert, text

from pa_sakha_api import workflows
from pa_sakha_api.deps import (
    AdultPrincipalDep,
    CookiesDep,
    GoogleDep,
    KeyringDep,
    ProviderDep,
    SessionsDep,
    SettingsDep,
    adult_principal,
    current_principal,
)
from pa_sakha_api.web_session import FLOW_SECONDS, safe_next
from pa_sakha_core.connectors.calendar import Vault, disconnect, events_on
from pa_sakha_core.connectors.calendar import connect as store_connection
from pa_sakha_core.connectors.calendar import status as connection_status
from pa_sakha_core.connectors.google import GoogleError
from pa_sakha_core.db.models import CalendarHandoff, PendingCalendarConnection, User, UserSettings
from pa_sakha_core.db.session import user_session
from pa_sakha_core.memory.store import Sealer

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


class HandoffOut(BaseModel):
    url: str


class FinishIn(BaseModel):
    code: str


def _carry_session_cookie(response: Response, redirect: RedirectResponse) -> None:
    for name, value in response.raw_headers:
        if name.lower() == b"set-cookie":
            redirect.raw_headers.append((name, value))


@router.get("/v1/connectors")
async def connectors(principal: AdultPrincipalDep, sessions: SessionsDep) -> list[ConnectorOut]:
    async with user_session(sessions, principal.user_id) as db:
        found = await connection_status(db)
    state, synced = ("not_connected", None) if found is None else found
    shown = {"active": "connected", "broken": "broken"}.get(state, state)
    return [ConnectorOut(provider="google_calendar", status=shown, synced_at=synced)]


@router.post("/v1/connectors/google/handoff")
async def handoff(
    request: Request,
    response: Response,
    principal: AdultPrincipalDep,
    sessions: SessionsDep,
    settings: SettingsDep,
    google: GoogleDep,  # no code is handed out for a calendar that cannot be connected
) -> HandoffOut:
    del google
    if not request.headers.get("authorization", "").lower().startswith("bearer "):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "bearer token required")
    code = secrets.token_urlsafe(32)
    digest = hashlib.sha256(code.encode()).hexdigest()
    async with user_session(sessions, principal.user_id) as db:
        await db.execute(text("SELECT purge_calendar_handoffs()"))
        await db.execute(
            insert(CalendarHandoff).values(
                code_hash=digest,
                user_id=principal.user_id,
                expires_at=func.now() + text("interval '2 minutes'"),
            )
        )
    url = settings.google_redirect_uri.removesuffix("/callback")
    response.headers["Cache-Control"] = "no-store"
    return HandoffOut(url=f"{url}/connect?{urlencode({'handoff': code})}")


async def connecting_user(
    request: Request,
    response: Response,
    provider: ProviderDep,
    sessions: SessionsDep,
    cookies: CookiesDep,
    handoff: str = "",
) -> tuple[UUID, str]:
    """Whose calendar a connection is for: the phone's hand-off code, or the web session.

    A dependency of its own so that it runs before the Google client is asked for, and a
    request that is not signed in is refused as on every other route."""
    if handoff:
        if len(handoff) != 43:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "connecting expired; start again")
        digest = hashlib.sha256(handoff.encode()).hexdigest()
        async with sessions.begin() as db:
            user_id = await db.scalar(
                text("SELECT consume_calendar_handoff(:digest)"), {"digest": digest}
            )
        if user_id is None:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "connecting expired; start again")
        return UUID(str(user_id)), "handoff"
    principal = await adult_principal(
        await current_principal(
            request, response, provider, sessions, cookies, request.headers.get("authorization")
        )
    )
    return principal.user_id, "web"


@router.get("/v1/connectors/google/connect")
async def connect(
    who: Annotated[tuple[UUID, str], Depends(connecting_user)],
    response: Response,
    google: GoogleDep,
    settings: SettingsDep,
    cookies: CookiesDep,
    next: str = "/settings",
) -> RedirectResponse:
    user_id, source = who
    state = secrets.token_urlsafe(24)
    url = google.authorization_url(state=state, redirect_uri=settings.google_redirect_uri)
    redirect = RedirectResponse(url, status_code=status.HTTP_302_FOUND)
    redirect.headers["Cache-Control"] = "no-store"
    redirect.headers["Referrer-Policy"] = "no-referrer"
    cookies.set(
        redirect,
        FLOW_COOKIE,
        {"state": state, "next": safe_next(next), "user_id": str(user_id), "source": source},
        FLOW_SECONDS,
        FLOW_PATH,
    )
    _carry_session_cookie(response, redirect)
    return redirect


@router.get("/v1/connectors/google/callback")
async def callback(
    request: Request,
    response: Response,
    google: GoogleDep,
    sessions: SessionsDep,
    keyring: KeyringDep,
    settings: SettingsDep,
    cookies: CookiesDep,
    provider: ProviderDep,
    code: str = "",
    state: str = "",
    error: str = "",
) -> RedirectResponse:
    flow = cookies.open(request.cookies.get(FLOW_COOKIE), FLOW_SECONDS)
    if flow is None or not state or not hmac.compare_digest(str(flow["state"]), state):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "connecting expired; start again")
    try:
        user_id = UUID(str(flow["user_id"]))
    except (ValueError, KeyError) as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "connecting expired; start again") from exc
    if flow.get("source") == "web":
        principal = await adult_principal(
            await current_principal(
                request, response, provider, sessions, cookies, request.headers.get("authorization")
            )
        )
        if principal.user_id != user_id:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "connecting account changed")
    elif flow.get("source") != "handoff":
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "connecting expired; start again")
    handoff_flow = flow["source"] == "handoff"
    back = (
        settings.mobile_redirect_uri
        if handoff_flow
        else settings.web_origin + safe_next(str(flow["next"]))
    )
    outcome = "connected"
    finish_code = ""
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
            async with user_session(sessions, user_id) as db:
                user = await db.get(User, user_id, with_for_update=True)
                if user is None:
                    raise HTTPException(status.HTTP_401_UNAUTHORIZED, "unknown account")
                if user.adult_confirmed_at is None or user.restricted_at is not None:
                    raise HTTPException(status.HTTP_403_FORBIDDEN, "adult_confirmation_required")
                if handoff_flow:
                    finish_code = secrets.token_urlsafe(32)
                    pending_id = uuid7()
                    sealed = await Sealer(db, keyring, user_id).seal(
                        "pending_calendar_connections",
                        pending_id,
                        Vault(refresh_token=tokens.refresh_token),
                    )
                    db.add(
                        PendingCalendarConnection(
                            id=pending_id,
                            user_id=user_id,
                            code_hash=hashlib.sha256(finish_code.encode()).hexdigest(),
                            expires_at=func.now() + text("interval '10 minutes'"),
                            content=sealed,
                        )
                    )
                else:
                    await store_connection(db, keyring, user_id, tokens.refresh_token)
            if not handoff_flow:
                await workflows.enqueue_calendar_sync(user_id, f"connect-{uuid4()}")
    query = {"calendar": "pending" if finish_code else outcome}
    if finish_code:
        query["calendar_finish"] = finish_code
    redirect = RedirectResponse(f"{back}?{urlencode(query)}", status_code=status.HTTP_302_FOUND)
    redirect.headers["Cache-Control"] = "no-store"
    redirect.headers["Referrer-Policy"] = "no-referrer"
    cookies.clear(redirect, FLOW_COOKIE, path=FLOW_PATH)
    _carry_session_cookie(response, redirect)
    return redirect


@router.post("/v1/connectors/google/handoff/finish", status_code=status.HTTP_204_NO_CONTENT)
async def finish_handoff(
    request: Request,
    body: FinishIn,
    principal: AdultPrincipalDep,
    sessions: SessionsDep,
    keyring: KeyringDep,
) -> None:
    if not request.headers.get("authorization", "").lower().startswith("bearer "):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "bearer token required")
    found = None
    if len(body.code) == 43:
        digest = hashlib.sha256(body.code.encode()).hexdigest()
        async with user_session(sessions, principal.user_id) as db:
            found = (
                await db.execute(
                    text("SELECT id, content FROM consume_pending_calendar_connection(:digest)"),
                    {"digest": digest},
                )
            ).first()
            if found is not None:
                user = await db.get(User, principal.user_id, with_for_update=True)
                if (
                    user is None
                    or user.adult_confirmed_at is None
                    or user.restricted_at is not None
                ):
                    found = None
                else:
                    pending_id, sealed = found
                    vault = await Sealer(db, keyring, principal.user_id).open(
                        Vault, "pending_calendar_connections", pending_id, sealed
                    )
                    await store_connection(db, keyring, principal.user_id, vault.refresh_token)
    if found is None:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "calendar connection refused; start again")
    await workflows.enqueue_calendar_sync(principal.user_id, f"connect-{uuid4()}")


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
