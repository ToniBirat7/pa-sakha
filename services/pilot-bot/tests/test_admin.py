from collections.abc import Callable
from datetime import date
from pathlib import Path

import pytest
from pilot_harness import Clock, onboard, text
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from pa_sakha_core.db import erasures
from pa_sakha_core.db.accounts import find_identity
from pa_sakha_core.db.keyring import Keyring
from pa_sakha_core.db.models import PilotAccessLog
from pa_sakha_core.db.session import user_session
from pa_sakha_core.documents import LocalBlobStore
from pa_sakha_pilot import admin, store
from pa_sakha_pilot.bot import PilotBot
from pa_sakha_pilot.settings import PilotSettings

Sessions = async_sessionmaker[AsyncSession]


def _pilot(ends_on: date | None = None) -> PilotSettings:
    return PilotSettings(_env_file=None, ends_on=ends_on)  # pyright: ignore[reportCallIssue]


async def test_read_decrypts_the_conversation_and_logs_the_access(
    bot: PilotBot, sessions: Sessions, keyring: Keyring, new_id: Callable[[], int]
) -> None:
    me = new_id()
    await onboard(bot, me)
    await bot.handle(text(me, "gym at 7"))
    await bot.handle(text(me, "my divorce"))
    lines = await admin.read(sessions, keyring, _pilot(), me, "weekly review")
    assert any("[user] gym at 7" in line for line in lines)
    assert any("[sakha] Start with the report." in line for line in lines)
    assert any("[user, held] my divorce" in line for line in lines)
    user_id = await find_identity(sessions, "telegram", str(me))
    async with user_session(sessions, user_id) as session:  # pyright: ignore[reportArgumentType]
        reasons = list(await session.scalars(select(PilotAccessLog.reason)))
    assert reasons == ["weekly review"]


async def test_read_stops_working_after_the_pilot_ends(
    bot: PilotBot, sessions: Sessions, keyring: Keyring, clock: Clock, new_id: Callable[[], int]
) -> None:
    me = new_id()
    await onboard(bot, me)
    with pytest.raises(admin.PilotEndedError):
        await admin.read(sessions, keyring, _pilot(ends_on=date(2020, 1, 1)), me, "late")


async def test_report_is_aggregate_only(
    bot: PilotBot, sessions: Sessions, new_id: Callable[[], int]
) -> None:
    me = new_id()
    await onboard(bot, me)
    lines = await admin.report(sessions)
    assert lines[0].startswith("week")
    assert not any(str(me) in line for line in lines)


async def test_purge_deletes_every_participant(
    bot: PilotBot, sessions: Sessions, keyring: Keyring, new_id: Callable[[], int], tmp_path: Path
) -> None:
    first, second = new_id(), new_id()
    await onboard(bot, first)
    await bot.handle(text(second, "hi"))  # mid-consent participants go too
    blobs = LocalBlobStore(tmp_path)
    deleted = await admin.purge(sessions, keyring, blobs)
    assert deleted >= 2
    # Each is on record, so a restored backup has them deleted again.
    assert len(erasures.recorded(blobs)) == deleted
    assert await store.roster(sessions) == []
    assert await find_identity(sessions, "telegram", str(second)) is None


def test_purge_needs_confirmation() -> None:
    args = admin.parse(["purge"])
    assert args.yes is False
