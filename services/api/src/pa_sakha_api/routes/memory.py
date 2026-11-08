"""What Sakha knows (#32): see, confirm, correct, delete and explain facts; see, correct and
delete what was kept from a day (ADR 0034); export everything.

Deletes are the user's own and take effect at once (ADR 0021): a fact goes with its versions,
and a captured event goes with the items, the episodes and the facts built only from it.
"""

from dataclasses import asdict
from datetime import date, datetime
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, Response, status
from pydantic import BaseModel, Field

from pa_sakha_api.deps import AdultPrincipalDep, KeyringDep, Said, SessionsDep
from pa_sakha_core.coverage import coverage
from pa_sakha_core.db.session import user_session
from pa_sakha_core.memory.pages import read_pages
from pa_sakha_core.memory.retrieve import retrieve
from pa_sakha_core.memory.store import confirm, correct, forget
from pa_sakha_core.rights import (
    Ahead,
    EpisodeChange,
    EpisodeView,
    Export,
    FactView,
    Why,
    correct_episode,
    delete_event,
    episodes,
    export,
    export_markdown,
    fact_view,
    forget_episode,
    knowledge,
    why,
)

router = APIRouter(tags=["memory"])


class DomainGroup(BaseModel):
    domain: str
    facts: list[FactView]
    total: int


class KnowledgeOut(BaseModel):
    groups: list[DomainGroup]  # active facts
    to_confirm: list[FactView]  # inferred facts waiting for the user


class CoverageLine(BaseModel):
    area: str
    state: Literal["live", "snapshot", "told", "not_seen"]
    says: str
    as_of: datetime | None


UNSURE = ("pending", "conflict")  # waiting for the person: read and not confirmed, or in conflict


def needs_second_step(fact: FactView) -> bool:
    """A-39 and A-61: health and money, and anything else held as highly sensitive."""
    return fact.sensitivity == "high" or fact.domain in ("health", "money")


class CorrectionIn(BaseModel):
    value: Said = Field(min_length=1, max_length=2_000)


class DeletedOut(BaseModel):
    items: int
    facts: int
    facts_kept: int
    people: int


def _missing(what: str) -> HTTPException:
    return HTTPException(status.HTTP_404_NOT_FOUND, f"{what} not found")


@router.get("/v1/memory")
async def what_sakha_knows(
    principal: AdultPrincipalDep,
    sessions: SessionsDep,
    keyring: KeyringDep,
    per_domain: int = Query(50, ge=1, le=500),
) -> KnowledgeOut:
    async with user_session(sessions, principal.user_id) as session:
        facts = await knowledge(session, keyring, principal.user_id)
    domains: dict[str, list[FactView]] = {}
    to_confirm: list[FactView] = []
    for fact in facts:
        if fact.status in UNSURE:
            to_confirm.append(fact)
        else:
            domains.setdefault(fact.domain, []).append(fact)
    return KnowledgeOut(
        groups=[
            DomainGroup(domain=domain, facts=group[:per_domain], total=len(group))
            for domain, group in domains.items()
        ],
        to_confirm=to_confirm,
    )


@router.get("/v1/memory/facts")
async def facts_in_domain(
    principal: AdultPrincipalDep,
    sessions: SessionsDep,
    keyring: KeyringDep,
    domain: str,
    offset: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=500),
) -> list[FactView]:
    async with user_session(sessions, principal.user_id) as session:
        facts = await knowledge(session, keyring, principal.user_id)
    shown = [fact for fact in facts if fact.status not in UNSURE and fact.domain == domain]
    return shown[offset : offset + limit]


# What one search shows: a screenful, ranked as a chat turn's memory is.
SEARCH_LIMIT = 30


@router.get("/v1/memory/search")
async def search_what_sakha_knows(
    principal: AdultPrincipalDep,
    sessions: SessionsDep,
    keyring: KeyringDep,
    q: Annotated[str, Query(min_length=1, max_length=200)],
) -> list[FactView]:
    """The person's facts that match `q`, best first, found as a chat turn finds them (across
    the ways of writing, "my brother" for his name, a name that sounds the same). The person's
    own screen shows their highly sensitive facts too, so the search does; nothing is counted
    as used."""
    async with user_session(sessions, principal.user_id) as session:
        hits = await retrieve(
            session, keyring, principal.user_id, q, limit=SEARCH_LIMIT, include_sensitive=True,
            include_pending=True, mark_used=False,
        )  # fmt: skip
        views = [await fact_view(session, keyring, principal.user_id, h.fact_id) for h in hits]
    return [v for v in views if v is not None]


@router.get("/v1/memory/coverage")
async def what_sakha_sees(
    principal: AdultPrincipalDep, sessions: SessionsDep, keyring: KeyringDep
) -> list[CoverageLine]:
    """What Sakha sees, was told and does not see, area by area (ADR 0029)."""
    async with user_session(sessions, principal.user_id) as session:
        lines = await coverage(session, keyring, principal.user_id)
    return [CoverageLine(**asdict(line)) for line in lines]


class PageOut(BaseModel):
    path: str
    markdown: str
    cites: list[UUID]
    version: int
    compiled_at: datetime
    line_ids: list[UUID | None] = []


@router.get("/v1/memory/pages")
async def compiled_pages(
    principal: AdultPrincipalDep, sessions: SessionsDep, keyring: KeyringDep
) -> list[PageOut]:
    """The markdown pages compiled from active facts (#31): core.md, style.md, routines.md,
    one page per person or project, index.md and log.md."""
    async with user_session(sessions, principal.user_id) as session:
        pages = await read_pages(session, keyring, principal.user_id)
    return [PageOut(**vars(p)) for p in pages]


@router.get("/v1/memory/facts/{fact_id}/why")
async def why_sakha_knows(
    fact_id: UUID, principal: AdultPrincipalDep, sessions: SessionsDep, keyring: KeyringDep
) -> Why:
    async with user_session(sessions, principal.user_id) as session:
        explained = await why(session, keyring, principal.user_id, fact_id)
    if explained is None:
        raise _missing("fact")
    return explained


class ConfirmIn(BaseModel):
    deliberate: bool = Field(
        default=False,
        description="Sent from the second step that shows the fact in full: a health, money "
        "or other highly sensitive fact is never confirmed with one tap (A-61)",
    )


@router.post(
    "/v1/memory/facts/{fact_id}/confirm",
    status_code=status.HTTP_204_NO_CONTENT,
    responses={422: {"description": "A sensitive fact confirmed without the second step"}},
)
async def confirm_fact(
    fact_id: UUID,
    principal: AdultPrincipalDep,
    sessions: SessionsDep,
    keyring: KeyringDep,
    body: ConfirmIn | None = None,
) -> None:
    async with user_session(sessions, principal.user_id) as session:
        view = await fact_view(session, keyring, principal.user_id, fact_id)
        if view is None:
            raise _missing("fact")
        if needs_second_step(view) and not (body and body.deliberate):
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT, "confirm this fact on its own screen"
            )
        await confirm(session, keyring, principal.user_id, fact_id)


# Shown as it is by both apps; the gate's own reason is for the code, not the person.
NOT_KEPT = (
    "That reads as part of the conversation, not a fact about you, so the fact stays as it was."
)


@router.patch(
    "/v1/memory/facts/{fact_id}",
    responses={422: {"description": "The new value is not one memory keeps"}},
)
async def correct_fact(
    fact_id: UUID,
    body: CorrectionIn,
    principal: AdultPrincipalDep,
    sessions: SessionsDep,
    keyring: KeyringDep,
) -> FactView:
    """The corrected value becomes a new fact at user trust; the old one is superseded."""
    async with user_session(sessions, principal.user_id) as session:
        outcome = await correct(session, keyring, principal.user_id, fact_id, body.value)
        if outcome.fact_id is None and outcome.reason == "no such fact":
            raise _missing("fact")
        if outcome.fact_id is None:  # the gate refused the value: the fact is as it was
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, NOT_KEPT)
        view = await fact_view(session, keyring, principal.user_id, outcome.fact_id)
    assert view is not None  # written in this transaction
    return view


@router.delete("/v1/memory/facts/{fact_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_fact(fact_id: UUID, principal: AdultPrincipalDep, sessions: SessionsDep) -> None:
    async with user_session(sessions, principal.user_id) as session:
        if not await forget(session, principal.user_id, fact_id):
            raise _missing("fact")


@router.get(
    "/v1/memory/episodes",
    responses={422: {"description": "`before_day` given without `before_id`, or the reverse"}},
)
async def what_was_kept_from_my_days(
    principal: AdultPrincipalDep,
    sessions: SessionsDep,
    keyring: KeyringDep,
    since: date | None = None,
    until: date | None = None,
    limit: Annotated[int, Query(ge=1, le=500)] = 100,
    before_day: date | None = None,
    before_id: UUID | None = None,
) -> list[EpisodeView]:
    """What happened and what the person said they felt, the newest day first. The next
    page starts after the day and id of the last episode of the one before."""
    if (before_day is None) != (before_id is None):
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "give before_day and before_id together"
        )
    before = (before_day, before_id) if before_day and before_id else None
    async with user_session(sessions, principal.user_id) as session:
        return await episodes(session, keyring, principal.user_id, since, until, limit, before)


@router.patch(
    "/v1/memory/episodes/{episode_id}",
    responses={422: {"description": "A day still to come, or a field that cannot be changed"}},
)
async def correct_my_day(
    episode_id: UUID,
    body: EpisodeChange,
    principal: AdultPrincipalDep,
    sessions: SessionsDep,
    keyring: KeyringDep,
) -> EpisodeView:
    """The day, the people, the places and the feeling; the person's own words stay as said."""
    async with user_session(sessions, principal.user_id) as session:
        try:
            view = await correct_episode(session, keyring, principal.user_id, episode_id, body)
        except Ahead:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT, "that day has not happened yet"
            ) from None
    if view is None:
        raise _missing("episode")
    return view


@router.delete("/v1/memory/episodes/{episode_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_my_day(
    episode_id: UUID, principal: AdultPrincipalDep, sessions: SessionsDep
) -> None:
    async with user_session(sessions, principal.user_id) as session:
        if not await forget_episode(session, principal.user_id, episode_id):
            raise _missing("episode")


@router.delete("/v1/dumps/{event_id}")
async def delete_dump(
    event_id: UUID, principal: AdultPrincipalDep, sessions: SessionsDep
) -> DeletedOut:
    """Delete what the user said and every memory built only from it."""
    async with user_session(sessions, principal.user_id) as session:
        deleted = await delete_event(session, principal.user_id, event_id)
    if deleted is None:
        raise _missing("dump")
    return DeletedOut(**vars(deleted))


@router.get("/v1/export", response_model=None)
async def export_everything(
    principal: AdultPrincipalDep,
    sessions: SessionsDep,
    keyring: KeyringDep,
    format: Literal["json", "markdown"] = "json",
) -> Export | Response:
    async with user_session(sessions, principal.user_id) as session:
        data = await export(session, keyring, principal.user_id)
    if format == "markdown":
        return Response(export_markdown(data), media_type="text/markdown; charset=utf-8")
    return data
