"""Everything that waits for the person, in one call (ADR 0031): the questions Sakha asked,
the actions that need approval, and the facts it read and has not confirmed or that stand
against what it holds (A-62). Each client shows one count from this; the cards themselves
are answered through their own routes."""

from dataclasses import asdict

from fastapi import APIRouter
from pydantic import BaseModel

from pa_sakha_api.deps import AdultPrincipalDep, KeyringDep, SessionsDep
from pa_sakha_api.routes.approvals import ActionCard
from pa_sakha_api.routes.memory import UNSURE
from pa_sakha_api.routes.questions import QuestionCard
from pa_sakha_core.agent.guard import pending_actions
from pa_sakha_core.db.session import user_session
from pa_sakha_core.questions import open_questions
from pa_sakha_core.rights import FactView, knowledge

router = APIRouter(tags=["inbox"])


class InboxOut(BaseModel):
    questions: list[QuestionCard]
    approvals: list[ActionCard]
    to_confirm: list[FactView]


@router.get("/v1/inbox")
async def needs_you(
    principal: AdultPrincipalDep, sessions: SessionsDep, keyring: KeyringDep
) -> InboxOut:
    async with user_session(sessions, principal.user_id) as db:
        asked = await open_questions(db, keyring, principal.user_id)
        waiting = await pending_actions(db, keyring, principal.user_id)
        unsure = await knowledge(db, keyring, principal.user_id, UNSURE)
    return InboxOut(
        questions=[QuestionCard(**asdict(q)) for q in asked],
        approvals=[ActionCard(**asdict(a)) for a in waiting],
        to_confirm=unsure,
    )
