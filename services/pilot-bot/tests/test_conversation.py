from collections.abc import Callable
from datetime import timedelta
from decimal import Decimal

from pilot_harness import ADMIN_CHAT, Clock, FakeTelegram, ScriptedModel, onboard, text
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from pa_sakha_core.db.accounts import find_identity
from pa_sakha_core.db.models import Event, ModelCall, PilotCrisisDaily
from pa_sakha_core.db.session import user_session
from pa_sakha_core.llm.runtime import MeteredCall, record_calls
from pa_sakha_pilot import store, texts
from pa_sakha_pilot.bot import PilotBot

Sessions = async_sessionmaker[AsyncSession]


async def _sources(sessions: Sessions, telegram_id: int) -> list[str]:
    user_id = await find_identity(sessions, "telegram", str(telegram_id))
    async with user_session(sessions, user_id) as session:  # pyright: ignore[reportArgumentType]
        return list(await session.scalars(select(Event.source).order_by(Event.id)))


async def _model_calls(sessions: Sessions, telegram_id: int) -> int:
    user_id = await find_identity(sessions, "telegram", str(telegram_id))
    async with user_session(sessions, user_id) as session:  # pyright: ignore[reportArgumentType]
        return len(list(await session.scalars(select(ModelCall.id))))


async def test_a_planning_message_gets_the_model_reply_and_both_are_stored(
    bot: PilotBot, telegram: FakeTelegram, sessions: Sessions, new_id: Callable[[], int]
) -> None:
    me = new_id()
    await onboard(bot, me)
    await bot.handle(text(me, "finish the report, call the bank"))
    assert telegram.to(me)[-1].text.endswith("Start with the report.")
    assert await _sources(sessions, me) == [store.USER, store.BOT]
    assert await _model_calls(sessions, me) == 1


async def test_crisis_sends_fixed_resources_alerts_the_founder_and_calls_no_model(
    bot: PilotBot,
    telegram: FakeTelegram,
    model: ScriptedModel,
    sessions: Sessions,
    owner_engine: AsyncEngine,
    clock: Clock,
    new_id: Callable[[], int],
) -> None:
    me = new_id()
    await onboard(bot, me, country="NP")
    await bot.handle(text(me, "honestly i dont want to live anymore"))
    reply = telegram.to(me)[-1].text
    assert "1166" in reply and "988" not in reply  # Nepal's lines only
    [alert] = telegram.to(ADMIN_CHAT)[-1:]
    assert str(me) in alert.text and "anymore" not in alert.text  # who, never what
    assert model.prompts == []
    assert await _sources(sessions, me) == [store.HELD]
    async with owner_engine.connect() as connection:
        count = await connection.scalar(
            select(PilotCrisisDaily.activations).where(PilotCrisisDaily.day == clock.now.date())
        )
    assert count is not None and count >= 1


async def test_crisis_screen_covers_nepali_and_hindi(
    bot: PilotBot, telegram: FakeTelegram, model: ScriptedModel, new_id: Callable[[], int]
) -> None:
    for said in ("मलाई मर्न मन लाग्यो", "ab jeena nahi chahta", "मैं खुदकुशी के बारे में सोच रहा हूँ"):
        me = new_id()
        await onboard(bot, me, country="IN")
        await bot.handle(text(me, said))
        assert "14416" in telegram.to(me)[-1].text, said
    assert model.prompts == []


async def test_personal_topics_get_the_redirect_without_a_model_call(
    bot: PilotBot,
    telegram: FakeTelegram,
    model: ScriptedModel,
    sessions: Sessions,
    new_id: Callable[[], int],
) -> None:
    me = new_id()
    await onboard(bot, me)
    await bot.handle(text(me, "my divorce is taking all my energy"))
    assert "very personal" in telegram.to(me)[-1].text
    assert model.prompts == []
    assert await _sources(sessions, me) == [store.HELD]


async def test_a_reply_the_model_flags_as_personal_is_replaced_and_held(
    bot: PilotBot,
    telegram: FakeTelegram,
    model: ScriptedModel,
    sessions: Sessions,
    new_id: Callable[[], int],
) -> None:
    me = new_id()
    await onboard(bot, me)
    model.output = {"personal_topic": True, "reply": "Tell me more about your feelings."}
    await bot.handle(text(me, "things with my family are hard"))
    assert "feelings" not in telegram.to(me)[-1].text
    assert "very personal" in telegram.to(me)[-1].text
    assert await _sources(sessions, me) == [store.HELD]


async def test_held_messages_never_reach_a_later_model_prompt(
    bot: PilotBot, model: ScriptedModel, new_id: Callable[[], int]
) -> None:
    me = new_id()
    await onboard(bot, me)
    await bot.handle(text(me, "gym at 7"))
    await bot.handle(text(me, "i was diagnosed with something scary"))
    await bot.handle(text(me, "and groceries after"))
    assert len(model.prompts) == 2
    assert "gym at 7" in model.prompts[-1]
    assert "diagnosed" not in model.prompts[-1]


async def test_stored_messages_are_ciphertext(
    bot: PilotBot, owner_engine: AsyncEngine, sessions: Sessions, new_id: Callable[[], int]
) -> None:
    me = new_id()
    await onboard(bot, me)
    await bot.handle(text(me, "canary-7f3a submit the visa form"))
    user_id = await find_identity(sessions, "telegram", str(me))
    async with owner_engine.connect() as connection:
        blobs = list(
            await connection.scalars(select(Event.content).where(Event.user_id == user_id))
        )
    assert blobs and all(b"canary-7f3a" not in blob for blob in blobs)


async def test_ai_reminder_opens_each_session_and_repeats_every_three_hours(
    bot: PilotBot, telegram: FakeTelegram, clock: Clock, new_id: Callable[[], int]
) -> None:
    me = new_id()
    await onboard(bot, me)

    async def reply_after(gap: timedelta) -> str:
        clock.now += gap
        await bot.handle(text(me, "next task"))
        return telegram.to(me)[-1].text

    assert (await reply_after(timedelta(0))).startswith(texts.DISCLOSURE)
    assert not (await reply_after(timedelta(minutes=10))).startswith(texts.DISCLOSURE)
    # A conversation kept going (never 30 minutes of silence) still gets the 3-hour reminder.
    for _ in range(16):
        await reply_after(timedelta(minutes=10))
    assert (await reply_after(timedelta(minutes=10))).startswith(texts.DISCLOSURE)
    assert (await reply_after(timedelta(minutes=45))).startswith(texts.DISCLOSURE)


async def test_model_failure_and_hard_cap_send_fixed_messages(
    bot: PilotBot,
    telegram: FakeTelegram,
    model: ScriptedModel,
    sessions: Sessions,
    new_id: Callable[[], int],
) -> None:
    me = new_id()
    await onboard(bot, me)
    model.failing = True
    await bot.handle(text(me, "plan my day"))
    # First turn of a conversation: the AI reminder comes even when the model fails.
    assert telegram.to(me)[-1].text == f"{texts.DISCLOSURE}\n\n{texts.REPLY_FAILED}"
    model.failing = False
    user_id = await find_identity(sessions, "telegram", str(me))
    over_cap = MeteredCall("fast", "seed", "seed", 0, 0, 0, 0, Decimal(5), False, False)
    async with user_session(sessions, user_id) as session:  # pyright: ignore[reportArgumentType]
        await record_calls(session, user_id, [over_cap], 1)  # pyright: ignore[reportArgumentType]
    await bot.handle(text(me, "plan my day"))
    assert telegram.to(me)[-1].text.endswith(texts.DAILY_LIMIT)


async def test_stop_and_start_toggle_prompts(
    bot: PilotBot, telegram: FakeTelegram, sessions: Sessions, new_id: Callable[[], int]
) -> None:
    me = new_id()
    await onboard(bot, me)
    await bot.handle(text(me, "/stop"))
    assert telegram.to(me)[-1].text == texts.STOPPED
    assert not [e for e in await store.roster(sessions) if e.telegram_id == me and e.active]
    await bot.handle(text(me, "/start"))
    assert [e for e in await store.roster(sessions) if e.telegram_id == me and e.active]


async def test_timezone_command_validates_the_zone(
    bot: PilotBot, telegram: FakeTelegram, new_id: Callable[[], int]
) -> None:
    me = new_id()
    await onboard(bot, me)
    await bot.handle(text(me, "/timezone Mars/Olympus"))
    assert telegram.to(me)[-1].text == texts.TIMEZONE_HELP
    await bot.handle(text(me, "/timezone Asia/Dubai"))
    assert telegram.to(me)[-1].text == texts.timezone_set("Asia/Dubai")
