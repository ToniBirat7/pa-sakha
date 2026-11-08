"""Question cards (ADR 0028, #117): what Sakha asked instead of guessing.

Each card offers two to four answers and always takes something else in the person's own
words. Answering sends what they said into the conversation as their next message, so the
reply comes back from this call; a card answered on one device is gone from the others.
"""

import asyncio
from dataclasses import asdict
from datetime import datetime
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, HTTPException, Request, status
from pydantic import BaseModel, Field, field_validator

from pa_sakha_api.deps import AdultPrincipalDep, KeyringDep, RuntimeDep, Said, SessionsDep
from pa_sakha_api.routes.chat import TurnOut, in_crisis, run_turn, too_many
from pa_sakha_api.routes.talk import tell_talks
from pa_sakha_api.turns import TooManyTurnsError, Turns
from pa_sakha_core.db.session import user_session
from pa_sakha_core.questions import MAX_OPEN, Answer, AnswerError, open_questions, settle

router = APIRouter(tags=["questions"])


class QuestionCard(BaseModel):
    id: UUID
    header: str
    question: str
    options: list[str]
    multi: bool
    tainted: bool  # asked in a turn that had read content the user did not write
    expires_at: datetime
    ritual: bool = False  # raised by a ritual (the evening's card of facts)
    confirms: bool = False  # a card of facts, after a stretch or at evening: a tap keeps them


class AnswerIn(BaseModel):
    id: UUID
    chosen: list[str] = Field(default=[], max_length=4)
    other: Said | None = Field(default=None, max_length=500)
    skip: bool = False


class AnswersIn(BaseModel):
    answers: list[AnswerIn] = Field(min_length=1, max_length=MAX_OPEN)
    timezone: str = Field(description="IANA time zone of the device")

    @field_validator("timezone")
    @classmethod
    def _known_zone(cls, value: str) -> str:
        try:
            ZoneInfo(value)
        except ZoneInfoNotFoundError, ValueError:
            raise ValueError("unknown time zone") from None
        return value


class AnswersOut(BaseModel):
    # Sakha's reply to what was answered; null when every card was skipped or already closed.
    turn: TurnOut | None


@router.get("/v1/questions")
async def waiting(
    principal: AdultPrincipalDep, sessions: SessionsDep, keyring: KeyringDep
) -> list[QuestionCard]:
    async with user_session(sessions, principal.user_id) as db:
        cards = await open_questions(db, keyring, principal.user_id)
    return [QuestionCard(**asdict(c)) for c in cards]


@router.post(
    "/v1/questions/answers", responses={429: {"description": "Too many turns running at once"}}
)
async def answer(
    request: Request,
    body: AnswersIn,
    principal: AdultPrincipalDep,
    sessions: SessionsDep,
    keyring: KeyringDep,
    runtime: RuntimeDep,
) -> AnswersOut:
    answers = [Answer(a.id, tuple(a.chosen), a.other, a.skip) for a in body.answers]

    async def answered(_say: object) -> TurnOut | AnswerError | None:
        # Settled and answered in one task, as a chat turn is: settled first and answered
        # after, a client that left between the two lost the answer, its card closed and no
        # message stored for the sweep to find.
        try:
            async with user_session(sessions, principal.user_id) as db:
                said = await settle(db, keyring, principal.user_id, answers)
        except AnswerError as exc:  # the person's mistake, not a turn that failed
            return exc
        if said is None:
            return None
        turn = await run_turn(
            principal, sessions, keyring, runtime, said.text, body.timezone,
            tainted=said.tainted, read=said.own_words, provider_data=said.provider_data,
        )  # fmt: skip
        if turn.reply and not turn.held:  # a Talk open on another screen says it too
            await tell_talks(
                request.app.state, principal.user_id, turn.reply, cloud=not turn.provider_data
            )
        return turn

    turns: Turns = request.app.state.turns
    urgent = any(a.other and in_crisis(a.other, None) for a in body.answers)
    try:
        _, task = turns.start(principal.user_id, answered, urgent=urgent)
    except TooManyTurnsError:
        raise too_many() from None
    turn = await asyncio.shield(task)
    if isinstance(turn, AnswerError):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(turn))
    return AnswersOut(turn=turn)
