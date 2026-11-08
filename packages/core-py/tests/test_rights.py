from uuid import UUID, uuid7

from sqlalchemy import func, select, text
from sqlalchemy.event import listen, remove
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from pa_sakha_core.agent.guard import CallContent
from pa_sakha_core.db.accounts import create_account
from pa_sakha_core.db.events import append_event
from pa_sakha_core.db.keyring import Keyring
from pa_sakha_core.db.models import AuditEntry, Fact, FactVersion, Item, Trust, UserSettings
from pa_sakha_core.db.sealed import SEALED
from pa_sakha_core.db.session import user_session
from pa_sakha_core.dump.extract import ItemContent
from pa_sakha_core.memory.gate import Candidate, FactContent, Sensitivity
from pa_sakha_core.memory.retrieve import CACHE, retrieve
from pa_sakha_core.memory.store import LIVE, Sealer, remember, resolve_entity
from pa_sakha_core.memory.text import normalize
from pa_sakha_core.rights import (
    IN_SECTIONS,
    NOT_CONTENT,
    _names,  # pyright: ignore[reportPrivateUsage]
    _view,  # pyright: ignore[reportPrivateUsage]
    delete_event,
    export,
    export_markdown,
    knowledge,
    why,
)

Sessions = async_sessionmaker[AsyncSession]
FIRST = "Sita didi's birthday is 12 October. Ram lives in Pokhara. Call Ram tomorrow."
SECOND = "Remember, Sita didi's birthday is 12 October."


def _fact(subject: str, predicate: str, value: str, event: UUID, **extra: object) -> Candidate:
    return Candidate(
        kind="biographical",
        content=FactContent(subject=subject, predicate=predicate, value=value, **extra),  # pyright: ignore[reportArgumentType]
        trust="inferred",
        confidence=0.95,
        evidence_event_ids=(event,),
    )


async def _seed(sessions: Sessions, keyring: Keyring) -> tuple[UUID, UUID, UUID]:
    """Two dumps: the birthday is in both, Ram's city and a call only in the first."""
    user = await create_account(sessions, keyring)
    async with user_session(sessions, user) as session:
        first = await append_event(
            session, keyring, user, source="app", trust="user_direct", text=FIRST
        )
        second = await append_event(
            session, keyring, user, source="app", trust="user_direct", text=SECOND
        )
        for event in (first, second):
            await remember(
                session,
                keyring,
                user,
                _fact("Sita didi", "birthday", "12 October", event),
                actor="extractor",
            )
        await remember(
            session, keyring, user, _fact("Ram", "lives in", "Pokhara", first), actor="extractor"
        )
        sealer = Sealer(session, keyring, user)
        ram = await resolve_entity(sealer, session, "Ram", "person")
        item_id = uuid7()
        content = ItemContent(title="Call Ram", quote="Call Ram tomorrow", person="Ram")
        session.add(
            Item(
                id=item_id,
                user_id=user,
                kind="task",
                person_entity_id=ram,
                source_event_id=first,
                content=await sealer.seal("items", item_id, content),
            )
        )
    return user, first, second


async def test_deleting_a_dump_removes_what_was_built_only_from_it(
    sessions: Sessions, keyring: Keyring, owner_engine: AsyncEngine
) -> None:
    user, first, second = await _seed(sessions, keyring)
    async with user_session(sessions, user) as session:
        before = {f.predicate: f for f in await knowledge(session, keyring, user)}
        deleted = await delete_event(session, user, first)
    assert deleted is not None
    assert (deleted.items, deleted.facts, deleted.facts_kept, deleted.people) == (1, 1, 1, 1)
    async with user_session(sessions, user) as session:
        after = await knowledge(session, keyring, user)
        ram_versions = await session.scalar(
            select(func.count()).where(FactVersion.fact_id == before["lives in"].id)
        )
        found = await retrieve(session, keyring, user, "Where does Ram live?", mark_used=False)
        birthday = await retrieve(session, keyring, user, "Sita birthday", mark_used=False)
    assert [(f.predicate, f.sources) for f in after] == [("birthday", [second])]
    assert ram_versions == 0
    assert found == [] and [h.content.value for h in birthday] == ["12 October"]
    async with owner_engine.connect() as connection:
        left = await connection.scalar(
            text(
                "SELECT (SELECT count(*) FROM events WHERE id = :e)"
                " + (SELECT count(*) FROM items WHERE source_event_id = :e)"
                " + (SELECT count(*) FROM facts WHERE :e = ANY(evidence_event_ids))"
            ),
            {"e": first},
        )
    assert left == 0


async def test_why_shows_the_users_words_and_every_change(
    sessions: Sessions, keyring: Keyring
) -> None:
    user, first, second = await _seed(sessions, keyring)
    async with user_session(sessions, user) as session:
        facts = await knowledge(session, keyring, user)
        (birthday,) = [f for f in facts if f.value == "12 October"]
        explained = await why(session, keyring, user, birthday.id)
    assert explained is not None
    assert [s.event_id for s in explained.sources] == [first, second]
    assert explained.sources[1].text == SECOND
    assert [c.change for c in explained.history] == ["add", "reinforce"]
    assert explained.fact.subject == "Sita didi"


async def test_pending_and_sensitive_facts_are_listed_for_the_user(
    sessions: Sessions, keyring: Keyring
) -> None:
    user, first, _ = await _seed(sessions, keyring)
    async with user_session(sessions, user) as session:
        await remember(
            session,
            keyring,
            user,
            _fact("Ram", "health", "knee surgery", first, sensitivity="high", domain="health"),
            actor="extractor",
        )
        facts = await knowledge(session, keyring, user)
    health = next(f for f in facts if f.domain == "health")
    assert (health.status, health.sensitivity, health.subject) == ("pending", "high", "Ram")
    assert [f.domain for f in facts] == sorted(f.domain for f in facts)


async def test_knowledge_keeps_all_live_statuses_with_cold_and_warm_retrieval(
    sessions: Sessions, keyring: Keyring
) -> None:
    user = await create_account(sessions, keyring)
    async with user_session(sessions, user) as session:
        facts: list[tuple[str, str, Trust, Sensitivity, str]] = [
            ("lives in", "Pokhara", "user_direct", "low", "home"),
            ("health", "knee problem", "inferred", "high", "health"),
            ("lives in", "Butwal", "inferred", "low", "home"),
        ]
        for predicate, value, trust, sensitivity, domain in facts:
            await remember(
                session,
                keyring,
                user,
                Candidate(
                    kind="biographical",
                    content=FactContent(
                        subject="me",
                        predicate=predicate,
                        value=value,
                        sensitivity=sensitivity,
                        domain=domain,
                    ),
                    trust=trust,
                    confidence=0.95,
                ),
                actor="extractor",
            )

    CACHE.drop(user)
    async with user_session(sessions, user) as session:
        sealer = Sealer(session, keyring, user)
        rows = list(
            await session.scalars(
                select(Fact)
                .where(Fact.user_id == user, Fact.status.in_(LIVE))
                .order_by(Fact.id.desc())
            )
        )
        names = await _names(sealer, session, rows)
        opened = [(f, await sealer.open(FactContent, "facts", f.id, f.content)) for f in rows]
        held: dict[tuple[UUID | None, str], str] = {}
        for active in await session.scalars(
            select(Fact)
            .where(Fact.user_id == user, Fact.status == "active")
            .order_by(Fact.recorded_at, Fact.id)
        ):
            content = await sealer.open(FactContent, "facts", active.id, active.content)
            held[(active.subject_entity_id, normalize(content.predicate))] = content.value
        previous = [
            _view(f, c, names).model_copy(
                update={"replaces": held.get((f.subject_entity_id, normalize(c.predicate)))}
            )
            if f.status == "conflict"
            else _view(f, c, names)
            for f, c in opened
        ]
        previous.sort(key=lambda v: v.recorded_at, reverse=True)
        previous.sort(key=lambda v: v.domain)
        cold = await knowledge(session, keyring, user)
        await retrieve(session, keyring, user, "where do I live", mark_used=False)
        warm = await knowledge(session, keyring, user)
        conflicts_only = await knowledge(session, keyring, user, ("conflict",))
    assert [fact.model_dump() for fact in cold] == [fact.model_dump() for fact in previous]
    assert [fact.model_dump_json() for fact in cold] == [
        fact.model_dump_json() for fact in previous
    ]
    assert [fact.model_dump() for fact in cold] == [fact.model_dump() for fact in warm]
    assert [fact.value for fact in conflicts_only] == ["Butwal"]
    assert conflicts_only[0].replaces == "Pokhara"
    assert {fact.status for fact in cold} == {"active", "pending", "conflict"}
    assert [fact.domain for fact in cold] == ["health", "home", "home"]
    assert {fact.value: fact.replaces for fact in cold} == {
        "Pokhara": None,
        "knee problem": None,
        "Butwal": "Pokhara",
    }
    assert all(fact.id and fact.trust and fact.recorded_at for fact in cold)


async def test_export_holds_everything_in_json_and_markdown(
    sessions: Sessions, keyring: Keyring
) -> None:
    user, first, _ = await _seed(sessions, keyring)
    async with user_session(sessions, user) as session:
        data = await export(session, keyring, user)
    assert [e.text for e in data.events] == [FIRST, SECOND]
    assert [(i.title, i.person, i.source_event_id) for i in data.items] == [
        ("Call Ram", "Ram", first)
    ]
    assert {f.predicate for f in data.facts} == {"birthday", "lives in"}
    assert all(data.history[f.id] for f in data.facts)
    assert {e.name for e in data.entities} == {"Sita didi", "Ram"}
    markdown = export_markdown(data)
    assert FIRST in markdown and "Ram, lives in: Pokhara" in markdown


async def test_an_export_takes_no_more_statements_when_there_are_more_facts(
    sessions: Sessions, keyring: Keyring
) -> None:
    user, first, _ = await _seed(sessions, keyring)
    engine = sessions.kw["bind"].sync_engine
    seen = 0

    def statement(*_: object) -> None:
        nonlocal seen
        seen += 1

    async def exported() -> tuple[int, int]:
        nonlocal seen
        async with user_session(sessions, user) as session:
            seen = 0
            data = await export(session, keyring, user)
            return seen, len(data.facts)

    listen(engine, "before_cursor_execute", statement)
    try:
        await exported()  # the first one compiles the pages, which writes
        before, two = await exported()
        async with user_session(sessions, user) as session:
            for n in range(6):
                await remember(
                    session, keyring, user, _fact(f"Person {n}", "lives in", "Ilam", first),
                    actor="extractor",
                )  # fmt: skip
        await exported()
        after, eight = await exported()
    finally:
        remove(engine, "before_cursor_execute", statement)
    assert (two, eight) == (2, 8)
    assert after == before  # one read a table, however many rows (report 29, G6)


async def test_nobody_else_can_explain_or_delete(sessions: Sessions, keyring: Keyring) -> None:
    user, first, _ = await _seed(sessions, keyring)
    async with user_session(sessions, user) as session:
        fact_id = (await knowledge(session, keyring, user))[0].id
    other = await create_account(sessions, keyring)
    async with user_session(sessions, other) as session:
        assert await why(session, keyring, other, fact_id) is None
        assert await delete_event(session, other, first) is None
        assert (await export(session, keyring, other)).events == []
    async with user_session(sessions, user) as session:
        assert len(await knowledge(session, keyring, user)) == 2


def test_every_sealed_place_is_exported_or_named_as_not_content() -> None:
    """A sealed place no section knows goes to `other` on its own; the two lists name only
    places that exist, so a renamed table is not left out unseen."""
    tables = {place.table for place in SEALED}
    assert IN_SECTIONS <= tables and NOT_CONTENT <= tables
    assert not IN_SECTIONS & NOT_CONTENT


async def test_the_export_holds_the_actions_taken_and_the_settings(
    sessions: Sessions, keyring: Keyring
) -> None:
    """What the reviews of 2026-11-09 found missing: the actions Sakha took, and the rest."""
    user, _, _ = await _seed(sessions, keyring)
    async with user_session(sessions, user) as session:
        entry = uuid7()
        call = CallContent(
            args={"title": "Call Ram"}, provenance={}, reason="", timezone="Asia/Kathmandu"
        )
        session.add(
            AuditEntry(
                id=entry, user_id=user, tool="add_item", tier="write", verdict="allow",
                approver="policy", tainted=False, outcome="executed",
                content=await Sealer(session, keyring, user).seal("audit_log", entry, call),
            )
        )  # fmt: skip
        session.add(UserSettings(user_id=user, timezone="Asia/Kathmandu"))
    async with user_session(sessions, user) as session:
        data = await export(session, keyring, user)
    (done,) = data.other["audit_log"]
    assert done.id == entry and done.content == call.model_dump(mode="json")
    assert data.settings["timezone"] == "Asia/Kathmandu"
    assert not NOT_CONTENT & data.other.keys()
    markdown = export_markdown(data)
    assert "## Everything else Sakha keeps" in markdown and "Call Ram" in markdown
