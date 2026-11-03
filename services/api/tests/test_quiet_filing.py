"""Background filing waits for a quiet minute (report 45, I10): it runs on the same Groq
minute as the person's next turn."""

import time
from datetime import UTC, datetime, timedelta
from uuid import UUID

import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from pa_sakha_api import workflows
from pa_sakha_core.chat import MessageContent, _store  # pyright: ignore[reportPrivateUsage]
from pa_sakha_core.db.accounts import create_account
from pa_sakha_core.db.keyring import Keyring
from pa_sakha_core.db.session import user_session

Sessions = async_sessionmaker[AsyncSession]


async def _said(
    sessions: Sessions, keyring: Keyring, user: UUID, at: datetime, role: str = "user"
) -> None:
    async with user_session(sessions, user) as db:
        await _store(db, keyring, user, role, MessageContent(text="Plan my day"), at=at)


@pytest.fixture
def short_minute(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(workflows, "QUIET_S", 0.4)
    monkeypatch.setattr(workflows, "QUIET_MOST_S", 1.0)


@pytest.mark.usefixtures("short_minute")
async def test_filing_waits_out_the_minute_after_the_last_message(
    sessions: Sessions, keyring: Keyring
) -> None:
    user = await create_account(sessions, keyring)
    assert await workflows.quiet_minute(sessions, user) == 0.0  # nothing said: at once
    await _said(sessions, keyring, user, datetime.now(UTC) - timedelta(seconds=5))
    assert await workflows.quiet_minute(sessions, user) == 0.0  # said a while ago
    await _said(sessions, keyring, user, datetime.now(UTC), role="assistant")
    assert await workflows.quiet_minute(sessions, user) == 0.0  # Sakha's own reply does not count
    await _said(sessions, keyring, user, datetime.now(UTC))
    started = time.monotonic()
    waited = await workflows.quiet_minute(sessions, user)
    assert 0.3 < waited <= 0.4 and 0.3 < time.monotonic() - started < 0.8


@pytest.mark.usefixtures("short_minute")
async def test_filing_waits_no_longer_than_its_most(sessions: Sessions, keyring: Keyring) -> None:
    user = await create_account(sessions, keyring)
    await _said(sessions, keyring, user, datetime.now(UTC) + timedelta(seconds=30))  # keeps talking
    started = time.monotonic()
    assert await workflows.quiet_minute(sessions, user) == pytest.approx(1.0)
    assert time.monotonic() - started < 1.5
