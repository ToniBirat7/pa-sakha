"""The life model's rules and reads (ADR 0024): which kind may sit under which, what a
routine's recurrence may say, and the tree queries planning and the pages need.

The database keeps a parent the same user's item and refuses cycles (migration 0018); these
rules are about meaning, so they live in code where a test can read them.
"""

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID, uuid7
from zoneinfo import ZoneInfo

from dateutil.rrule import rrulestr
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from pa_sakha_core.db.keyring import Keyring
from pa_sakha_core.db.models import Item, ItemKind
from pa_sakha_core.dump.extract import ItemContent
from pa_sakha_core.memory.store import Sealer

LIFE_KINDS: tuple[ItemKind, ...] = ("vision", "value", "goal", "project", "milestone", "routine")
# The kinds each kind may sit under; none means top level only. Values are principles that
# goals answer to, not containers, so nothing sits under a value except a note.
PARENTS: dict[ItemKind, frozenset[ItemKind]] = {
    "vision": frozenset(),
    "value": frozenset(),
    "goal": frozenset({"vision"}),
    "project": frozenset({"goal"}),
    "milestone": frozenset({"goal", "project"}),
    "routine": frozenset({"goal", "project"}),
    "task": frozenset({"goal", "project", "milestone", "routine"}),
    "commitment": frozenset({"goal", "project", "milestone"}),
    "note": frozenset(LIFE_KINDS),
}
# A routine repeats at most daily; anything finer is a reminder, not part of a life.
FREQUENCIES = frozenset({"DAILY", "WEEKLY", "MONTHLY", "YEARLY"})


class LifeRuleError(ValueError):
    """A write the life model does not allow; the message says why, for the model or user."""


def check_parent(kind: ItemKind, parent_kind: str | None) -> None:
    if parent_kind is not None and parent_kind not in PARENTS[kind]:
        raise LifeRuleError(f"a {kind} cannot sit under a {parent_kind}")


def check_recurrence(rule: str, start: datetime) -> str:
    """An RFC 5545 RRULE, for example FREQ=WEEKLY;BYDAY=MO,WE,FR; returns it normalized."""
    text = rule.strip().upper().removeprefix("RRULE:")
    try:
        rrulestr(text, dtstart=start)
    except (ValueError, TypeError) as exc:
        raise LifeRuleError(f"not a recurrence rule: {rule!r}") from exc
    freq = next((p.removeprefix("FREQ=") for p in text.split(";") if p.startswith("FREQ=")), "")
    if freq not in FREQUENCIES:
        raise LifeRuleError("a routine repeats daily, weekly, monthly or yearly")
    return text


async def subtree(session: AsyncSession, root: UUID) -> list[Item]:
    """The item and everything under it, in one query; the caller's row-level security
    applies, so only the user's own items come back."""
    tree = select(Item.id).where(Item.id == root).cte("tree", recursive=True)
    tree = tree.union(select(Item.id).where(Item.parent_id == tree.c.id))
    query = select(Item).where(Item.id.in_(select(tree.c.id))).order_by(Item.created_at, Item.id)
    return list(await session.scalars(query))


async def ancestors(session: AsyncSession, item_id: UUID) -> list[Item]:
    """The item's parents up to the top, nearest first."""
    chain: list[Item] = []
    item = await session.get(Item, item_id)
    while item is not None and item.parent_id is not None:
        item = await session.get(Item, item.parent_id)
        if item is not None:
            chain.append(item)
    return chain


async def parent_kind(session: AsyncSession, parent_id: UUID | None) -> str | None:
    """The parent's kind; a parent the caller cannot see (row-level security) is an error."""
    if parent_id is None:
        return None
    kind = await session.scalar(select(Item.kind).where(Item.id == parent_id))
    if kind is None:
        raise LifeRuleError(f"no item {parent_id}")
    return kind


async def add_life_item(
    session: AsyncSession,
    keyring: Keyring,
    user_id: UUID,
    kind: ItemKind,
    title: str,
    *,
    why: str | None = None,
    parent_id: UUID | None = None,
    target_at: datetime | None = None,
    recurrence: str | None = None,
    now: datetime,
) -> UUID:
    """A vision, value, goal, project, milestone or routine, placed under its parent. Only the
    user's own words reach here (a tool call, onboarding); never untrusted content."""
    if kind not in LIFE_KINDS:
        raise LifeRuleError(f"{kind} is not part of the life model; add it as an item")
    check_parent(kind, await parent_kind(session, parent_id))
    if recurrence is not None and kind != "routine":
        raise LifeRuleError("only a routine repeats")
    rule = check_recurrence(recurrence, now) if recurrence else None
    item_id = uuid7()
    sealer = Sealer(session, keyring, user_id)
    content = ItemContent(title=title, quote=title, why=why)
    session.add(
        Item(id=item_id, user_id=user_id, kind=kind, parent_id=parent_id, target_at=target_at,
             recurrence=rule, content=await sealer.seal("items", item_id, content))
    )  # fmt: skip
    await session.flush()
    return item_id


async def _open_life(
    session: AsyncSession, keyring: Keyring, user_id: UUID
) -> tuple[list[Item], dict[UUID, str]]:
    """The user's open life items, oldest first, and their titles."""
    rows = list(
        await session.scalars(
            select(Item)
            .where(Item.user_id == user_id, Item.status == "open", Item.kind.in_(LIFE_KINDS))
            .order_by(Item.created_at, Item.id)
        )
    )
    sealer = Sealer(session, keyring, user_id)
    titles = {i.id: (await sealer.open(ItemContent, "items", i.id, i.content)).title for i in rows}
    return rows, titles


@dataclass(frozen=True)
class Serves:
    """What an item placed under a life item is for, so a plan can weigh it and say it."""

    title: str  # the goal above; the life item itself when no goal is above it
    by: datetime | None  # the earliest date on the way up: a milestone's before its goal's


async def serves(session: AsyncSession, keyring: Keyring, user_id: UUID) -> dict[UUID, Serves]:
    """By the id of each open life item: what a task sitting under it serves."""
    rows, titles = await _open_life(session, keyring, user_id)
    by_id = {i.id: i for i in rows}
    found: dict[UUID, Serves] = {}
    for item in rows:
        chain, parent = [item], item.parent_id
        while parent is not None and (higher := by_id.get(parent)) is not None:
            chain.append(higher)
            parent = higher.parent_id
        goal = next((i for i in chain if i.kind == "goal"), item)
        dates = [i.target_at for i in chain if i.target_at is not None]
        found[item.id] = Serves(titles[goal.id], min(dates, default=None))
    return found


async def outline(session: AsyncSession, keyring: Keyring, user_id: UUID, zone: ZoneInfo) -> str:
    """The user's open life items as an indented outline with ids, for the model to place new
    items and to cite the goal behind a plan."""
    rows, titles = await _open_life(session, keyring, user_id)
    children: dict[UUID | None, list[Item]] = {}
    known = set(titles)
    for item in rows:
        children.setdefault(item.parent_id if item.parent_id in known else None, []).append(item)
    lines: list[str] = []

    def walk(parent: UUID | None, depth: int) -> None:
        for item in children.get(parent, []):
            extra = [f"by {item.target_at.astimezone(zone):%Y-%m-%d}"] if item.target_at else []
            extra += [f"{item.progress}%"] if item.progress is not None else []
            extra += [item.recurrence] if item.recurrence else []
            note = f" ({', '.join(extra)})" if extra else ""
            lines.append(f"{'  ' * depth}[item {item.id}] {item.kind}: {titles[item.id]}{note}")
            walk(item.id, depth + 1)

    walk(None, 0)
    return "\n".join(lines)
