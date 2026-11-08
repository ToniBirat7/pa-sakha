"""A person's content sealed again under a new data key (report 25 sections 4 and 5)."""

import os
from datetime import timedelta
from pathlib import Path
from uuid import UUID, uuid7

import pytest
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError, ProgrammingError
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from pa_sakha_core.agent.guard import CallContent
from pa_sakha_core.chat import MessageContent
from pa_sakha_core.crypto import (
    DecryptionError,
    LocalKeyWrapper,
    field_aad,
    header,
    key_version_of,
    seal,
)
from pa_sakha_core.db.accounts import create_account, delete_account
from pa_sakha_core.db.events import append_event
from pa_sakha_core.db.keyring import Keyring
from pa_sakha_core.db.models import AuditEntry, Item, Message, UserKey
from pa_sakha_core.db.reseal import (
    ORDER,
    REBUILT,
    destroy,
    finish,
    remaining,
    reseal,
    reseal_files,
    start,
    swap,
    sweep,
    verify,
)
from pa_sakha_core.db.sealed import SEALED, Sealed
from pa_sakha_core.db.session import user_session
from pa_sakha_core.documents import (
    LocalBlobStore,
    blob_prefix,
    delete_document,
    original,
    store_document,
)
from pa_sakha_core.dump.extract import ItemContent
from pa_sakha_core.memory.gate import Candidate, FactContent
from pa_sakha_core.memory.retrieve import retrieve
from pa_sakha_core.memory.store import Sealer, remember
from pa_sakha_core.rights import export

Sessions = async_sessionmaker[AsyncSession]
SAID = "Sita didi's birthday is 12 October. Ram lives in Pokhara. Call Ram tomorrow."


def _fact(subject: str, predicate: str, value: str, event: UUID) -> Candidate:
    return Candidate(
        kind="biographical",
        content=FactContent(subject=subject, predicate=predicate, value=value),
        trust="inferred",
        confidence=0.95,
        evidence_event_ids=(event,),
    )


async def _person(sessions: Sessions, keyring: Keyring) -> UUID:
    """An account with a capture, two facts about two people, a task, an audit row and a
    typed message (its `heard` column empty, as on most messages)."""
    user = await create_account(sessions, keyring)
    async with user_session(sessions, user) as db:
        event = await append_event(db, keyring, user, source="app", trust="user_direct", text=SAID)
        for said in (("Sita didi", "birthday", "12 October"), ("Ram", "lives in", "Pokhara")):
            await remember(db, keyring, user, _fact(*said, event), actor="extractor")
        sealer = Sealer(db, keyring, user)
        item, entry = uuid7(), uuid7()
        content = ItemContent(title="Call Ram", quote="Call Ram tomorrow", person="Ram")
        db.add(
            Item(
                id=item, user_id=user, kind="task", source_event_id=event,
                content=await sealer.seal("items", item, content),
            )
        )  # fmt: skip
        call = CallContent(args={"title": "Call Ram"}, provenance={}, reason="", timezone="UTC")
        db.add(
            AuditEntry(
                id=entry, user_id=user, tool="add_item", tier="write", verdict="allow",
                approver="policy", tainted=False, outcome="executed",
                content=await sealer.seal("audit_log", entry, call),
            )
        )  # fmt: skip
        message = uuid7()
        said = MessageContent(text="Call Ram tomorrow")
        db.add(
            Message(
                id=message, user_id=user, role="user",
                content=await sealer.seal("messages", message, said),
            )
        )  # fmt: skip
    return user


async def _stored(owner: AsyncEngine, user: UUID) -> dict[tuple[str, UUID], bytes]:
    """Every sealed blob of one person as it lies in the database, by table (with the
    column when it is not `content`) and row."""
    found: dict[tuple[str, UUID], bytes] = {}
    async with owner.connect() as db:
        for place in SEALED:
            rows = await db.execute(
                text(
                    f"SELECT {place.row_id}, {place.column} FROM {place.table} "
                    f"WHERE user_id = :u AND {place.column} IS NOT NULL"
                ),
                {"u": user},
            )
            name = place.table if place.column == "content" else f"{place.table}.{place.column}"
            found.update({(name, row): blob for row, blob in rows})
    return found


async def _read(sessions: Sessions, keyring: Keyring, user: UUID) -> str:
    async with user_session(sessions, user) as db:
        return (await export(db, keyring, user)).model_dump_json()


async def test_every_row_is_sealed_again_and_reads_as_before(
    sessions: Sessions, rotator: Sessions, keyring: Keyring, owner_engine: AsyncEngine
) -> None:
    user = await _person(sessions, keyring)
    before = await _read(sessions, keyring, user)
    assert {key_version_of(b) for b in (await _stored(owner_engine, user)).values()} == {1}

    assert await start(rotator, keyring, user) == 2
    assert await _read(sessions, keyring, user) == before  # both versions are readable
    left = await remaining(rotator, keyring, user)
    assert left["facts"] == 2 and left["audit_log"] == 1 and left["events"] == 1

    # The pages citing a fact are dropped when the fact is rewritten, and compiled again on
    # the next read, so they are not among the rows sealed again.
    assert await reseal(rotator, keyring, user) == sum(left.values()) - left["pages"]
    assert await remaining(rotator, keyring, user) == {}
    assert await _read(sessions, keyring, user) == before  # and the pages are compiled again
    after = await _stored(owner_engine, user)
    assert "pages" in {table for table, _ in after}
    assert {b[:5] for b in after.values()} == {header(2)}
    assert await reseal(rotator, keyring, user) == 0  # a second run finds nothing to do
    assert await _stored(owner_engine, user) == after

    # Everything opens with the new key alone, and what is written next is sealed under it.
    async with owner_engine.begin() as db:
        await db.execute(
            text("DELETE FROM user_keys WHERE user_id = :u AND version = 1"), {"u": user}
        )
    assert await _read(sessions, keyring, user) == before
    async with user_session(sessions, user) as db:
        hits = await retrieve(db, keyring, user, "Where does Ram live?")
        assert any(h.content.value == "Pokhara" for h in hits)
        event = await append_event(db, keyring, user, source="app", trust="user_direct", text="x")
        old = await db.get(UserKey, (user, 1))
    assert old is None
    stored = await _stored(owner_engine, user)
    assert key_version_of(stored["events", event]) == 2


class Stops(Keyring):
    """A keyring that fails after it has handed out a key a number of times."""

    def __init__(self, wrapper: LocalKeyWrapper, after: int) -> None:
        super().__init__(wrapper)
        self.left = after

    async def get(self, session: AsyncSession, user_id: UUID, version: int) -> bytes:
        self.left -= 1
        if self.left < 0:
            raise RuntimeError("stopped")
        return await super().get(session, user_id, version)


async def test_a_run_stopped_part_way_is_finished_by_the_next(
    sessions: Sessions, rotator: Sessions, owner_engine: AsyncEngine
) -> None:
    wrapper = LocalKeyWrapper(os.urandom(32))
    keyring = Keyring(wrapper)
    user = await _person(sessions, keyring)
    before = await _read(sessions, keyring, user)
    await start(rotator, keyring, user)
    with pytest.raises(RuntimeError, match="stopped"):
        await reseal(rotator, Stops(wrapper, after=5), user, batch=2)
    half = await _stored(owner_engine, user)
    versions = [key_version_of(b) for b in half.values()]
    assert 1 in versions and 2 in versions
    assert await _read(sessions, keyring, user) == before
    await reseal(rotator, keyring, user, batch=2)
    done = await _stored(owner_engine, user)
    assert {key_version_of(b) for b in done.values()} == {2}
    # What the first run sealed again was not touched by the second.
    assert all(done[row] == blob for row, blob in half.items() if key_version_of(blob) == 2)
    assert await _read(sessions, keyring, user) == before


async def test_a_row_its_writer_changed_meanwhile_is_left_alone(
    sessions: Sessions, rotator: Sessions, keyring: Keyring, owner_engine: AsyncEngine
) -> None:
    user = await _person(sessions, keyring)
    [(row, read)] = [
        (k[1], b) for k, b in (await _stored(owner_engine, user)).items() if k[0] == "items"
    ]
    place = next(p for p in SEALED if p.table == "items")
    async with owner_engine.begin() as db:  # the writer's change, after the rotation's read
        await db.execute(
            text("UPDATE items SET content = :new WHERE id = :id"), {"new": b"theirs", "id": row}
        )
    async with user_session(rotator, user) as db:
        assert not await swap(db, place, user, row, read, b"ours")
    assert (await _stored(owner_engine, user))["items", row] == b"theirs"


async def test_a_wrong_binding_stops_before_anything_is_written(
    sessions: Sessions, rotator: Sessions, keyring: Keyring, owner_engine: AsyncEngine,
    monkeypatch: pytest.MonkeyPatch,
) -> None:  # fmt: skip
    user = await _person(sessions, keyring)
    await start(rotator, keyring, user)
    before = await _stored(owner_engine, user)
    # Fact versions bound to the wrong column, as a mistake in the list of places would be.
    wrong = (Sealed("fact_versions", row_id="user_id"),)
    monkeypatch.setattr("pa_sakha_core.db.reseal.ORDER", wrong)
    with pytest.raises((DecryptionError, DBAPIError)):
        await reseal(rotator, keyring, user)
    assert await _stored(owner_engine, user) == before


async def test_the_rotator_works_inside_one_person(
    sessions: Sessions, rotator: Sessions, keyring: Keyring, owner_engine: AsyncEngine
) -> None:
    asha, binod = await _person(sessions, keyring), await _person(sessions, keyring)
    theirs = await _stored(owner_engine, binod)
    await start(rotator, keyring, asha)
    await reseal(rotator, keyring, asha)
    assert await _stored(owner_engine, binod) == theirs
    place = next(p for p in SEALED if p.table == "items")
    [(row, blob)] = [(k[1], b) for k, b in theirs.items() if k[0] == "items"]
    async with user_session(rotator, asha) as db:
        seen = await db.scalar(text("SELECT count(*) FROM items WHERE id = :id"), {"id": row})
        assert seen == 0
        assert not await swap(db, place, binod, row, blob, b"ours")
    assert await _stored(owner_engine, binod) == theirs


async def test_only_content_can_be_changed_and_only_by_the_rotator(
    sessions: Sessions, rotator: Sessions, keyring: Keyring, owner_engine: AsyncEngine
) -> None:
    user = await _person(sessions, keyring)
    for role, statement in (
        (sessions, "UPDATE audit_log SET content = content"),  # the app role: append-only
        (rotator, "UPDATE audit_log SET tool = 'other'"),
        (rotator, "DELETE FROM audit_log"),
        (rotator, "SELECT tool FROM audit_log"),
        (rotator, "UPDATE user_keys SET version = 9"),
    ):
        with pytest.raises(ProgrammingError, match="permission denied"):
            async with user_session(role, user) as db:
                await db.execute(text(statement))
    # Every sealed place is one the rotator may rewrite, and the list here and the grants agree.
    async with owner_engine.connect() as db:
        granted = set(
            await db.scalars(
                text(
                    "SELECT table_name FROM information_schema.column_privileges "
                    "WHERE grantee = 'pa_sakha_rotator' AND privilege_type = 'UPDATE' "
                    "AND column_name = 'content'"
                )
            )
        )
    assert granted == {p.table for p in ORDER} == {p.table for p in SEALED} - {REBUILT}


async def test_a_key_that_does_not_unwrap_to_itself_is_never_stored(
    sessions: Sessions, rotator: Sessions
) -> None:
    class Garbled(LocalKeyWrapper):
        garble = False

        def unwrap(self, wrapped: bytes, *, aad: bytes, key_id: str) -> bytes:
            opened = super().unwrap(wrapped, aad=aad, key_id=key_id)
            return bytes(32) if self.garble else opened

    wrapper = Garbled(os.urandom(32))
    keyring = Keyring(wrapper)
    user = await _person(sessions, keyring)
    wrapper.garble = True
    with pytest.raises(DecryptionError):
        await start(rotator, keyring, user)
    wrapper.garble = False
    async with user_session(sessions, user) as db:
        keys = list(await db.scalars(select(UserKey).where(UserKey.user_id == user)))
    assert [(k.version, k.superseded_at) for k in keys] == [(1, None)]


class StopsAfterPut(LocalBlobStore):
    """A store that keeps the bytes and then fails, as a process stopped there would."""

    def put(self, key: str, data: bytes) -> None:
        super().put(key, data)
        raise RuntimeError("stopped")


async def test_a_files_bytes_are_sealed_again_beside_the_old_ones(
    sessions: Sessions, rotator: Sessions, keyring: Keyring, tmp_path: Path
) -> None:
    blobs = LocalBlobStore(tmp_path)
    user = await create_account(sessions, keyring)
    async with user_session(sessions, user) as db:
        stored = await store_document(
            db, keyring, blobs, user, name="plan.txt", mime="text/plain", data=b"my plan",
            mine=False,
        )  # fmt: skip
    prefix = blob_prefix(user, stored.attachment_id)
    [first] = blobs.keys(prefix)

    async def read() -> bytes:
        async with user_session(sessions, user) as db:
            return await original(db, keyring, blobs, user, stored.attachment_id)

    await start(rotator, keyring, user)
    await reseal(rotator, keyring, user)
    assert await remaining(rotator, keyring, user, blobs) == {"attachments.blob": 1}
    # A stop after the new object is written and before the row names it: the row still
    # names the old object, which opens.
    with pytest.raises(RuntimeError, match="stopped"):
        await reseal_files(rotator, keyring, StopsAfterPut(tmp_path), user)
    assert await read() == b"my plan" and len(blobs.keys(prefix)) == 2
    assert await reseal_files(rotator, keyring, blobs, user) == 1
    assert await remaining(rotator, keyring, user, blobs) == {}
    assert await read() == b"my plan"
    assert await reseal_files(rotator, keyring, blobs, user) == 0
    # The old object is still there for a database restored to before the rotation, and the
    # one the row names now is under the new key.
    kept = blobs.keys(prefix)
    assert first in kept and len(kept) >= 2
    versions = {key_version_of(blobs.get(key)) for key in kept}
    assert versions == {1, 2}
    async with user_session(sessions, user) as db:  # deleting the file removes every copy
        assert await delete_document(db, blobs, user, stored.attachment_id) == kept


NOW = timedelta(0)


async def _versions(sessions: Sessions, user: UUID) -> dict[int, bool]:
    """The person's key versions, and whether each is marked as sealed again."""
    async with user_session(sessions, user) as db:
        keys = await db.scalars(select(UserKey).where(UserKey.user_id == user))
        return {k.version: k.resealed_at is not None for k in keys}


async def test_an_old_key_is_destroyed_only_after_its_days(
    sessions: Sessions, rotator: Sessions, keyring: Keyring, owner_engine: AsyncEngine,
    tmp_path: Path,
) -> None:  # fmt: skip
    blobs = LocalBlobStore(tmp_path)
    user = await _person(sessions, keyring)
    async with user_session(sessions, user) as db:
        stored = await store_document(
            db, keyring, blobs, user, name="plan.txt", mime="text/plain", data=b"my plan",
            mine=False,
        )  # fmt: skip
        await retrieve(db, keyring, user, "Where does Ram live?")
    before = await _read(sessions, keyring, user)
    prefix = blob_prefix(user, stored.attachment_id)

    await start(rotator, keyring, user)
    await reseal(rotator, keyring, user)
    # Rows are through and the file is not: nothing is marked, so nothing can be destroyed.
    assert await verify(rotator, keyring, blobs, user) == {"attachments.blob": 1}
    assert await destroy(rotator, keyring, blobs, user, keep=NOW) == []
    await reseal_files(rotator, keyring, blobs, user)
    assert await _read(sessions, keyring, user) == before  # compiles the pages again
    assert await verify(rotator, keyring, blobs, user) == {}
    assert await _versions(sessions, user) == {1: True, 2: False}
    assert await destroy(rotator, keyring, blobs, user) == []  # its 30 days are not over
    assert len(blobs.keys(prefix)) == 2

    assert await destroy(rotator, keyring, blobs, user, keep=NOW) == [1]
    assert await _versions(sessions, user) == {2: False}
    [kept] = blobs.keys(prefix)  # the copy under the old key went with the key
    assert key_version_of(blobs.get(kept)) == 2
    assert await _read(sessions, keyring, user) == before
    async with user_session(sessions, user) as db:
        assert await original(db, keyring, blobs, user, stored.attachment_id) == b"my plan"
        hits = await retrieve(db, keyring, user, "Where does Ram live?")
        assert any(h.content.value == "Pokhara" for h in hits)
    assert {b[:5] for b in (await _stored(owner_engine, user)).values()} == {header(2)}
    assert await destroy(rotator, keyring, blobs, user, keep=NOW) == []


async def test_a_row_written_under_the_old_key_after_the_check_keeps_the_key(
    sessions: Sessions, rotator: Sessions, keyring: Keyring, tmp_path: Path
) -> None:
    blobs = LocalBlobStore(tmp_path)
    user = await _person(sessions, keyring)
    await start(rotator, keyring, user)
    await reseal(rotator, keyring, user)
    assert await verify(rotator, keyring, blobs, user) == {}
    # A writer that read version 1 as the current one before the rotation, and commits now.
    late = uuid7()
    async with user_session(sessions, user) as db:
        content = ItemContent(title="Late", quote="late").model_dump_json().encode()
        sealed = seal(
            await keyring.get(db, user, 1), 1, content,
            aad=field_aad(user, "items", "content", late),
        )  # fmt: skip
        db.add(Item(id=late, user_id=user, kind="task", content=sealed))
    assert await destroy(rotator, keyring, blobs, user, keep=NOW) == []
    assert await _versions(sessions, user) == {1: False, 2: False}  # the days start again
    assert await reseal(rotator, keyring, user) == 1
    assert await verify(rotator, keyring, blobs, user) == {}
    assert await destroy(rotator, keyring, blobs, user, keep=NOW) == [1]
    async with user_session(sessions, user) as db:
        item = await db.get(Item, late)
        assert item is not None
        opened = await Sealer(db, keyring, user).open(ItemContent, "items", late, item.content)
        assert opened.title == "Late"
        assert key_version_of(item.content) == 2


async def test_a_row_the_current_key_does_not_open_is_never_marked(
    sessions: Sessions, rotator: Sessions, keyring: Keyring, owner_engine: AsyncEngine,
    tmp_path: Path,
) -> None:  # fmt: skip
    blobs = LocalBlobStore(tmp_path)
    user = await _person(sessions, keyring)
    await start(rotator, keyring, user)
    await reseal(rotator, keyring, user)
    async with owner_engine.begin() as db:  # the right header over bytes the key cannot open
        await db.execute(
            text("UPDATE items SET content = :bad WHERE user_id = :u"),
            {"bad": header(2) + bytes(40), "u": user},
        )
    assert await remaining(rotator, keyring, user, blobs) == {}  # a count of headers is blind
    with pytest.raises(DecryptionError):
        await verify(rotator, keyring, blobs, user)
    assert await _versions(sessions, user) == {1: False, 2: False}
    assert await destroy(rotator, keyring, blobs, user, keep=NOW) == []


async def test_the_rotator_can_never_delete_a_current_key(
    sessions: Sessions, rotator: Sessions, keyring: Keyring, tmp_path: Path
) -> None:
    blobs = LocalBlobStore(tmp_path)
    user = await _person(sessions, keyring)

    async def delete_all() -> None:
        async with user_session(rotator, user) as db:
            await db.execute(text("DELETE FROM user_keys"))

    await delete_all()
    assert await _versions(sessions, user) == {1: False}
    await start(rotator, keyring, user)
    await delete_all()  # superseded, and not yet sealed again
    assert await _versions(sessions, user) == {1: False, 2: False}
    await reseal(rotator, keyring, user)
    assert await verify(rotator, keyring, blobs, user) == {}
    await delete_all()  # only what the policy lets go
    assert await _versions(sessions, user) == {2: False}


async def test_the_sweep_finishes_what_was_started_and_passes_over_the_rest(
    sessions: Sessions, rotator: Sessions, keyring: Keyring, tmp_path: Path
) -> None:
    blobs = LocalBlobStore(tmp_path)
    asha, binod, chandra = [await _person(sessions, keyring) for _ in range(3)]
    gone = await _person(sessions, keyring)
    await start(rotator, keyring, asha)
    await start(rotator, keyring, gone)
    await start(rotator, keyring, chandra)
    assert await finish(rotator, keyring, blobs, chandra) == ({}, [])
    await delete_account(sessions, keyring, gone)  # an account deleted with a rotation open
    with pytest.raises(ProgrammingError, match="permission denied"):
        async with user_session(sessions, asha) as db:  # the list is the rotator's alone
            await db.execute(text("SELECT * FROM rotation_roster()"))

    first = await sweep(rotator, keyring, blobs)
    assert first[asha] == "done" and first[chandra] == "done"
    assert binod not in first and gone not in first  # no rotation, and no keys at all
    assert await remaining(rotator, keyring, asha, blobs) == {}
    assert await _versions(sessions, asha) == {1: True, 2: False}
    # Each kept its 30 days; once they are over the next sweep destroys the old versions.
    # (People other tests left behind, under other root keys, fail and are passed over.)
    second = await sweep(rotator, keyring, blobs, keep=NOW)
    assert second[asha] == second[chandra] == "destroyed"
    assert await _versions(sessions, asha) == await _versions(sessions, chandra) == {2: False}
    assert not {asha, chandra} & set(await sweep(rotator, keyring, blobs))


async def test_a_row_under_a_version_the_account_lacks_is_no_deleted_account(
    sessions: Sessions, rotator: Sessions, keyring: Keyring, tmp_path: Path
) -> None:
    """A damaged header, or a row brought back from elsewhere, names a key version the
    account does not hold: its rotation can never finish, and the sweep said "deleted"."""
    user = await _person(sessions, keyring)
    await start(rotator, keyring, user)
    async with user_session(rotator, user) as db:
        message = (await db.scalars(select(Message.id).limit(1))).one()
        aad = field_aad(user, "messages", "content", message)
        await db.execute(
            text("UPDATE messages SET content = :c WHERE id = :id"),
            {"c": seal(os.urandom(32), 7, b"{}", aad=aad), "id": message},
        )
    outcomes = await sweep(rotator, keyring, LocalBlobStore(tmp_path))
    assert outcomes[user] == "KeyShreddedError"


async def test_a_file_deleted_while_it_is_sealed_again_leaves_no_new_copy(
    sessions: Sessions,
    rotator: Sessions,
    keyring: Keyring,
    owner_engine: AsyncEngine,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The deletion lists the stored copies before it commits; a copy sealed again after the
    listing was named by no row and kept the deleted file under the live key."""
    from pa_sakha_core.db import reseal as module

    blobs = LocalBlobStore(tmp_path)
    user = await create_account(sessions, keyring)
    async with user_session(sessions, user) as db:
        stored = await store_document(
            db, keyring, blobs, user, name="plan.txt", mime="text/plain", data=b"my plan",
            mine=False,
        )  # fmt: skip
    prefix = blob_prefix(user, stored.attachment_id)
    [first] = blobs.keys(prefix)
    await start(rotator, keyring, user)
    listed = module._files  # pyright: ignore[reportPrivateUsage]

    async def deleted_after_listing(db: AsyncSession, user_id: UUID) -> list[tuple[UUID, str]]:
        files = await listed(db, user_id)
        async with owner_engine.begin() as connection:
            await connection.execute(
                text("DELETE FROM attachments WHERE id = :id"), {"id": stored.attachment_id}
            )
        return files

    monkeypatch.setattr(module, "_files", deleted_after_listing)
    assert await reseal_files(rotator, keyring, blobs, user) == 0
    assert blobs.keys(prefix) == [first]  # the old copy is the deletion's to remove
