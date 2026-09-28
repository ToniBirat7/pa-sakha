"""Ritual settings, today's rituals, one-tap actions on items, and nudge feedback (#29)."""

from datetime import UTC, datetime, time
from typing import Literal
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert

from pa_sakha_api.deps import AdultPrincipalDep, KeyringDep, SessionsDep
from pa_sakha_core.db.models import DailyRitual, Item, Nudge, UserSettings
from pa_sakha_core.db.session import user_session
from pa_sakha_core.memory.store import Sealer
from pa_sakha_core.rituals import Priority, RitualContent, mark_engaged

router = APIRouter(tags=["rituals"])


class SettingsIn(BaseModel):
    timezone: str
    morning_at: time = time(7, 30)
    evening_at: time = time(21, 0)
    weekly_day: int = Field(default=6, ge=0, le=6, description="Monday is 0")
    rituals_on: bool = True
    quiet_start: time = time(22, 0)
    quiet_end: time = time(7, 0)
    nudge_budget: int = Field(default=3, ge=0, le=10)
    muted: list[str] = []

    @field_validator("timezone")
    @classmethod
    def _known_zone(cls, value: str) -> str:
        try:
            ZoneInfo(value)
        except ZoneInfoNotFoundError, ValueError:
            raise ValueError("unknown time zone") from None
        return value


class RitualOut(BaseModel):
    id: UUID
    kind: str
    local_day: str
    status: str
    text: str
    priorities: list[Priority]


class SnoozeIn(BaseModel):
    until: datetime


class NudgeIn(BaseModel):
    outcome: Literal["acted", "dismissed", "snoozed", "muted"]


def _missing(what: str) -> HTTPException:
    return HTTPException(status.HTTP_404_NOT_FOUND, f"{what} not found")


@router.get("/v1/me/settings")
async def get_settings(principal: AdultPrincipalDep, sessions: SessionsDep) -> SettingsIn:
    async with user_session(sessions, principal.user_id) as db:
        row = await db.get(UserSettings, principal.user_id)
    if row is None:
        raise _missing("settings")
    return SettingsIn.model_validate(row, from_attributes=True)


@router.put("/v1/me/settings")
async def put_settings(
    body: SettingsIn, principal: AdultPrincipalDep, sessions: SessionsDep
) -> SettingsIn:
    values = body.model_dump()
    async with user_session(sessions, principal.user_id) as db:
        upsert = pg_insert(UserSettings).values(user_id=principal.user_id, **values)
        await db.execute(
            upsert.on_conflict_do_update(
                index_elements=[UserSettings.user_id],
                set_={**values, "updated_at": datetime.now(UTC)},
            )
        )
    return body


@router.get("/v1/rituals/today")
async def todays_rituals(
    principal: AdultPrincipalDep, sessions: SessionsDep, keyring: KeyringDep
) -> list[RitualOut]:
    async with user_session(sessions, principal.user_id) as db:
        settings = await db.get(UserSettings, principal.user_id)
        if settings is None:
            return []
        today = datetime.now(UTC).astimezone(ZoneInfo(settings.timezone)).date()
        sealer = Sealer(db, keyring, principal.user_id)
        out: list[RitualOut] = []
        for row in await db.scalars(
            select(DailyRitual)
            .where(DailyRitual.local_day == today)
            .order_by(DailyRitual.created_at)
        ):
            content = await sealer.open(RitualContent, "rituals", row.id, row.content)
            out.append(
                RitualOut(
                    id=row.id,
                    kind=row.kind,
                    local_day=row.local_day.isoformat(),
                    status=row.status,
                    text=content.text,
                    priorities=content.priorities,
                )
            )
    return out


@router.post("/v1/rituals/{ritual_id}/accept", status_code=status.HTTP_204_NO_CONTENT)
async def accept_ritual(
    ritual_id: UUID, principal: AdultPrincipalDep, sessions: SessionsDep
) -> None:
    async with user_session(sessions, principal.user_id) as db:
        done = await db.scalar(
            update(DailyRitual)
            .where(DailyRitual.id == ritual_id)
            .values(
                status="accepted",
                completed_at=func.coalesce(DailyRitual.completed_at, datetime.now(UTC)),
            )
            .returning(DailyRitual.id)
        )
    if done is None:
        raise _missing("ritual")


async def _set_item(sessions: SessionsDep, user_id: UUID, item_id: UUID, **values: object) -> None:
    async with user_session(sessions, user_id) as db:
        changed = await db.scalar(
            update(Item)
            .where(Item.id == item_id, Item.status == "open")
            .values(updated_at=datetime.now(UTC), **values)
            .returning(Item.id)
        )
        if changed is not None:
            await mark_engaged(db, user_id, datetime.now(UTC))
    if changed is None:
        raise _missing("open item")


@router.post("/v1/items/{item_id}/done", status_code=status.HTTP_204_NO_CONTENT)
async def item_done(item_id: UUID, principal: AdultPrincipalDep, sessions: SessionsDep) -> None:
    await _set_item(sessions, principal.user_id, item_id, status="done")


@router.post("/v1/items/{item_id}/drop", status_code=status.HTTP_204_NO_CONTENT)
async def item_drop(item_id: UUID, principal: AdultPrincipalDep, sessions: SessionsDep) -> None:
    await _set_item(sessions, principal.user_id, item_id, status="dropped")


@router.post("/v1/items/{item_id}/snooze", status_code=status.HTTP_204_NO_CONTENT)
async def item_snooze(
    item_id: UUID, body: SnoozeIn, principal: AdultPrincipalDep, sessions: SessionsDep
) -> None:
    """A new reminder time; the reminder fires again at it (once per due time)."""
    if body.until.tzinfo is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "until needs a time zone")
    await _set_item(sessions, principal.user_id, item_id, remind_at=body.until)


@router.post("/v1/nudges/{nudge_id}", status_code=status.HTTP_204_NO_CONTENT)
async def nudge_feedback(
    nudge_id: UUID, body: NudgeIn, principal: AdultPrincipalDep, sessions: SessionsDep
) -> None:
    """Feedback on a proactive message; muting a kind stops it until unmuted in settings."""
    async with user_session(sessions, principal.user_id) as db:
        kind = await db.scalar(
            update(Nudge)
            .where(Nudge.id == nudge_id)
            .values(outcome=body.outcome)
            .returning(Nudge.kind)
        )
        if kind is None:
            raise _missing("nudge")
        if body.outcome == "muted":
            settings = await db.get(UserSettings, principal.user_id)
            if settings is not None and kind not in settings.muted:
                settings.muted = [*settings.muted, kind]
