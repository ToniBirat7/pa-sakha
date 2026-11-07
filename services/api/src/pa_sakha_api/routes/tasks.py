"""Tasks (report 52 section 4): the work Sakha does beside the conversation, for the chat
screens to list and poll while a result is on its way."""

from dataclasses import asdict
from datetime import datetime
from uuid import UUID

from fastapi import APIRouter
from pydantic import BaseModel

from pa_sakha_api.deps import AdultPrincipalDep, KeyringDep, SessionsDep
from pa_sakha_core.db.session import user_session
from pa_sakha_core.tasks import list_tasks

router = APIRouter(tags=["tasks"])


class TaskOut(BaseModel):
    id: UUID
    kind: str
    status: str  # queued, running, done, held, needs_approval, failed
    source: str
    title: str  # the person's words the task is about
    say: str | None  # what it said, once done
    tainted: bool
    created_at: datetime
    finished_at: datetime | None
    reply_id: UUID | None  # the message that carries its result
    turn_id: UUID | None  # the person's message it answers


@router.get("/v1/tasks")
async def tasks(
    principal: AdultPrincipalDep,
    sessions: SessionsDep,
    keyring: KeyringDep,
    since: UUID | None = None,
) -> list[TaskOut]:
    """The person's tasks, oldest first: those opened after `since` and every one still
    queued or running."""
    async with user_session(sessions, principal.user_id) as db:
        listed = await list_tasks(db, keyring, principal.user_id, since=since)
    return [TaskOut(**asdict(t)) for t in listed]
