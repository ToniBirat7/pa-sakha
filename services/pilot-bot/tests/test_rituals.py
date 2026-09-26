from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta

from pilot_harness import Clock, FakeTelegram, ScriptedModel, make_bot, onboard, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from pa_sakha_core.db.accounts import find_identity
from pa_sakha_core.db.keyring import Keyring
from pa_sakha_core.db.models import PilotRitual
from pa_sakha_core.db.session import user_session
from pa_sakha_pilot import texts
from pa_sakha_pilot.bot import PilotBot

Sessions = async_sessionmaker[AsyncSession]
# 03:00 UTC is 08:45 in Kathmandu and 08:30 in Kolkata: both inside the morning window.
MORNING_UTC = datetime(2026, 10, 5, 3, 0, tzinfo=UTC)


def _prompts(telegram: FakeTelegram, chat_id: int) -> list[str]:
    return [s.text for s in telegram.to(chat_id) if s.text in texts.RITUAL_PROMPTS.values()]


async def test_morning_prompt_goes_out_once_in_local_time(
    bot: PilotBot, telegram: FakeTelegram, clock: Clock, new_id: Callable[[], int]
) -> None:
    me = new_id()
    await onboard(bot, me, country="NP")
    clock.now = MORNING_UTC
    await bot.send_due_prompts()
    await bot.send_due_prompts()
    assert _prompts(telegram, me) == [texts.RITUAL_PROMPTS["morning"]]


async def test_no_prompt_outside_the_window_or_for_paused_participants(
    bot: PilotBot, telegram: FakeTelegram, clock: Clock, new_id: Callable[[], int]
) -> None:
    late, paused = new_id(), new_id()
    await onboard(bot, late, country="NP")
    await onboard(bot, paused, country="NP")
    await bot.handle(text(paused, "/stop"))
    clock.now = MORNING_UTC + timedelta(hours=3)  # 11:45 in Kathmandu, window closed
    await bot.send_due_prompts()
    assert _prompts(telegram, late) == []
    clock.now = MORNING_UTC
    await bot.send_due_prompts()
    assert _prompts(telegram, paused) == []


async def test_a_reply_after_a_prompt_counts_toward_retention(
    bot: PilotBot, clock: Clock, sessions: Sessions, new_id: Callable[[], int]
) -> None:
    me = new_id()
    await onboard(bot, me, country="NP")
    clock.now = MORNING_UTC
    await bot.send_due_prompts()
    await bot.handle(text(me, "report, bank, gym"))
    user_id = await find_identity(sessions, "telegram", str(me))
    async with user_session(sessions, user_id) as session:  # pyright: ignore[reportArgumentType]
        ritual = await session.get(PilotRitual, (user_id, date(2026, 10, 5), "morning"))
    assert ritual is not None and ritual.replied_at is not None


async def test_a_failed_send_is_retried_on_the_next_tick(
    bot: PilotBot, telegram: FakeTelegram, clock: Clock, new_id: Callable[[], int]
) -> None:
    me = new_id()
    await onboard(bot, me, country="NP")
    clock.now = MORNING_UTC
    telegram.down = True
    await bot.send_due_prompts()
    telegram.down = False
    await bot.send_due_prompts()
    assert _prompts(telegram, me) == [texts.RITUAL_PROMPTS["morning"]]


async def test_no_prompts_after_the_pilot_ends(
    sessions: Sessions,
    keyring: Keyring,
    telegram: FakeTelegram,
    model: ScriptedModel,
    clock: Clock,
    new_id: Callable[[], int],
) -> None:
    ended = make_bot(
        sessions, keyring, telegram=telegram, model=model, clock=clock, ends_on=date(2026, 10, 4)
    )
    me = new_id()
    await onboard(ended, me, country="NP")
    clock.now = MORNING_UTC
    await ended.send_due_prompts()
    assert _prompts(telegram, me) == []
