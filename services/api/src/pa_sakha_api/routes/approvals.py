"""Approval cards and the audit trail (ADR 0010, #35).

A pending action shows the exact tool and arguments, which arguments came from content the
user did not write, and what an id among them stands for. Approving runs exactly those
arguments; nothing else can be approved.
"""

from dataclasses import asdict
from datetime import UTC, datetime
from typing import Annotated, Any
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, HTTPException, Query, status
from opentelemetry import trace
from pydantic import BaseModel, field_validator

from pa_sakha_api.deps import AdultPrincipalDep, KeyringDep, SessionsDep
from pa_sakha_core.agent.guard import AUDIT_SHOWN, audit_trail, pending_actions, settle
from pa_sakha_core.agent.tools import user_tools
from pa_sakha_core.chat import recent_crisis
from pa_sakha_core.db.session import user_session

router = APIRouter(tags=["approvals"])


class ActionCard(BaseModel):
    id: UUID
    tool: str
    args: dict[str, Any]
    provenance: dict[str, str]
    reason: str
    tainted: bool
    expires_at: datetime
    names: dict[str, str] = {}  # per argument holding an id: the goal, item or fact it is


class DecisionIn(BaseModel):
    approve: bool
    timezone: str = "UTC"

    @field_validator("timezone")
    @classmethod
    def _known_zone(cls, value: str) -> str:
        try:
            ZoneInfo(value)
        except ZoneInfoNotFoundError, ValueError:
            raise ValueError("unknown time zone") from None
        return value


PAUSED = "actions are paused for now: this waits"


class DecisionOut(BaseModel):
    status: str
    reason: str
    result: str | None


class AuditOut(BaseModel):
    at: datetime
    tool: str
    outcome: str
    approver: str
    tainted: bool
    args: dict[str, Any]
    reason: str


@router.get("/v1/approvals")
async def list_pending(
    principal: AdultPrincipalDep, sessions: SessionsDep, keyring: KeyringDep
) -> list[ActionCard]:
    async with user_session(sessions, principal.user_id) as db:
        cards = await pending_actions(db, keyring, principal.user_id)
    return [ActionCard(**asdict(c)) for c in cards]


@router.post("/v1/approvals/{approval_id}")
async def decide_pending(
    approval_id: UUID,
    body: DecisionIn,
    principal: AdultPrincipalDep,
    sessions: SessionsDep,
    keyring: KeyringDep,
) -> DecisionOut:
    if body.approve:
        # After a crisis, Sakha's actions stop for a while (ADR 0011), a card made before it
        # too: it stays to be approved later. Saying no is always taken.
        async with user_session(sessions, principal.user_id) as db:
            paused = await recent_crisis(db, principal.user_id, datetime.now(UTC))
        if paused:
            return DecisionOut(status="pending", reason=PAUSED, result=None)
    # The action runs in the time zone its card was made in, so "tomorrow at 9" on the card
    # is still that; the approving device's zone only stands in for cards that recorded none.
    outcome = await settle(
        lambda made_in: user_tools(sessions, keyring, principal.user_id, made_in or body.timezone),
        sessions,
        keyring,
        principal.user_id,
        approval_id,
        approve=body.approve,
    )
    if outcome.approval_id is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "no pending approval")
    trace.get_current_span().set_attribute("pa_sakha.approval_refused", not body.approve)
    return DecisionOut(status=outcome.status, reason=outcome.reason, result=outcome.result)


@router.get("/v1/audit")
async def what_sakha_did(
    principal: AdultPrincipalDep,
    sessions: SessionsDep,
    keyring: KeyringDep,
    limit: Annotated[int, Query(ge=1, le=500)] = AUDIT_SHOWN,
) -> list[AuditOut]:
    """The latest `limit` things Sakha did or tried, newest first."""
    async with user_session(sessions, principal.user_id) as db:
        trail = await audit_trail(db, keyring, principal.user_id, limit=limit)
    return [AuditOut(**asdict(a)) for a in trail]
