"""Raw capture (brain dump) events, sealed with the user's key (ADR 0006, ADR 0017)."""

from uuid import UUID

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field

from pa_sakha_api.deps import AdultPrincipalDep, KeyringDep, Said, SessionsDep
from pa_sakha_core.db.events import append_event, read_event_text
from pa_sakha_core.db.session import user_session

router = APIRouter(prefix="/v1/events", tags=["events"])


class EventIn(BaseModel):
    text: Said = Field(min_length=1, max_length=20_000)
    source: str = Field(min_length=1, max_length=32, pattern=r"^[a-z0-9_-]+$")


class EventOut(BaseModel):
    id: UUID


class EventTextOut(BaseModel):
    id: UUID
    text: str


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_event(
    body: EventIn, principal: AdultPrincipalDep, sessions: SessionsDep, keyring: KeyringDep
) -> EventOut:
    async with user_session(sessions, principal.user_id) as session:
        event_id = await append_event(
            session,
            keyring,
            principal.user_id,
            source=body.source,
            trust="user_direct",
            text=body.text,
        )
    return EventOut(id=event_id)


@router.get("/{event_id}")
async def get_event(
    event_id: UUID, principal: AdultPrincipalDep, sessions: SessionsDep, keyring: KeyringDep
) -> EventTextOut:
    async with user_session(sessions, principal.user_id) as session:
        text = await read_event_text(session, keyring, event_id)
    if text is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "event not found")
    return EventTextOut(id=event_id, text=text)
