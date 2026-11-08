"""Runs tool calls through the policy engine, approvals and the audit log (ADR 0010).

A call the policy allows runs at once; one that needs approval is stored with its exact,
sealed arguments and runs only when the user approves those arguments; a denied call never
runs. Every call, whatever its outcome, leaves an audit row.
"""

import asyncio
import dataclasses
import json
from collections.abc import AsyncGenerator, Callable, Iterable, Mapping
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any, Literal
from uuid import UUID, uuid7

from pydantic import BaseModel, ValidationError
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from pa_sakha_core.agent.policy import Call, Decision, Session, Tool, decide
from pa_sakha_core.agent.quarantine import Quarantine
from pa_sakha_core.db.keyring import Keyring
from pa_sakha_core.db.models import Approval, AuditEntry, AuditOutcome, Fact, Item
from pa_sakha_core.db.session import user_session
from pa_sakha_core.dump.extract import ItemContent
from pa_sakha_core.memory.gate import FactContent
from pa_sakha_core.memory.store import Sealer

APPROVAL_TTL = timedelta(hours=24)
# An approval still "approved" this long after the person decided has no record of having
# run: the process died between the claim and the run, or between the run and its record.
STALLED_AFTER = timedelta(minutes=5)
NO_RECORD = "you approved this, but Sakha has no record that it ran"


class CallContent(BaseModel):
    """The sealed part of an approval or audit row."""

    args: dict[str, Any]
    provenance: dict[str, str]
    reason: str
    # Where the card was made: its dates ("tomorrow at 9", stored as local text) mean that
    # zone's, whichever device approves it. None on audit rows and on older approvals.
    timezone: str | None = None


@dataclass(frozen=True)
class Outcome:
    status: Literal["executed", "pending", "denied", "failed"]
    reason: str
    result: str | None = None
    approval_id: UUID | None = None


class Guard:
    """One turn's gate for one user. Keeps the turn's count of side effects."""

    def __init__(
        self,
        tools: Iterable[Tool[Any]],
        sessions: async_sessionmaker[AsyncSession],
        keyring: Keyring,
        user_id: UUID,
        session: Session,
        *,
        model: str | None = None,
        timezone: str | None = None,
    ) -> None:
        self.tools = {t.name: t for t in tools}
        self._sessions, self._keyring, self._user_id = sessions, keyring, user_id
        self.session, self._model, self._timezone = session, model, timezone
        self._waiting: dict[str, UUID] = {}  # this turn's calls already waiting for the person
        # A model's response can hold several tool calls, which run at once: each is decided
        # alone, so the turn's cap on side effects and the one card for a repeated call hold.
        self._deciding = asyncio.Lock()

    async def call(
        self, name: str, args: dict[str, Any], quarantine: Quarantine | None = None
    ) -> Outcome:
        async with self._deciding:
            decided = await self._decide(name, args, quarantine)
        if isinstance(decided, Outcome):
            return decided
        tool, parsed, call, decision = decided
        try:
            result = await tool.run(parsed)
        except Exception as exc:
            await self._finish(call, decision, "failed", None)
            return Outcome("failed", type(exc).__name__)
        await self._finish(call, decision, "executed", None)
        if tool.untrusted_output:  # its output is now in the planner's context
            self.session = dataclasses.replace(self.session, tainted=True)
        return Outcome("executed", decision.reason, result)

    async def _decide(
        self, name: str, args: dict[str, Any], quarantine: Quarantine | None
    ) -> Outcome | tuple[Tool[Any], Any, Call, Decision]:
        """A call denied or put to the person (its outcome), or allowed: what runs it."""
        try:
            resolved, provenance = (quarantine or Quarantine()).resolve(args)
        except KeyError:
            decision = Decision("deny", "refers to content that was not read")
            return await self._finish(Call(name, args, {}), decision, "denied", None)
        call = Call(name, resolved, provenance)
        decision = decide(call, self.tools, self.session)
        if decision.verdict == "deny":
            return await self._finish(call, decision, "denied", None)
        tool = self.tools[name]
        try:
            parsed = tool.args.model_validate(resolved)
        except ValidationError:
            return await self._finish(call, Decision("deny", "invalid arguments"), "denied", None)
        if tool.check is not None and (why := await tool.check(parsed)) is not None:
            return await self._finish(call, Decision("deny", why), "denied", None)
        if (
            decision.verdict == "allow"
            and tool.hold is not None
            and (why := await tool.hold(parsed)) is not None
        ):
            decision = Decision("approve", why, decision.tainted)
        if tool.tier not in ("read", "ask"):
            self.session = dataclasses.replace(
                self.session, side_effects=self.session.side_effects + 1
            )
        if decision.verdict == "approve":
            # A model told "waiting for approval" sometimes makes the same call again (five
            # cards for one task in a trajectories run): the person is asked once.
            # A later turn asking the same thing again finds the card still waiting (two
            # cards to forget one name in the founder's live test, 2026-11-07).
            same = json.dumps([name, resolved], sort_keys=True, default=str)
            approval_id = self._waiting.get(same) or await self._still_waiting(tool, call, decision)
            if approval_id is None:
                approval_id = await self._request_approval(tool, call, decision)
            self._waiting[same] = approval_id
            return await self._finish(call, decision, "pending", approval_id)
        return tool, parsed, call, decision

    async def propose(
        self, name: str, args: dict[str, Any], reason: str, *, db: AsyncSession | None = None
    ) -> Outcome:
        """Sakha's own suggestion, such as a goal read from the user's dump: it never runs by
        itself and waits for the person, whatever the policy would allow (ADR 0024). With
        `db` (this user's open `user_session`) the card and its audit row are written in
        that transaction, so they are kept or lost together with what it came from."""
        tool = self.tools.get(name)
        call = Call(name, args, dict.fromkeys(args, "user"))
        if tool is None:
            return await self._finish(call, Decision("deny", "no such tool"), "denied", None, db)
        try:
            tool.args.model_validate(args)
        except ValidationError:
            denied = Decision("deny", "invalid arguments")
            return await self._finish(call, denied, "denied", None, db)
        decision = Decision("approve", reason)
        approval_id = await self._request_approval(tool, call, decision, db)
        return await self._finish(call, decision, "pending", approval_id, db)

    @asynccontextmanager
    async def _writing(self, db: AsyncSession | None) -> AsyncGenerator[AsyncSession]:
        """The caller's open transaction when one was given, else one of its own."""
        if db is not None:
            yield db
            return
        async with user_session(self._sessions, self._user_id) as own:
            yield own

    async def _still_waiting(self, tool: Tool[Any], call: Call, decision: Decision) -> UUID | None:
        """A card for this very call (same tool, schema, taint and arguments) the person has not
        answered yet and that has not expired."""
        wanted = json.dumps(call.args, sort_keys=True, default=str)
        async with user_session(self._sessions, self._user_id) as db:
            cards = await db.scalars(
                select(Approval).where(
                    Approval.user_id == self._user_id,
                    Approval.tool == tool.name,
                    Approval.schema_hash == tool.schema_hash,
                    Approval.tainted == decision.tainted,
                    Approval.status == "pending",
                    Approval.expires_at > datetime.now(UTC),
                )
            )
            sealer = Sealer(db, self._keyring, self._user_id)
            for card in cards:
                content = await sealer.open(CallContent, "approvals", card.id, card.content)
                if json.dumps(content.args, sort_keys=True, default=str) == wanted:
                    return card.id
        return None

    async def _request_approval(
        self, tool: Tool[Any], call: Call, decision: Decision, into: AsyncSession | None = None
    ) -> UUID:
        approval_id = uuid7()
        async with self._writing(into) as db:
            content = CallContent(
                args=dict(call.args),
                provenance=dict(call.provenance),
                reason=decision.reason,
                timezone=self._timezone,
            )
            sealer = Sealer(db, self._keyring, self._user_id)
            db.add(
                Approval(
                    id=approval_id,
                    user_id=self._user_id,
                    tool=tool.name,
                    schema_hash=tool.schema_hash,
                    tainted=decision.tainted,
                    reason=decision.reason,
                    expires_at=datetime.now(UTC) + APPROVAL_TTL,
                    content=await sealer.seal("approvals", approval_id, content),
                )
            )
        return approval_id

    async def _finish(
        self,
        call: Call,
        decision: Decision,
        outcome: AuditOutcome,
        approval_id: UUID | None,
        into: AsyncSession | None = None,
    ) -> Outcome:
        tool = self.tools.get(call.tool)
        async with self._writing(into) as db:
            await audit(db, self._keyring, self._user_id, call, decision, outcome,
                        tier=tool.tier if tool else "unknown", approver="policy",
                        model=self._model, approval_id=approval_id)  # fmt: skip
        # What the audit row says is what the caller is told (a "rejected" row is a denial).
        status = outcome if outcome != "rejected" else "denied"
        return Outcome(status, decision.reason, approval_id=approval_id)


async def audit(
    db: AsyncSession, keyring: Keyring, user_id: UUID, call: Call, decision: Decision,
    outcome: AuditOutcome, *, tier: str, approver: str, model: str | None,
    approval_id: UUID | None,
) -> None:  # fmt: skip
    entry_id = uuid7()
    content = CallContent(
        args=dict(call.args), provenance=dict(call.provenance), reason=decision.reason
    )
    db.add(
        AuditEntry(
            id=entry_id,
            user_id=user_id,
            tool=call.tool,
            tier=tier,
            verdict=decision.verdict,
            approver=approver,
            model=model,
            tainted=decision.tainted,
            outcome=outcome,
            approval_id=approval_id,
            content=await Sealer(db, keyring, user_id).seal("audit_log", entry_id, content),
        )
    )
    await db.flush()


Tools = Iterable[Tool[Any]]


async def settle(
    tools: Tools | Callable[[str | None], Tools],
    sessions: async_sessionmaker[AsyncSession],
    keyring: Keyring,
    user_id: UUID,
    approval_id: UUID,
    *,
    approve: bool,
) -> Outcome:
    """The user approves or rejects one pending action. An approved action runs with exactly
    the stored arguments; an expired one, or one whose tool changed since, does not run.
    `tools` may be a function of the time zone the card was made in (None when it recorded
    none), so the action's local dates mean what the card showed."""
    now = datetime.now(UTC)
    async with user_session(sessions, user_id) as db:
        claimed = await db.scalar(
            update(Approval)
            .where(Approval.id == approval_id, Approval.status == "pending")
            .values(status="approved" if approve else "rejected", decided_at=now)
            .returning(Approval)
        )
        if claimed is None:
            return Outcome("denied", "no pending approval")
        content = await Sealer(db, keyring, user_id).open(
            CallContent, "approvals", claimed.id, claimed.content
        )
        call = Call(claimed.tool, content.args, content.provenance)  # pyright: ignore[reportArgumentType]
        made = tools(content.timezone) if callable(tools) else tools
        tool = {t.name: t for t in made}.get(claimed.tool)
        stale = claimed.expires_at <= now or tool is None or tool.schema_hash != claimed.schema_hash
        if stale:
            claimed.status = "expired"
        if not approve or stale:
            reason = "expired or changed" if stale else "rejected by you"
            decision = Decision("deny", reason, claimed.tainted)
            await audit(db, keyring, user_id, call, decision, "rejected",
                        tier=tool.tier if tool else "unknown", approver="user", model=None,
                        approval_id=claimed.id)  # fmt: skip
            return Outcome("denied", reason, approval_id=claimed.id)
    assert tool is not None
    decision = Decision("allow", "approved by you", claimed.tainted)
    try:
        result = await tool.run(tool.args.model_validate(content.args))
        outcome: AuditOutcome = "executed"
    except Exception as exc:
        result, outcome = type(exc).__name__, "failed"
    async with user_session(sessions, user_id) as db:  # the outcome and its audit row, together
        await db.execute(
            update(Approval)
            .where(Approval.id == approval_id)
            .values(status="done" if outcome == "executed" else "failed")
        )
        await audit(db, keyring, user_id, call, decision, outcome, tier=tool.tier,
                    approver="user", model=None, approval_id=approval_id)  # fmt: skip
    if outcome == "failed":
        return Outcome("failed", result, approval_id=approval_id)
    return Outcome("executed", "approved by you", result, approval_id)


@dataclass(frozen=True)
class PendingAction:
    id: UUID
    tool: str
    args: dict[str, Any]
    provenance: dict[str, str]
    reason: str
    tainted: bool
    expires_at: datetime
    # What an id among the arguments stands for ("goal: Finish the thesis"), for the card to
    # say in words; the arguments themselves stay exactly what will run.
    names: dict[str, str] = field(default_factory=dict[str, str])


async def _names(db: AsyncSession, sealer: Sealer, args: Mapping[str, Any]) -> dict[str, str]:
    names: dict[str, str] = {}
    for key, value in args.items():
        try:
            row_id = UUID(str(value))
        except ValueError:
            continue
        if (item := await db.get(Item, row_id)) is not None:
            title = (await sealer.open(ItemContent, "items", item.id, item.content)).title
            names[key] = f"{item.kind}: {title}"
        elif (fact := await db.get(Fact, row_id)) is not None:
            known = await sealer.open(FactContent, "facts", fact.id, fact.content)
            names[key] = f"{known.subject}: {known.predicate} {known.value}"
    return names


async def pending_actions(db: AsyncSession, keyring: Keyring, user_id: UUID) -> list[PendingAction]:
    """Approval cards: the exact tool and arguments, and which came from untrusted content."""
    sealer = Sealer(db, keyring, user_id)
    rows = await db.scalars(
        select(Approval)
        .where(Approval.status == "pending", Approval.expires_at > datetime.now(UTC))
        .order_by(Approval.created_at)
    )
    cards: list[PendingAction] = []
    for row in rows:
        c = await sealer.open(CallContent, "approvals", row.id, row.content)
        cards.append(PendingAction(row.id, row.tool, c.args, c.provenance, row.reason,
                                   row.tainted, row.expires_at,
                                   await _names(db, sealer, c.args)))  # fmt: skip
    return cards


@dataclass(frozen=True)
class AuditView:
    at: datetime
    tool: str
    outcome: str
    approver: str
    tainted: bool
    args: dict[str, Any]
    reason: str


AUDIT_SHOWN = 100  # every tool call leaves a row, reads included: a year is thousands


async def audit_trail(
    db: AsyncSession,
    keyring: Keyring,
    user_id: UUID,
    *,
    now: datetime | None = None,
    limit: int = AUDIT_SHOWN,
) -> list[AuditView]:
    """What Sakha did or tried on the user's behalf, newest first, the latest `limit` of it:
    every row is opened, and the log grows for as long as the account lives (report 29,
    G6). An action the person approved that has no record of having run is listed as
    "unknown", so they are told rather than left to assume it happened (ADR 0030)."""
    sealer = Sealer(db, keyring, user_id)
    rows = await db.scalars(
        select(AuditEntry)
        .where(AuditEntry.user_id == user_id)
        .order_by(AuditEntry.at.desc(), AuditEntry.id)
        .limit(limit)
    )
    views: list[AuditView] = []
    for row in rows:
        c = await sealer.open(CallContent, "audit_log", row.id, row.content)
        views.append(AuditView(row.at, row.tool, row.outcome, row.approver, row.tainted,
                               c.args, c.reason))  # fmt: skip
    stalled = await db.scalars(
        select(Approval).where(
            Approval.status == "approved",
            Approval.decided_at <= (now or datetime.now(UTC)) - STALLED_AFTER,
        )
    )
    for lost in stalled:
        c = await sealer.open(CallContent, "approvals", lost.id, lost.content)
        at = lost.decided_at or lost.created_at
        views.append(AuditView(at, lost.tool, "unknown", "user", lost.tainted, c.args, NO_RECORD))
    return sorted(views, key=lambda v: v.at, reverse=True)[:limit]
