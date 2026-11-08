"""Compiled memory pages (#31, ADR 0006): markdown built from active facts, for people and
models to read.

Pages are compiled, not written: each line is one active fact, so a page cites its facts by
construction, cannot say anything memory does not hold, and changes only where its facts
changed (no whole-profile rewrites). Highly sensitive facts stay out of pages, because core.md
goes into every conversation; they are still found by retrieval when they are relevant.
Expired facts (their end date has passed) stay out too.

Layout: core.md, style.md, routines.md, one page per entity (people/, projects/, places/,
organizations/, things/) and index.md. log.md is rendered from the consolidation runs.
vision.md and goals/<slug>.md are compiled from the goal hierarchy (ADR 0024) the same way,
one item per line, and cite item ids. recent.md is the dated log of the last two weeks: items
added, done or dropped and facts learned, each line citing its row. A replaced value stays out:
a correction and a real change look alike in storage, and a corrected value was never true.
It records what happened, never how the person felt (A-24), and like log.md it is rendered
when read, not stored, because it changes with every capture.

Episodes (ADR 0034) are rendered when read too: the last two weeks of them in recent.md as the
person's own words, without what they said they felt, and days/<year>-<month>.md with all of
each. An episode that may not be read back in a turn (`episodes.may_be_shown`) is in neither.
"""

import difflib
import re
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass, field, replace
from datetime import UTC, date, datetime, timedelta
from uuid import UUID, uuid7
from zoneinfo import ZoneInfo

from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from pa_sakha_core.db.keyring import Keyring
from pa_sakha_core.db.models import (
    ACTIONABLE_KINDS,
    PAGE_AREAS,
    ConsolidationRun,
    Entity,
    Episode,
    Fact,
    Item,
    Page,
    PageKind,
    UserSettings,
)
from pa_sakha_core.dump.extract import EpisodeContent, ItemContent
from pa_sakha_core.episodes import may_be_shown
from pa_sakha_core.life import LIFE_KINDS
from pa_sakha_core.memory.gate import SELF, FactContent
from pa_sakha_core.memory.store import (
    EntityContent,
    Sealer,
    StoredFact,
    load_entities,
    load_facts,
    one_writer,
)

FOLDERS = {
    "person": "people",
    "project": "projects",
    "place": "places",
    "organization": "organizations",
    "thing": "things",
}
# One compiled page per life area (report 53 section 5, layer 2): what memory holds filed
# under it, about the person and about others, read whole by the `read_page` tool when a turn
# is about that area. Health and money have no page (A-39: never a tap, never a whole page);
# "other" is the extractor's own area for what fits none, and a fact filed under no area
# (`general`, the default) is on no page but core.md. The pages table keeps one page per kind
# and area (`pages.area`, migration 0073).
AREA_PAGES = PAGE_AREAS
AREA_TITLES = {
    "work": "Work", "learning": "Learning", "home": "Home", "relationships": "Relationships",
    "community": "Community", "interests": "Interests", "other": "Other areas",
}  # fmt: skip
CORE_SECTIONS = (
    ("Who you are", frozenset({"biographical", "belief"})),
    ("Goals", frozenset({"goal_context"})),
    ("Boundaries and rules", frozenset({"boundary", "rule"})),
    ("Other things you told me", frozenset({"world", "relationship"})),
)
STYLE_KINDS = frozenset({"stated_pref", "revealed_pref"})
# core.md is in every chat prompt, and nothing bounded it: 405 lines for a person with 400
# facts of their own, the largest part of the prompt (report 30, X3b). A prompt carries this
# many of its lines; the page itself stays whole, and retrieval and search_memory find the
# rest as they find every other fact.
CORE_LINES = 60
# Which lines stay, when not all can: what the person told Sakha to do or never do always
# stays, whatever the count; then who they are, what they are working toward, what they
# hold true, and last the facts about others and the world. Within a kind, the newest.
ALWAYS_KINDS = frozenset({"boundary", "rule"})
CORE_ORDER = ("biographical", "goal_context", "belief", "relationship", "world")
MORE = "({n} more things you were told are not listed here: search_memory finds them)"


def within_budget(kinds: dict[UUID, str]) -> set[UUID]:
    """The facts of core.md a prompt shows, given each fact's kind (`CORE_LINES`). A row id
    is a UUIDv7, so the larger id is the newer fact."""
    kept = {i for i, kind in kinds.items() if kind in ALWAYS_KINDS}

    def rank(fact_id: UUID) -> tuple[int, int]:
        kind = kinds[fact_id]
        place = CORE_ORDER.index(kind) if kind in CORE_ORDER else len(CORE_ORDER)
        return place, -fact_id.int

    rest = sorted((i for i in kinds if i not in kept), key=rank)
    return kept | set(rest[: max(0, CORE_LINES - len(kept))])


class PageContent(BaseModel):
    """The sealed part of a page. `line_ids` gives the fact behind each markdown line (None
    for headings), so a model reading the page can cite what it used."""

    path: str
    markdown: str
    line_ids: list[UUID | None] = []

    def for_model(self, keep: set[UUID] | None = None) -> str:
        """The page with the fact behind each line; with `keep`, only those facts' lines, a
        heading only when a line under it stays, and a last line saying how many are left out."""
        lines = self.markdown.splitlines()
        ids = (self.line_ids + [None] * len(lines))[: len(lines)]
        marked = [
            f"[{i}] {line[2:]}" if i else line
            for line, i in zip(lines, ids, strict=True)
            if i is None or keep is None or i in keep
        ]
        left_out = len(lines) - len(marked)
        if not left_out:
            return "\n".join(marked)
        shown: list[str] = []
        for n, line in enumerate(marked):
            below = next((later for later in marked[n + 1 :] if later), "## ")
            if line.startswith("## ") and below.startswith("## "):
                if shown and not shown[-1]:
                    shown.pop()
                continue
            shown.append(line)
        return "\n".join(shown) + "\n\n" + MORE.format(n=left_out)


@dataclass(frozen=True)
class Draft:
    kind: PageKind
    anchor: UUID | None
    path: str
    markdown: str
    cites: tuple[UUID, ...]
    line_ids: tuple[UUID | None, ...] = ()
    goal_id: UUID | None = None
    area: str | None = None


@dataclass(frozen=True)
class Compiled:
    changed: int = 0
    removed: int = 0
    lines: int = 0  # lines added or removed across pages: the churn metric


@dataclass(frozen=True)
class PageView:
    path: str
    markdown: str
    cites: list[UUID]
    version: int
    compiled_at: datetime
    line_ids: list[UUID | None] = field(default_factory=list[UUID | None])


@dataclass
class _Section:
    title: str
    lines: list[tuple[str, UUID]] = field(default_factory=list[tuple[str, UUID]])


def slug(name: str) -> str:
    return re.sub(r"[^\w]+", "-", name.casefold()).strip("-_") or "unnamed"


def _line(fact: StoredFact) -> str:
    value = fact.content.value.replace("\n", " ").strip()
    return f"- {fact.content.predicate}: {value}"


def _render(
    kind: PageKind, anchor: UUID | None, path: str, title: str, sections: list[_Section]
) -> Draft:
    out: list[tuple[str, UUID | None]] = [(f"# {title}", None)]
    for section in sections:
        if not section.lines:
            continue
        out += [("", None), (f"## {section.title}", None)] if section.title else [("", None)]
        out += sorted(section.lines)
    markdown = "\n".join(text for text, _ in out) + "\n"
    cites = tuple(sorted(i for _, i in out if i is not None))
    return Draft(kind, anchor, path, markdown, cites, tuple(i for _, i in out))


def draft_pages(
    facts: list[StoredFact], entities: dict[UUID, tuple[str, str]], now: datetime
) -> list[Draft]:
    """Pure: the pages these facts make. `entities` maps id to (type, name)."""
    usable = [
        f
        for f in facts
        if f.row.status == "active"
        and not f.content.off_the_pages
        and (f.row.valid_to is None or f.row.valid_to > now)
    ]
    core = [_Section(title) for title, _ in CORE_SECTIONS]
    style, routines = _Section(""), _Section("")
    about: dict[UUID, _Section] = defaultdict(lambda: _Section(""))
    for fact in usable:
        entry = (_line(fact), fact.row.id)
        subject = fact.row.subject_entity_id
        if fact.row.kind == "routine":
            who = "" if subject is None else f"{entities.get(subject, ('', '?'))[1]}: "
            routines.lines.append((f"- {who}{entry[0][2:]}", fact.row.id))
        elif subject is not None and subject in entities:
            about[subject].lines.append(entry)
        elif fact.row.kind in STYLE_KINDS:
            style.lines.append(entry)
        else:
            section = next(
                (
                    s
                    for s, (_, kinds) in zip(core, CORE_SECTIONS, strict=True)
                    if fact.row.kind in kinds
                ),
                core[-1],
            )
            section.lines.append(entry)
    drafts: list[Draft] = []
    for kind, path, title, sections in (
        ("core", "core.md", "About you", core),
        ("style", "style.md", "How you like help", [style]),
        ("routines", "routines.md", "Routines", [routines]),
    ):
        if any(s.lines for s in sections):
            drafts.append(_render(kind, None, path, title, sections))  # pyright: ignore[reportArgumentType]
    taken: set[str] = set()
    for entity_id, section in sorted(about.items(), key=lambda kv: entities[kv[0]][1].casefold()):
        entity_type, name = entities[entity_id]
        path = f"{FOLDERS.get(entity_type, 'things')}/{slug(name)}.md"
        if path in taken:  # two people with one name
            path = path.removesuffix(".md") + f"-{str(entity_id)[-6:]}.md"
        taken.add(path)
        drafts.append(_render("entity", entity_id, path, name, [section]))
    by_area: dict[str, _Section] = defaultdict(lambda: _Section(""))
    for fact in usable:
        if fact.content.domain not in AREA_PAGES:
            continue
        subject = fact.row.subject_entity_id
        who = f"{entities[subject][1]}: " if subject is not None and subject in entities else ""
        by_area[fact.content.domain].lines.append((f"- {who}{_line(fact)[2:]}", fact.row.id))
    for area in AREA_PAGES:
        if area in by_area:
            drawn = _render("area", None, f"areas/{area}.md", AREA_TITLES[area], [by_area[area]])
            drafts.append(replace(drawn, area=area))
    if drafts:
        lines = [
            f"- {d.path}: {len(d.cites)} {'fact' if len(d.cites) == 1 else 'facts'}" for d in drafts
        ]
        cites = tuple(sorted({c for d in drafts for c in d.cites}))
        drafts.append(
            Draft("index", None, "index.md", "# Index\n\n" + "\n".join(lines) + "\n", cites)
        )
    return drafts


type LifeItem = tuple[Item, ItemContent]
NEXT_ACTIONS = 7  # open tasks and commitments a goal page lists, soonest due first


def _life_line(item: Item, content: ItemContent, zone: ZoneInfo) -> str:
    extra = [f"by {item.target_at.astimezone(zone):%Y-%m-%d}"] if item.target_at else []
    extra += [f"due {item.due_at.astimezone(zone):%Y-%m-%d}"] if item.due_at else []
    extra += [f"{item.progress}%"] if item.progress is not None else []
    extra += [item.recurrence] if item.recurrence else []
    return f"- {content.title}" + (f" ({', '.join(extra)})" if extra else "")


def draft_life_pages(items: list[LifeItem], zone: ZoneInfo) -> list[Draft]:
    """Pure: vision.md and a page per open goal, from the user's open items."""
    open_items = [(i, c) for i, c in items if i.status == "open"]
    by_id = {i.id: (i, c) for i, c in open_items}
    children: dict[UUID, list[LifeItem]] = defaultdict(list)
    for item, content in open_items:
        if item.parent_id is not None and item.parent_id in by_id:
            children[item.parent_id].append((item, content))

    def under(root: UUID) -> list[LifeItem]:
        found: list[LifeItem] = []
        for child in children.get(root, []):
            found += [child, *under(child[0].id)]
        return found

    def entries(pairs: list[LifeItem]) -> list[tuple[str, UUID]]:
        return [(_life_line(i, c, zone), i.id) for i, c in pairs]

    def of(kind: str) -> list[LifeItem]:
        return [(i, c) for i, c in open_items if i.kind == kind]

    goals = of("goal")
    sections = [
        _Section("Vision", entries(of("vision"))),
        _Section("Values", entries(of("value"))),
        _Section("Goals", entries(goals)),
    ]
    drafts: list[Draft] = []
    if any(s.lines for s in sections):
        drafts.append(_render("vision", None, "vision.md", "Vision", sections))
    taken: set[str] = set()
    for goal, content in goals:
        below = under(goal.id)
        actions = sorted(
            ((i, c) for i, c in below if i.kind in ACTIONABLE_KINDS and i.kind != "note"),
            key=lambda p: (p[0].due_at is None, p[0].due_at or goal.created_at, p[0].id),
        )[:NEXT_ACTIONS]
        page = [
            _Section("Why", [(f"- {content.why}", goal.id)] if content.why else []),
            _Section("Where it stands", [(_life_line(goal, content, zone), goal.id)]),
            *(
                _Section(title, entries([(i, c) for i, c in below if i.kind == kind]))
                for title, kind in (
                    ("Projects", "project"), ("Milestones", "milestone"), ("Routines", "routine")
                )
            ),
            _Section("Next actions", entries(actions)),
            _Section("Notes", entries([(i, c) for i, c in below if i.kind == "note"])),
        ]  # fmt: skip
        path = f"goals/{slug(content.title)}.md"
        if path in taken:
            path = path.removesuffix(".md") + f"-{str(goal.id)[-6:]}.md"
        taken.add(path)
        drafted = _render("goal", None, path, content.title, page)
        drafts.append(
            Draft(drafted.kind, None, path, drafted.markdown, drafted.cites, drafted.line_ids,
                  goal_id=goal.id)
        )  # fmt: skip
    return drafts


async def _life_items(sealer: Sealer, session: AsyncSession) -> list[LifeItem]:
    """Open life items and the open items under them, decrypted."""
    rows = await session.scalars(
        select(Item).where(
            Item.status == "open",
            Item.kind.in_(LIFE_KINDS) | Item.parent_id.is_not(None),
        )
    )
    return [(i, await sealer.open(ItemContent, "items", i.id, i.content)) for i in rows]


RECENT_DAYS = 14
RECENT_LINES = 120  # about 3,000 tokens, the low end of ADR 0024's budget


Kept = tuple[Episode, EpisodeContent]


def render_recent(
    items: list[LifeItem],
    facts: list[StoredFact],
    zone: ZoneInfo,
    now: datetime,
    episodes: Sequence[Kept] = (),
) -> tuple[str, list[UUID]] | None:
    """Pure: recent.md and the rows it cites, newest day first. Highly sensitive facts stay
    out, as in core.md."""
    since = (now - timedelta(days=RECENT_DAYS)).astimezone(zone).date()
    days: dict[date, list[tuple[str, UUID]]] = defaultdict(list)

    def on(moment: datetime | None) -> date | None:
        day = moment.astimezone(zone).date() if moment else None
        return day if day is not None and day >= since else None

    for item, content in items:
        if day := on(item.created_at):
            days[day].append((f"- Added {item.kind}: {content.title}", item.id))
        if item.status != "open" and (day := on(item.updated_at)):
            days[day].append((f"- {item.status.capitalize()}: {content.title}", item.id))
    for fact in facts:
        if fact.content.off_the_pages:
            continue
        who = "you" if fact.content.subject == SELF else fact.content.subject
        said = f"{who}: {fact.content.predicate} {fact.content.value}"
        if day := on(fact.row.recorded_at):
            days[day].append((f"- Learned {said}", fact.row.id))
    for row, kept in episodes:
        if row.day >= since:
            days[row.day].append((f"- You said: {kept.quote}", row.id))
    if not days:
        return None
    sections = [_Section(f"{day:%Y-%m-%d (%A)}", days[day]) for day in sorted(days, reverse=True)]
    kept, count = list[_Section](), 0
    for section in sections:
        if count + len(section.lines) > RECENT_LINES and kept:
            break
        kept.append(section)
        count += len(section.lines)
    out: list[tuple[str, UUID | None]] = [("# Recent", None)]
    for section in kept:  # days stay newest first; _render would sort them
        out += [("", None), (f"## {section.title}", None), *sorted(section.lines)]
    markdown = "\n".join(text for text, _ in out) + "\n"
    return markdown, sorted({i for _, i in out if i is not None})


def render_months(episodes: Sequence[Kept]) -> list[tuple[str, str, list[UUID]]]:
    """Pure: a page for each month that has episodes (path, markdown, the rows it cites), each
    day's in the person's words with who was there, where, and what they said they felt."""
    months: dict[tuple[int, int], list[Kept]] = defaultdict(list)
    for row, kept in episodes:
        months[row.day.year, row.day.month].append((row, kept))
    pages: list[tuple[str, str, list[UUID]]] = []
    for (year, month), held in sorted(months.items()):
        out = [f"# {date(year, month, 1):%B %Y}"]
        last: date | None = None
        for row, kept in sorted(held, key=lambda k: (k[0].day, k[0].id)):
            if row.day != last:
                out += ["", f"## {row.day:%Y-%m-%d (%A)}"]
                last = row.day
            more = [
                f"with {', '.join(kept.people)}" if kept.people else "",
                f"at {', '.join(kept.places)}" if kept.places else "",
                f"felt: {kept.feeling}" if kept.feeling else "",
            ]
            said = "; ".join(m for m in more if m)
            out.append(f"- {kept.quote} ({said})" if said else f"- {kept.quote}")
        cites = sorted(row.id for row, _ in held)
        pages.append((f"days/{year}-{month:02d}.md", "\n".join(out) + "\n", cites))
    return pages


async def _episodes(sealer: Sealer, session: AsyncSession) -> list[Kept]:
    rows = await session.scalars(select(Episode).order_by(Episode.day, Episode.id))
    kept = [
        (row, await sealer.open(EpisodeContent, "episodes", row.id, row.content)) for row in rows
    ]
    return [(row, content) for row, content in kept if may_be_shown(content)]


async def _recent_items(sealer: Sealer, session: AsyncSession, since: datetime) -> list[LifeItem]:
    rows = await session.scalars(
        select(Item).where((Item.created_at >= since) | (Item.updated_at >= since))
    )
    return [(i, await sealer.open(ItemContent, "items", i.id, i.content)) for i in rows]


def _churn(old: str, new: str) -> int:
    return sum(
        1
        for line in difflib.ndiff(old.splitlines(), new.splitlines())
        if line.startswith(("+ ", "- "))
    )


async def _entities(sealer: Sealer, session: AsyncSession) -> dict[UUID, tuple[str, str]]:
    loaded: list[tuple[Entity, EntityContent]] = await load_entities(sealer, session)
    return {e.id: (e.type, c.name) for e, c in loaded}


async def compile_pages(
    session: AsyncSession, keyring: Keyring, user_id: UUID, now: datetime | None = None
) -> Compiled:
    """Bring the stored pages in line with active facts; only pages whose text changed are
    written. Call inside `user_session`.

    It holds the person's row like any writer of memory. Two compiles at once (the capture
    workflow and a screen reading the pages) each found no page and each added it, and the
    database refused the second; and a compile that read the facts while a write changed one
    could store a page of the old value after the write's trigger had dropped it."""
    now = now or datetime.now(UTC)
    await one_writer(session, user_id)
    sealer = Sealer(session, keyring, user_id)
    drafts = draft_pages(
        await load_facts(sealer, session, ("active",)), await _entities(sealer, session), now
    )
    zone = await session.scalar(
        select(UserSettings.timezone).where(UserSettings.user_id == user_id)
    )
    drafts += draft_life_pages(await _life_items(sealer, session), ZoneInfo(zone or "UTC"))
    stored = {
        (p.kind, p.anchor, p.goal_id, p.area): p
        for p in await session.scalars(select(Page).where(Page.user_id == user_id))
    }
    changed = lines = 0
    for draft in drafts:
        page = stored.pop((draft.kind, draft.anchor, draft.goal_id, draft.area), None)
        content = PageContent(
            path=draft.path, markdown=draft.markdown, line_ids=list(draft.line_ids)
        )
        if page is None:
            page_id = uuid7()
            session.add(
                Page(
                    id=page_id,
                    user_id=user_id,
                    kind=draft.kind,
                    anchor=draft.anchor,
                    goal_id=draft.goal_id,
                    area=draft.area,
                    cites=list(draft.cites),
                    compiled_at=now,
                    content=await sealer.seal("pages", page_id, content),
                )
            )
            changed += 1
            lines += draft.markdown.count("\n")
            continue
        old = await sealer.open(PageContent, "pages", page.id, page.content)
        if old == content and list(page.cites) == list(draft.cites):
            continue
        lines += _churn(old.markdown, draft.markdown)
        page.content = await sealer.seal("pages", page.id, content)
        page.cites, page.version, page.compiled_at = list(draft.cites), page.version + 1, now
        changed += 1
    for page in stored.values():
        old = await sealer.open(PageContent, "pages", page.id, page.content)
        lines += old.markdown.count("\n")
        await session.delete(page)
    await session.flush()
    return Compiled(changed, len(stored), lines)


def render_log(runs: list[ConsolidationRun]) -> str:
    """log.md: what each night changed, newest first, from the run counts."""
    out = ["# Log", ""]
    for run in sorted(runs, key=lambda r: r.local_day, reverse=True):
        out.append(
            f"- {run.local_day.isoformat()}: {run.pages_changed} pages updated, "
            f"{run.pages_removed} removed, {run.lines_changed} lines changed; "
            f"{run.facts_expired} expired, {run.conflicts} to settle, {run.orphans} unlinked"
        )
    if len(out) == 2:
        out.append("No consolidation has run yet.")
    return "\n".join(out) + "\n"


async def read_pages(
    session: AsyncSession, keyring: Keyring, user_id: UUID, now: datetime | None = None
) -> list[PageView]:
    """Every page, compiling first when the facts a page needs have changed or it is missing.
    Call inside `user_session`."""
    await compile_pages(session, keyring, user_id, now)
    sealer = Sealer(session, keyring, user_id)
    views: list[PageView] = []
    for page in await session.scalars(select(Page).where(Page.user_id == user_id)):
        content = await sealer.open(PageContent, "pages", page.id, page.content)
        views.append(
            PageView(
                content.path,
                content.markdown,
                list(page.cites),
                page.version,
                page.compiled_at,
                line_ids=list(content.line_ids),
            )
        )
    now = now or datetime.now(UTC)
    zone = await session.scalar(
        select(UserSettings.timezone).where(UserSettings.user_id == user_id)
    )
    episodes = await _episodes(sealer, session)
    recent = render_recent(
        await _recent_items(sealer, session, now - timedelta(days=RECENT_DAYS + 1)),
        await load_facts(sealer, session, ("active",)),
        ZoneInfo(zone or "UTC"),
        now,
        episodes,
    )
    if recent is not None:
        views.append(PageView("recent.md", *recent, version=1, compiled_at=now))
    for path, markdown, cites in render_months(episodes):
        views.append(PageView(path, markdown, cites, version=1, compiled_at=now))
    runs = list(
        await session.scalars(select(ConsolidationRun).where(ConsolidationRun.user_id == user_id))
    )
    last = max((r.finished_at or r.started_at for r in runs), default=now)
    views.append(PageView("log.md", render_log(runs), [], len(runs), last))
    order = {
        "core.md": 0, "vision.md": 1, "recent.md": 2, "style.md": 3, "routines.md": 4,
        "index.md": 9, "log.md": 10,
    }  # fmt: skip
    return sorted(views, key=lambda v: (order.get(v.path, 5), v.path))


@dataclass(frozen=True)
class CorePage:
    text: str  # core.md with the id of the fact behind each line
    facts: dict[UUID, FactContent]  # the facts it cites, so a citation can be shown


async def area_page(
    session: AsyncSession, keyring: Keyring, user_id: UUID, area: str
) -> str | None:
    """One life area's page for a model, whole, with the fact behind each line (`read_page`),
    compiled if a change dropped it; None when the area has no page. Call inside
    `user_session`."""
    if area not in AREA_PAGES:
        return None
    sealer = Sealer(session, keyring, user_id)
    for attempt in range(2):
        page = await session.scalar(
            select(Page).where(Page.user_id == user_id, Page.kind == "area", Page.area == area)
        )
        if page is not None:
            content = await sealer.open(PageContent, "pages", page.id, page.content)
            return content.for_model()
        if attempt == 0:
            await compile_pages(session, keyring, user_id)
    return None


async def core_page(session: AsyncSession, keyring: Keyring, user_id: UUID) -> CorePage | None:
    """core.md for the conversation prompt, compiled if a forget or correction removed it.
    Call inside `user_session`. A line whose fact has ended since the page was compiled, or
    is kept off the pages now (`FactContent.off_the_pages`, a rule that became stricter), is
    left out: no trigger fires when a date passes, and a page compiled earlier can hold either."""
    sealer = Sealer(session, keyring, user_id)
    now = datetime.now(UTC)
    for attempt in range(2):
        page = await session.scalar(
            select(Page).where(Page.user_id == user_id, Page.kind == "core")
        )
        if page is not None:
            content = await sealer.open(PageContent, "pages", page.id, page.content)
            rows = list(await session.scalars(select(Fact).where(Fact.id.in_(page.cites))))
            opened = {f.id: await sealer.open(FactContent, "facts", f.id, f.content) for f in rows}
            usable = {
                f.id: f.kind
                for f in rows
                if (f.valid_to is None or f.valid_to > now) and not opened[f.id].off_the_pages
            }
            keep = within_budget(usable)
            facts = {fact_id: opened[fact_id] for fact_id in keep}
            return CorePage(content.for_model(keep), facts)
        if attempt == 0:
            await compile_pages(session, keyring, user_id)
    return None
