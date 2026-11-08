"""Account deletion end to end (#65): our data first, then WorkOS, retried through outages;
and the other way round, a user deleted in the WorkOS dashboard through the signed webhook."""

import asyncio
import hashlib
import hmac
import json
import logging
import os
import time
from collections.abc import AsyncIterator, Awaitable, Callable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import UUID, uuid7

import httpx2
import pytest
from api_harness import Api
from pydantic import SecretStr
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from workos import WorkOSError
from workos.webhooks._verification import verify_header  # the SDK's own check, for parity
from workos_fake import FakeWorkos

from pa_sakha_api import workflows
from pa_sakha_api.app import create_app
from pa_sakha_api.auth import PROVIDER
from pa_sakha_api.routes.webhooks import verified_event
from pa_sakha_core.crypto import LocalKeyWrapper
from pa_sakha_core.db import erasures, undone
from pa_sakha_core.db.accounts import create_account, find_identity, owed_identity_deletions
from pa_sakha_core.db.events import append_event
from pa_sakha_core.db.keyring import Keyring
from pa_sakha_core.db.models import Episode
from pa_sakha_core.db.session import user_session
from pa_sakha_core.documents import LocalBlobStore
from pa_sakha_core.dump.extract import EpisodeContent
from pa_sakha_core.memory.store import Sealer
from pa_sakha_core.settings import Settings

SECRET = "whsec_test"
Sessions = async_sessionmaker[AsyncSession]


@dataclass
class FlakyWorkos(FakeWorkos):
    """WorkOS that fails the next `failures` deletions, as in an outage."""

    failures: int = 0
    attempts: int = 0

    async def delete_user(self, subject: str) -> None:
        self.attempts += 1
        if self.failures:
            self.failures -= 1
            raise WorkOSError("service unavailable")
        await super().delete_user(subject)


@pytest.fixture(scope="module")
async def deleting(
    database_url: str, sessions: Sessions, tmp_path_factory: pytest.TempPathFactory
) -> AsyncIterator[Api]:
    """The API with DBOS running, fast retries, and a webhook secret."""
    saved = (workflows.WORKOS_FIRST_RETRY, workflows.WORKOS_MAX_RETRY, workflows.WORKOS_ALERT_AFTER)
    workflows.WORKOS_FIRST_RETRY, workflows.WORKOS_MAX_RETRY = 0.1, 0.2
    workflows.WORKOS_ALERT_AFTER = 0.25
    workos = FlakyWorkos()
    settings = Settings(
        _env_file=None,  # pyright: ignore[reportCallIssue]
        environment="test",
        database_url=database_url,
        workos_webhook_secret=SecretStr(SECRET),
    )
    keyring = Keyring(LocalKeyWrapper(os.urandom(32)))
    blobs = LocalBlobStore(tmp_path_factory.mktemp("blobs"))
    app = create_app(settings, sessions=sessions, keyring=keyring, provider=workos, blobs=blobs)
    transport = httpx2.ASGITransport(app=app)
    try:
        async with (
            app.router.lifespan_context(app),
            httpx2.AsyncClient(transport=transport, base_url="http://test") as client,
        ):
            yield Api(client, workos, app)
    finally:
        workflows.WORKOS_FIRST_RETRY, workflows.WORKOS_MAX_RETRY = saved[:2]
        workflows.WORKOS_ALERT_AFTER = saved[2]


async def _until(check: Callable[[], bool], seconds: float = 15) -> None:
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if check():
            return
        await asyncio.sleep(0.1)
    raise AssertionError("condition never held")


async def _until_async(check: Callable[[], Awaitable[bool]], seconds: float = 10) -> None:
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if await check():
            return
        await asyncio.sleep(0.1)
    raise AssertionError("condition never held")


async def test_deleting_the_account_cuts_off_tokens_and_deletes_the_workos_user(
    deleting: Api,
) -> None:
    tokens = await deleting.sign_in("user_leaving")
    headers = {"Authorization": f"Bearer {tokens['access_token']}"}
    assert (await deleting.client.delete("/v1/me", headers=headers)).status_code == 204
    # The access token has not expired yet, but the account no longer exists.
    assert (await deleting.client.get("/v1/me", headers=headers)).status_code == 401
    refresh = {"refresh_token": tokens["refresh_token"]}
    assert (await deleting.client.post("/v1/auth/native/refresh", json=refresh)).status_code == 401
    await _until(lambda: "user_leaving" in deleting.workos.deleted)
    assert "session_user_leaving" in deleting.workos.revoked


async def test_deleting_the_account_deletes_its_workflow_records(
    deleting: Api,
    sessions: Sessions,
    monkeypatch: pytest.MonkeyPatch,
    capfd: pytest.CaptureFixture[str],
) -> None:
    """A finished workflow's record names its person by id (ADR 0030); deleting the account
    deletes those records then, not 30 days later with the purge, and cancels what runs."""
    from dbos import DBOS

    headers = await deleting.adult("user_with_workflows")
    user = await find_identity(sessions, PROVIDER, "user_with_workflows")
    assert user is not None
    await workflows.enqueue_calendar_sync(user, "before-deletion")  # finishes at once
    await asyncio.wait_for(DBOS.get_result_async(f"calendar-{user}-before-deletion"), 10)
    monkeypatch.setattr(workflows, "LATE_EVERY", 1.5)
    await workflows.enqueue_late_answer(user, "UTC", "before-deletion")
    late = f"late-{user}-before-deletion"

    async def asleep() -> bool:
        (status,) = await DBOS.list_workflows_async(workflow_ids=[late])
        return status.status == "PENDING"

    await _until_async(asleep)  # started and sleeping: under way when the account goes
    theirs = {w.workflow_id for w in await DBOS.list_workflows_async(user=str(user))}
    assert theirs == {f"calendar-{user}-before-deletion", f"late-{user}-before-deletion"}

    assert (await deleting.client.delete("/v1/me", headers=headers)).status_code == 204
    # The finished sync's record is gone; the sleeper, running when the account went, is
    # cancelled and its record left to the 30-day purge.
    left = await DBOS.list_workflows_async(user=str(user))
    assert [(w.workflow_id, w.status) for w in left] == [(late, "CANCELLED")]
    await _until(lambda: "user_with_workflows" in deleting.workos.deleted)  # not one of theirs
    # The cancelled sleeper wakes with its record gone: it stops, quietly (DBOS logs to
    # stderr, not through logging's root).
    capfd.readouterr()
    await asyncio.sleep(2.5)
    said = capfd.readouterr().err
    assert "Traceback" not in said and "WARNING" not in said and "ERROR" not in said, said


async def test_a_workos_outage_is_retried_until_it_passes_and_alerts_once(
    deleting: Api, caplog: pytest.LogCaptureFixture
) -> None:
    assert isinstance(deleting.workos, FlakyWorkos)
    deleting.workos.failures, deleting.workos.attempts = 5, 0
    headers = await deleting.adult("user_during_outage")
    with caplog.at_level(logging.ERROR, logger="pa_sakha_api.workflows"):
        assert (await deleting.client.delete("/v1/me", headers=headers)).status_code == 204
        await _until(lambda: "user_during_outage" in deleting.workos.deleted)
    assert deleting.workos.attempts == 6
    alerts = [r.getMessage() for r in caplog.records if "pending" in r.getMessage()]
    assert len(alerts) == 1 and "user_during_outage" not in alerts[0]


def _signed(event: Mapping[str, object], *, secret: str = SECRET, age: float = 0) -> dict[str, str]:
    body = json.dumps(event)
    issued = str(int((time.time() - age) * 1000))
    digest = hmac.new(secret.encode(), f"{issued}.{body}".encode(), hashlib.sha256).hexdigest()
    return {"body": body, "WorkOS-Signature": f"t={issued}, v1={digest}"}


async def _post(api: Api, signed: dict[str, str]) -> httpx2.Response:
    headers = {"WorkOS-Signature": signed["WorkOS-Signature"], "content-type": "application/json"}
    return await api.client.post("/v1/webhooks/workos", content=signed["body"], headers=headers)


async def test_a_user_deleted_in_workos_loses_their_data(deleting: Api, sessions: Sessions) -> None:
    headers = await deleting.adult("user_gone_in_dashboard")
    assert await find_identity(sessions, PROVIDER, "user_gone_in_dashboard") is not None
    event = {"id": "event_1", "event": "user.deleted", "data": {"id": "user_gone_in_dashboard"}}
    response = await _post(deleting, _signed(event))
    assert (response.status_code, response.json()) == (200, {"received": True})
    assert await find_identity(sessions, PROVIDER, "user_gone_in_dashboard") is None
    assert (await deleting.client.get("/v1/me", headers=headers)).status_code == 401
    # WorkOS retries deliveries: a second one, or one for a stranger, is a quiet no-op.
    assert (await _post(deleting, _signed(event))).status_code == 200
    stranger = {"event": "user.deleted", "data": {"id": "user_never_seen"}}
    assert (await _post(deleting, _signed(stranger))).status_code == 200


async def test_unsigned_forged_or_stale_webhooks_are_refused(
    deleting: Api, sessions: Sessions
) -> None:
    await deleting.adult("user_targeted")
    event = {"event": "user.deleted", "data": {"id": "user_targeted"}}
    forged = _signed(event, secret="whsec_attacker")
    stale = _signed(event, age=600)
    unsigned = {"body": json.dumps(event), "WorkOS-Signature": ""}
    for attempt in (forged, stale, unsigned):
        assert (await _post(deleting, attempt)).status_code == 401
    assert await find_identity(sessions, PROVIDER, "user_targeted") is not None


async def test_without_a_secret_the_webhook_is_off(api: Api) -> None:
    event = {"event": "user.deleted", "data": {"id": "user_x"}}
    assert (await _post(api, _signed(event))).status_code == 503


def test_our_signature_check_agrees_with_the_sdk() -> None:
    signed = _signed({"event": "user.created", "data": {"id": "user_y"}})
    body, header = signed["body"].encode(), signed["WorkOS-Signature"]
    verify_header(event_body=body, event_signature=header, secret=SECRET)  # raises if wrong
    assert verified_event(body, header, SECRET, time.time()) is not None
    tampered = body.replace(b"user_y", b"user_z")
    with pytest.raises(ValueError, match="Signature hash"):
        verify_header(event_body=tampered, event_signature=header, secret=SECRET)
    assert verified_event(tampered, header, SECRET, time.time()) is None


def _under(root: Path) -> list[Path]:
    return list(root.rglob("*"))


async def test_deleting_the_account_removes_its_files_and_a_failing_disk_does_not_stop_the_rest(
    deleting: Api, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert deleting.app is not None
    blobs = LocalBlobStore(tmp_path)
    monkeypatch.setattr(deleting.app.state, "blobs", blobs)
    file = {"file": ("notes.txt", b"A page of notes.", "text/plain")}
    form = {"timezone": "Asia/Kathmandu", "mine": "false"}

    headers = await deleting.adult("user_leaving_with_files")
    sent = await deleting.client.post("/v1/documents", headers=headers, data=form, files=file)
    assert sent.status_code == 200 and _under(tmp_path)
    assert (await deleting.client.delete("/v1/me", headers=headers)).status_code == 204
    # Nothing of theirs is left: only the record that the account was deleted.
    assert [path.parent.name for path in _under(tmp_path) if path.is_file()] == ["erased"]

    # The account is gone when the files are removed, so a second request could not act for
    # it: a disk that fails there must not keep the WorkOS user from being deleted.
    headers = await deleting.adult("user_leaving_on_a_bad_disk")

    def broken(user_id: object) -> None:
        raise OSError("the disk is read-only")

    monkeypatch.setattr(blobs, "delete_user", broken)
    with pytest.raises(OSError, match="read-only"):
        await deleting.client.delete("/v1/me", headers=headers)
    await _until(lambda: "user_leaving_on_a_bad_disk" in deleting.workos.deleted)


async def test_a_restored_backup_has_the_deleted_account_deleted_again(
    deleting: Api, sessions: Sessions, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert deleting.app is not None
    blobs, keyring = LocalBlobStore(tmp_path), deleting.app.state.keyring
    monkeypatch.setattr(deleting.app.state, "blobs", blobs)

    # A deletion is on record outside the database, and replaying it finds nothing to do.
    headers = await deleting.adult("user_deleted_for_good")
    gone = await find_identity(sessions, PROVIDER, "user_deleted_for_good")
    assert (await deleting.client.delete("/v1/me", headers=headers)).status_code == 204
    assert erasures.recorded(blobs) == [gone]
    assert await erasures.replay(sessions, keyring, blobs) == (1, 0)

    # What a restore to before a deletion leaves: the record says deleted, and the database
    # holds the account and its file again.
    headers = await deleting.adult("user_back_from_a_backup")
    back = await find_identity(sessions, PROVIDER, "user_back_from_a_backup")
    assert back is not None
    file = {"file": ("notes.txt", b"A page of notes.", "text/plain")}
    form = {"timezone": "Asia/Kathmandu", "mine": "false"}
    sent = await deleting.client.post("/v1/documents", headers=headers, data=form, files=file)
    assert sent.status_code == 200 and (tmp_path / str(back)).is_dir()
    erasures.record(blobs, back)

    assert await erasures.replay(sessions, keyring, blobs) == (2, 1)
    assert await find_identity(sessions, PROVIDER, "user_back_from_a_backup") is None
    assert (await deleting.client.get("/v1/me", headers=headers)).status_code == 401
    assert not (tmp_path / str(back)).exists()
    assert await erasures.replay(sessions, keyring, blobs) == (2, 0)


def test_only_the_recorded_deletion_is_called_by_product_code() -> None:
    """`delete_account` alone leaves no record, so a restore would bring the account back:
    every service deletes through `erasures.erase`."""
    root = Path(__file__).parents[3]
    sources = [*root.glob("services/*/src/**/*.py"), *root.glob("packages/*/src/**/*.py")]
    callers = {p.name for p in sources if "delete_account(" in p.read_text(encoding="utf-8")}
    assert callers == {"accounts.py", "erasures.py"}


def test_a_deletion_stays_on_record_longer_than_any_backup_and_no_longer(tmp_path: Path) -> None:
    blobs = LocalBlobStore(tmp_path)
    long_ago, recent, new = uuid7(), uuid7(), uuid7()
    now = datetime.now(UTC)
    erasures.record(blobs, long_ago, now - undone.KEPT - timedelta(days=1))
    erasures.record(blobs, recent, now - undone.KEPT + timedelta(days=1))
    erasures.record(blobs, new, now)
    assert erasures.prune(blobs, now) == 1  # daily, from the blob sweep
    assert set(erasures.recorded(blobs)) == {recent, new}


async def test_what_a_person_deletes_or_stops_is_noted_and_done_again_after_a_restore(
    api: Api, sessions: Sessions, keyring: Keyring
) -> None:
    assert api.app is not None
    blobs = api.app.state.blobs
    headers = await api.adult("user_taking_things_back")
    user = await find_identity(sessions, PROVIDER, "user_taking_things_back")
    assert user is not None

    def noted() -> list[tuple[str, str]]:
        return [(n.kind, str(n.row_id)) for n in undone.notes(blobs) if n.user_id == user]

    # A document deleted and sharing stopped are each noted outside the database.
    file = {"file": ("notes.txt", b"A page of notes.", "text/plain")}
    form = {"timezone": "Asia/Kathmandu", "mine": "false"}
    sent = await api.client.post("/v1/documents", headers=headers, data=form, files=file)
    gone = sent.json()["id"]
    assert (await api.client.delete(f"/v1/documents/{gone}", headers=headers)).status_code == 204
    await api.client.post("/v1/me/debug", headers=headers, json={"days": 3})
    await api.client.delete("/v1/me/debug", headers=headers)
    assert noted() == [("document", gone), ("sharing", str(user))]
    assert (await erasures.replay_items(sessions, blobs))[1] == 0  # nothing came back

    # What a restore to before leaves: the note says deleted and the database holds it.
    sent = await api.client.post("/v1/documents", headers=headers, data=form, files=file)
    back = sent.json()["id"]
    undone.write(blobs, undone.Note(datetime.now(UTC), "document", user, UUID(back)))
    assert (await erasures.replay_items(sessions, blobs))[1] == 1
    listed = (await api.client.get("/v1/documents", headers=headers)).json()
    assert back not in json.dumps(listed)
    assert not blobs.keys(f"{user}/")

    # Something kept from a day and deleted is noted, and deleted again when a restore
    # brings it back.
    async with user_session(sessions, user) as session:
        event = await append_event(
            session, keyring, user, source="app", trust="user_direct", text="So tired."
        )
        day, kept = uuid7(), EpisodeContent(quote="So tired.")
        sealed = await Sealer(session, keyring, user).seal("episodes", day, kept)
        row = {"id": day, "user_id": user, "source_event_id": event, "content": sealed}
        session.add(Episode(day=datetime.now(UTC).date(), **row))
    assert (
        await api.client.delete(f"/v1/memory/episodes/{day}", headers=headers)
    ).status_code == 204
    assert noted()[-1] == ("episode", str(day))
    async with user_session(sessions, user) as session:
        session.add(Episode(day=datetime.now(UTC).date(), **row))
    assert (await erasures.replay_items(sessions, blobs))[1] == 1
    assert (await api.client.get("/v1/memory/episodes", headers=headers)).json() == []

    # Sharing started after it was stopped is not stopped by the older note.
    await api.client.post("/v1/me/debug", headers=headers, json={"days": 3})
    assert (await erasures.replay_items(sessions, blobs))[1] == 0
    on = (await api.client.get("/v1/me/debug", headers=headers)).json()
    assert on["sharing_until"] is not None

    # Deleting the account leaves one record of it and no note that names the person.
    assert (await api.client.delete("/v1/me", headers=headers)).status_code == 204
    assert noted() == [] and user in erasures.recorded(blobs)


def test_a_note_is_kept_as_long_as_a_deletion_and_a_stray_file_does_not_stop_the_next(
    tmp_path: Path,
) -> None:
    blobs = LocalBlobStore(tmp_path)
    user, now = uuid7(), datetime.now(UTC)
    blobs.put(f"{undone.PREFIX}not-a-note", b"")
    old = undone.Note(now - undone.KEPT - timedelta(days=1), "fact", user, uuid7())
    recent = undone.Note(now - undone.KEPT + timedelta(days=1), "event", user, uuid7())
    for one in (old, recent):
        undone.write(blobs, one)
    undone.write(blobs, undone.Note(now, "fact", user, uuid7()))
    assert undone.prune(blobs, now) == 1  # daily, from the blob sweep
    blobs.delete(f"{undone.PREFIX}not-a-note")
    kept = undone.notes(blobs)
    assert [n.kind for n in kept] == ["event", "fact"] and kept[0].row_id == recent.row_id


async def test_a_deletion_that_failed_is_not_left_on_record(
    deleting: Api, sessions: Sessions, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The person saw an error and may keep the account: a record left behind would have a
    replay, weeks later, delete an account that is in use."""
    assert deleting.app is not None
    blobs, keyring = LocalBlobStore(tmp_path), deleting.app.state.keyring
    headers = await deleting.adult("user_whose_deletion_failed")
    kept = await find_identity(sessions, PROVIDER, "user_whose_deletion_failed")
    assert kept is not None

    async def fails(*_: object, **__: object) -> None:
        raise TimeoutError("canceling statement due to lock timeout")

    with monkeypatch.context() as patched:
        patched.setattr(erasures, "delete_account", fails)
        with pytest.raises(TimeoutError):
            await erasures.erase(sessions, keyring, blobs, kept)
    assert erasures.recorded(blobs) == []
    assert await erasures.replay(sessions, keyring, blobs) == (0, 0)
    assert (await deleting.client.get("/v1/me", headers=headers)).status_code == 200


def test_a_record_cut_short_or_dropped_meanwhile_does_not_stop_the_next_deletion(
    tmp_path: Path,
) -> None:
    class Racing(LocalBlobStore):
        """Another deletion drops an old record between the listing and the read."""

        def get(self, key: str) -> bytes:
            if key.endswith(str(dropped)):
                raise FileNotFoundError(key)
            return super().get(key)

    blobs = Racing(tmp_path)
    torn, dropped, new = uuid7(), uuid7(), uuid7()
    blobs.put(f"{erasures.PREFIX}{torn}", b"")  # the process ended while it was written
    erasures.record(blobs, dropped)
    erasures.record(blobs, new)
    # The one cut short is still a deletion on record.
    assert {torn, new} <= set(erasures.recorded(blobs))


async def test_a_deletion_that_ends_before_workos_is_queued_is_finished_by_the_sweep(
    deleting: Api, sessions: Sessions, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Report 29, L5: our data was gone and the request ended before the WorkOS deletion was
    queued, so the WorkOS user stayed for good: no account was left to ask again."""
    headers = await deleting.adult("user_leaving_as_the_process_ends")
    queue = workflows.enqueue_workos_deletion

    async def ends(subject: str, session_id: str) -> None:
        raise asyncio.CancelledError  # the process ends here

    monkeypatch.setattr(workflows, "enqueue_workos_deletion", ends)
    with pytest.raises(asyncio.CancelledError):
        await deleting.client.delete("/v1/me", headers=headers)
    assert (await deleting.client.get("/v1/me", headers=headers)).status_code == 401  # gone here
    assert await owed_identity_deletions(sessions) == [
        ("user_leaving_as_the_process_ends", "session_user_leaving_as_the_process_ends")
    ]
    assert "user_leaving_as_the_process_ends" not in deleting.workos.deleted

    monkeypatch.setattr(workflows, "enqueue_workos_deletion", queue)  # the next process
    await workflows.owed_deletions(datetime.now(UTC), None)
    await _until(lambda: "user_leaving_as_the_process_ends" in deleting.workos.deleted)
    assert await owed_identity_deletions(sessions) == []
    # A deletion that queued its own work leaves nothing owed.
    headers = await deleting.adult("user_leaving_in_order")
    assert (await deleting.client.delete("/v1/me", headers=headers)).status_code == 204
    assert await owed_identity_deletions(sessions) == []
    # Wait for the work it queued: a test that ends first strands it in the app's shutdown.
    await _until(lambda: "user_leaving_in_order" in deleting.workos.deleted)


async def test_a_failed_deletion_takes_back_its_own_record_and_no_other(
    sessions: Sessions, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Two attempts at one deletion: the one that failed takes back its record, and the
    other's, which may have committed, stays on record."""
    keyring = Keyring(LocalKeyWrapper(os.urandom(32)))
    blobs = LocalBlobStore(tmp_path)
    user = await create_account(sessions, keyring)
    other = erasures.record(blobs, user)  # an attempt at the same moment

    async def fails(*_args: object, **_kwargs: object) -> None:
        raise RuntimeError("the database went away")

    monkeypatch.setattr(erasures, "delete_account", fails)
    with pytest.raises(RuntimeError):
        await erasures.erase(sessions, keyring, blobs, user)
    assert blobs.keys(erasures.PREFIX) == [other]
    assert erasures.recorded(blobs) == [user]


async def test_a_deletion_whose_notes_cannot_be_dropped_still_ends(
    sessions: Sessions, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    keyring = Keyring(LocalKeyWrapper(os.urandom(32)))
    blobs = LocalBlobStore(tmp_path)
    user = await create_account(sessions, keyring)

    def unreachable(*_args: object) -> None:
        raise OSError("the bucket did not answer")

    monkeypatch.setattr(undone, "drop", unreachable)
    await erasures.erase(sessions, keyring, blobs, user)
    assert erasures.recorded(blobs) == [user]
