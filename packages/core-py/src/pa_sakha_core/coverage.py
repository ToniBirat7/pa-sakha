"""The coverage map (ADR 0029): what Sakha sees, what it was told, and what it does not see.

A view compiled from connections, files, items and facts, never written by hand. Every line is
one of four states: live (a connection reads it now), snapshot (something the person handed
over, with its date), told (what the person said, with the latest date) or not seen. The areas
Sakha does not look at are always listed, so "I cannot see that" is a statement from data and
not a guess. Counts only: nothing here quotes a fact, and private facts are counted, never
named.

Areas come from structure (calendar, files, people, goals, routines, tasks) and from the life
area each fact carries (`memory.gate.Area`). A fact stored before areas existed, or one that
fits none, counts under "About you".
"""

from dataclasses import dataclass
from datetime import datetime
from typing import Literal
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from pa_sakha_core.db.keyring import Keyring
from pa_sakha_core.db.models import Attachment, Connection, Item
from pa_sakha_core.memory.gate import Area
from pa_sakha_core.rights import knowledge

State = Literal["live", "snapshot", "told", "not_seen"]


@dataclass(frozen=True)
class Line:
    area: str
    state: State
    says: str
    as_of: datetime | None = None  # the latest thing behind this line


# What Sakha does not look at, said the same way to everyone. The first two are never read by
# decision (ADR 0012); the rest have no route today, and the person can always tell or share.
UNSEEN: tuple[tuple[str, str], ...] = (
    (
        "Messages and calls",
        "I do not read WhatsApp, Viber, Messenger, SMS or call logs. I know a message only "
        "when you paste or forward it to me.",
    ),
    (
        "Other apps and notifications",
        "I never read your screen, your notifications or what other apps show.",
    ),
    (
        "Social media",
        "I do not see what you post, follow or like. You can share one post or page with me.",
    ),
    (
        "Searches, browsing and what you watch",
        "I do not see your search, browsing or watch history. Tell me, or share a link.",
    ),
    ("Location", "I do not know where you are unless you say."),
)


NO_BANK = "I do not see your bank, wallet or card."
PRIVATE = "which I keep out of anything written for someone else"

# The life areas a fact about the person can carry: the line's title, and what it says while
# nothing has been told. Health, money and faith are private: counted, kept to the person.
ABOUT: tuple[tuple[Area, str, str], ...] = (
    ("work", "Work", "You have not told me about your work."),
    ("learning", "Learning", "You have not told me what you are studying or learning."),
    ("health", "Health", "You have told me nothing about your health."),
    ("money", "Money", f"{NO_BANK} I know only the amounts you tell me."),
    ("home", "Home", "You have not told me about your home or who you live with."),
    (
        "relationships",
        "Family and relationships",
        "You have not told me about your family or the people you look after.",
    ),
    (
        "community",
        "Faith, festivals and community",
        "You have not told me about your faith, the festivals you keep or the groups you "
        "belong to.",
    ),
    ("interests", "Interests", "You have not told me what you like, watch or read."),
)
KEPT_PRIVATE: tuple[Area, ...] = ("health", "money", "community")


def _count(n: int, one: str, many: str | None = None) -> str:
    return f"{n} {one if n == 1 else many or one + 's'}"


async def coverage(db: AsyncSession, keyring: Keyring, user_id: UUID) -> list[Line]:
    """Inside `user_session`. Live and snapshot sources first, then what was told, then what
    is not seen."""
    lines: list[Line] = []

    calendar = await db.scalar(
        select(Connection).where(
            Connection.user_id == user_id, Connection.provider == "google_calendar"
        )
    )
    if calendar is not None and calendar.status == "active":
        lines.append(
            Line(
                "Calendar",
                "live",
                "Google Calendar, read only. Event titles are other people's words too, so I "
                "never act on what one says.",
                calendar.synced_at,
            )
        )
    else:
        broken = calendar is not None
        lines.append(
            Line(
                "Calendar",
                "not_seen",
                "The connection to Google Calendar stopped working; connect it again."
                if broken
                else "Not connected. I know only the dates you tell me.",
            )
        )

    files, others, latest = (
        await db.execute(
            select(
                func.count(),
                func.count().filter(Attachment.trust == "external"),
                func.max(Attachment.created_at),
            ).where(Attachment.user_id == user_id)
        )
    ).one()
    if files:
        theirs = (
            f", {others} written by someone else, which I read as their words and not yours"
            if others
            else ""
        )
        lines.append(
            Line(
                "Files and pages",
                "snapshot",
                f"{_count(files, 'file or page', 'files and pages')} you gave me{theirs}. "
                "Each is as it was on the day you gave it.",
                latest,
            )
        )
    else:
        lines.append(
            Line("Files and pages", "not_seen", "None yet. You can give me a file or a link.")
        )

    counted = await db.execute(
        select(Item.kind, func.count())
        .where(Item.user_id == user_id, Item.status == "open")
        .group_by(Item.kind)
    )
    kinds: dict[str, int] = {kind: n for kind, n in counted}
    newest_item = await db.scalar(
        select(func.max(Item.created_at)).where(Item.user_id == user_id, Item.status == "open")
    )
    aims = sum(kinds.get(k, 0) for k in ("vision", "value", "goal", "project", "milestone"))
    if aims:
        parts = [
            _count(kinds[k], k)
            for k in ("vision", "value", "goal", "project", "milestone")
            if kinds.get(k)
        ]
        lines.append(Line("Goals and projects", "told", ", ".join(parts) + ".", newest_item))
    else:
        lines.append(
            Line(
                "Goals and projects",
                "not_seen",
                "You have not told me what you are working toward.",
            )
        )
    if kinds.get("routine"):
        lines.append(
            Line("Routines", "told", _count(kinds["routine"], "routine") + ".", newest_item)
        )
    else:
        lines.append(Line("Routines", "not_seen", "You have not told me any routine."))
    doing = kinds.get("task", 0) + kinds.get("commitment", 0)
    lines.append(
        Line(
            "Tasks and promises",
            "told" if doing else "not_seen",
            f"{_count(kinds.get('task', 0), 'open task')}, "
            f"{_count(kinds.get('commitment', 0), 'promise')}, "
            f"{_count(kinds.get('note', 0), 'note')}."
            if doing or kinds.get("note")
            else "Nothing on your list yet.",
            newest_item if doing else None,
        )
    )

    facts = await knowledge(db, keyring, user_id)
    sure = [f for f in facts if f.status != "pending"]
    people = {f.subject for f in sure if f.subject != "you"}
    newest_fact = max((f.recorded_at for f in sure), default=None)
    if people:
        lines.append(
            Line(
                "People",
                "told",
                f"{_count(len(people), 'person', 'people')} you told me about.",
                newest_fact,
            )
        )
    else:
        lines.append(Line("People", "not_seen", "You have not told me who you plan around."))
    mine = [f for f in sure if f.subject == "you"]
    for area, title, nothing in ABOUT:
        here = [f for f in mine if f.domain == area]
        if not here:
            lines.append(Line(title, "not_seen", nothing))
            continue
        said = f"{_count(len(here), 'thing')} you told me"
        if area in KEPT_PRIVATE:
            said += f", {PRIVATE}"
        if area == "money":
            said += f". {NO_BANK[:-1]}"
        lines.append(Line(title, "told", said + ".", max(f.recorded_at for f in here)))
    sorted_areas = {area for area, _, _ in ABOUT}
    about = [f for f in mine if f.domain not in sorted_areas]
    private = sum(f.sensitivity == "high" for f in about)
    unsure = len(facts) - len(sure)
    if about or unsure:
        parts: list[str] = []
        if about:
            parts.append(f"{_count(len(about), 'other thing')} you told me about yourself")
        if private:
            parts.append(f"{_count(private, 'fact')} about health or money, {PRIVATE}")
        if unsure:
            parts.append(
                f"{_count(unsure, 'thing')} I read from what you said and have not confirmed "
                "with you"
            )
        said = "; ".join(parts)
        said = said[0].upper() + said[1:]
        newest = max((f.recorded_at for f in about), default=newest_fact)
        lines.append(Line("About you", "told", said + ".", newest))
    else:
        lines.append(
            Line("About you", "not_seen", "You have told me nothing else about yourself yet.")
        )

    return lines + [Line(area, "not_seen", says) for area, says in UNSEEN]


STATE_WORDS: dict[State, str] = {
    "live": "live",
    "snapshot": "as given",
    "told": "you told me",
    "not_seen": "not seen",
}


def as_text(lines: list[Line]) -> str:
    """The map for a model to answer from: one line per area."""
    return "\n".join(
        f"{line.area} ({STATE_WORDS[line.state]}"
        + (f", latest {line.as_of:%Y-%m-%d}" if line.as_of else "")
        + f"): {line.says}"
        for line in lines
    )
