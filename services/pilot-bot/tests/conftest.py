from collections.abc import Callable
from itertools import count

import pytest
from pilot_harness import Clock, FakeTelegram, ScriptedModel, make_bot
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from pa_sakha_core.db.keyring import Keyring
from pa_sakha_pilot.bot import PilotBot

_ids = count(7_000_000_000)


@pytest.fixture
def telegram() -> FakeTelegram:
    return FakeTelegram()


@pytest.fixture
def model() -> ScriptedModel:
    return ScriptedModel()


@pytest.fixture
def clock() -> Clock:
    return Clock()


@pytest.fixture
def bot(
    sessions: async_sessionmaker[AsyncSession],
    keyring: Keyring,
    telegram: FakeTelegram,
    model: ScriptedModel,
    clock: Clock,
) -> PilotBot:
    return make_bot(sessions, keyring, telegram=telegram, model=model, clock=clock)


@pytest.fixture
def new_id() -> Callable[[], int]:
    """A Telegram id no other test uses; the database is shared across the run."""
    return lambda: next(_ids)
