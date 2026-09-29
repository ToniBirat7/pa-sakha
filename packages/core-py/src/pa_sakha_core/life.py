"""The life model's rules and reads (ADR 0024): which kind may sit under which, what a
routine's recurrence may say, and the tree queries planning and the pages need.

The database keeps a parent the same user's item and refuses cycles (migration 0018); these
rules are about meaning, so they live in code where a test can read them.
"""

from datetime import datetime
from uuid import UUID

from dateutil.rrule import rrulestr
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from pa_sakha_core.db.models import Item, ItemKind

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
