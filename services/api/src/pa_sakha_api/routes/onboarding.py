"""The onboarding interview (#27): the questions, and the answers turned into a first plan."""

from dataclasses import asdict
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter
from pydantic import BaseModel, field_validator

from pa_sakha_api.deps import AdultPrincipalDep, KeyringDep, RuntimeDep, SessionsDep
from pa_sakha_core.db.models import UserSettings
from pa_sakha_core.db.session import user_session
from pa_sakha_core.onboarding import QUESTIONS, Answers, complete

router = APIRouter(tags=["onboarding"])


class QuestionOut(BaseModel):
    id: str
    prompt: str
    kind: str
    choices: tuple[str, ...]


class InterviewOut(BaseModel):
    done: bool
    questions: list[QuestionOut]


class OnboardingIn(BaseModel):
    answers: Answers
    timezone: str

    @field_validator("timezone")
    @classmethod
    def _known_zone(cls, value: str) -> str:
        try:
            ZoneInfo(value)
        except ZoneInfoNotFoundError, ValueError:
            raise ValueError("unknown time zone") from None
        return value


class WelcomeOut(BaseModel):
    message: str
    crisis: bool
    facts: int
    first_plan: UUID | None


@router.get("/v1/onboarding")
async def interview(principal: AdultPrincipalDep, sessions: SessionsDep) -> InterviewOut:
    async with user_session(sessions, principal.user_id) as db:
        settings = await db.get(UserSettings, principal.user_id)
    done = settings is not None and settings.onboarded_at is not None
    return InterviewOut(done=done, questions=[QuestionOut(**asdict(q)) for q in QUESTIONS])


@router.post("/v1/onboarding")
async def finish(
    body: OnboardingIn,
    principal: AdultPrincipalDep,
    sessions: SessionsDep,
    keyring: KeyringDep,
    runtime: RuntimeDep,
) -> WelcomeOut:
    welcome = await complete(
        runtime, sessions, keyring, principal.user_id, body.answers, body.timezone
    )
    return WelcomeOut(**asdict(welcome))
