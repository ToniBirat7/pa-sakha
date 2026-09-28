"""Compiled memory pages (#31, ADR 0006): markdown built from active facts, for people and
models to read.

Pages are compiled, not written: each line is one active fact, so a page cites its facts by
construction, cannot say anything memory does not hold, and changes only where its facts
changed (no whole-profile rewrites). Highly sensitive facts stay out of pages, because core.md
goes into every conversation; they are still found by retrieval when they are relevant.
Expired facts (their end date has passed) stay out too.

Layout: core.md, style.md, routines.md, one page per entity (people/, projects/, places/,
organizations/, things/) and index.md. log.md is rendered from the consolidation runs.
"""

import difflib
import re
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import UTC, datetime
from uuid import UUID, uuid7

from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from pa_sakha_core.db.keyring import Keyring
from pa_sakha_core.db.models import ConsolidationRun, Entity, Fact, Page, PageKind
from pa_sakha_core.memory.gate import FactContent
from pa_sakha_core.memory.store import (
    EntityContent,
    Sealer,
    StoredFact,
    load_entities,
    load_facts,
)

FOLDERS = {
    "person": "people",
    "project": "projects",
    "place": "places",
    "organization": "organizations",
    "thing": "things",
}
CORE_SECTIONS = (
    ("Who you are", frozenset({"biographical", "belief"})),
    ("Goals", frozenset({"goal_context"})),
    ("Boundaries and rules", frozenset({"boundary", "rule"})),
    ("Other things you told me", frozenset({"world", "relationship"})),
)
STYLE_KINDS = frozenset({"stated_pref", "revealed_pref"})


class PageContent(BaseModel):
    """The sealed part of a page. `line_ids` gives the fact behind each markdown line (None
    for headings), so a model reading the page can cite what it used."""

    path: str
    markdown: str
    line_ids: list[UUID | None] = []

    def for_model(self) -> str:
        lines = self.markdown.splitlines()
        ids = (self.line_ids + [None] * len(lines))[: len(lines)]
        return "\n".join(
            f"[{i}] {line[2:]}" if i else line for line, i in zip(lines, ids, strict=True)
        )


@dataclass(frozen=True)
class Draft:
    kind: PageKind
    anchor: UUID | None
    path: str
    markdown: str
    cites: tuple[UUID, ...]
    line_ids: tuple[UUID | None, ...] = ()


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
        and f.content.sensitivity != "high"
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
    if drafts:
        lines = [
            f"- {d.path}: {len(d.cites)} {'fact' if len(d.cites) == 1 else 'facts'}" for d in drafts
        ]
        cites = tuple(sorted({c for d in drafts for c in d.cites}))
        drafts.append(
            Draft("index", None, "index.md", "# Index\n\n" + "\n".join(lines) + "\n", cites)
        )
    return drafts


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
    written. Call inside `user_session`."""
    now = now or datetime.now(UTC)
    sealer = Sealer(session, keyring, user_id)
    drafts = draft_pages(
        await load_facts(sealer, session, ("active",)), await _entities(sealer, session), now
    )
    stored = {
        (p.kind, p.anchor): p
        for p in await session.scalars(select(Page).where(Page.user_id == user_id))
    }
    changed = lines = 0
    for draft in drafts:
        page = stored.pop((draft.kind, draft.anchor), None)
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
                content.path, content.markdown, list(page.cites), page.version, page.compiled_at
            )
        )
    runs = list(
        await session.scalars(select(ConsolidationRun).where(ConsolidationRun.user_id == user_id))
    )
    last = max((r.finished_at or r.started_at for r in runs), default=now or datetime.now(UTC))
    views.append(PageView("log.md", render_log(runs), [], len(runs), last))
    order = {"core.md": 0, "style.md": 1, "routines.md": 2, "index.md": 9, "log.md": 10}
    return sorted(views, key=lambda v: (order.get(v.path, 5), v.path))


@dataclass(frozen=True)
class CorePage:
    text: str  # core.md with the id of the fact behind each line
    facts: dict[UUID, FactContent]  # the facts it cites, so a citation can be shown


async def core_page(session: AsyncSession, keyring: Keyring, user_id: UUID) -> CorePage | None:
    """core.md for the conversation prompt, compiled if a forget or correction removed it.
    Call inside `user_session`."""
    sealer = Sealer(session, keyring, user_id)
    for attempt in range(2):
        page = await session.scalar(
            select(Page).where(Page.user_id == user_id, Page.kind == "core")
        )
        if page is not None:
            content = await sealer.open(PageContent, "pages", page.id, page.content)
            rows = await session.scalars(select(Fact).where(Fact.id.in_(page.cites)))
            facts = {f.id: await sealer.open(FactContent, "facts", f.id, f.content) for f in rows}
            return CorePage(content.for_model(), facts)
        if attempt == 0:
            await compile_pages(session, keyring, user_id)
    return None
