"""Everything that waits for the person, in one call (ADR 0031): the questions Sakha asked,
the actions that need approval, and the facts it read and has not confirmed or that stand
against what it holds (A-62). Each client shows one count from this; the cards themselves
are answered through their own routes. A card put off with "Not now" leaves the inbox until it
comes back (A-60)."""

from dataclasses import asdict
from datetime import UTC, datetime
from uuid import UUID

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from pa_sakha_api.deps import AdultPrincipalDep, KeyringDep, SessionsDep
from pa_sakha_api.routes.approvals import ActionCard
from pa_sakha_api.routes.memory import UNSURE
from pa_sakha_api.routes.questions import QuestionCard
from pa_sakha_core.agent.guard import pending_actions
from pa_sakha_core.db.keyring import Keyring
from pa_sakha_core.db.models import CardKind
from pa_sakha_core.db.session import user_session
from pa_sakha_core.later import put_off, put_off_now
from pa_sakha_core.questions import open_questions
from pa_sakha_core.rights import FactView, knowledge

router = APIRouter(tags=["inbox"])


class InboxOut(BaseModel):
    questions: list[QuestionCard]
    approvals: list[ActionCard]
    to_confirm: list[FactView]


class LaterIn(BaseModel):
    kind: CardKind
    id: UUID


class LaterOut(BaseModel):
    until: datetime


async def _waiting(db: AsyncSession, keyring: Keyring, user_id: UUID, now: datetime) -> InboxOut:
    off = await put_off_now(db, now)
    asked = await open_questions(db, keyring, user_id, now=now)
    waiting = await pending_actions(db, keyring, user_id)
    unsure = await knowledge(db, keyring, user_id, UNSURE)
    return InboxOut(
        questions=[QuestionCard(**asdict(q)) for q in asked if ("question", q.id) not in off],
        approvals=[ActionCard(**asdict(a)) for a in waiting if ("approval", a.id) not in off],
        to_confirm=[f for f in unsure if ("fact", f.id) not in off],
    )


@router.get("/v1/inbox")
async def needs_you(
    principal: AdultPrincipalDep, sessions: SessionsDep, keyring: KeyringDep
) -> InboxOut:
    async with user_session(sessions, principal.user_id) as db:
        return await _waiting(db, keyring, principal.user_id, datetime.now(UTC))


@router.post("/v1/inbox/later")
async def not_now(
    card: LaterIn, principal: AdultPrincipalDep, sessions: SessionsDep, keyring: KeyringDep
) -> LaterOut:
    """Put a waiting card off: it comes back at the next ritual, the second time at the weekly
    review."""
    now = datetime.now(UTC)
    async with user_session(sessions, principal.user_id) as db:
        inbox = await _waiting(db, keyring, principal.user_id, now)
        cards = {"question": inbox.questions, "approval": inbox.approvals, "fact": inbox.to_confirm}
        if not any(c.id == card.id for c in cards[card.kind]):
            raise HTTPException(status.HTTP_404_NOT_FOUND, "no such card waiting")
        return LaterOut(until=await put_off(db, principal.user_id, card.kind, card.id, now))
