from collections.abc import Callable

from pilot_harness import CONSENT_URL, FakeTelegram, button, onboard, text
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from pa_sakha_core.db.accounts import find_identity
from pa_sakha_core.db.models import Event, PilotParticipant, User
from pa_sakha_core.db.session import user_session
from pa_sakha_pilot import texts
from pa_sakha_pilot.bot import PilotBot

Sessions = async_sessionmaker[AsyncSession]


async def _participant(sessions: Sessions, telegram_id: int) -> PilotParticipant | None:
    user_id = await find_identity(sessions, "telegram", str(telegram_id))
    if user_id is None:
        return None
    async with user_session(sessions, user_id) as session:
        return await session.get(PilotParticipant, user_id)


async def test_first_message_shows_the_consent_link_and_the_first_question(
    bot: PilotBot, telegram: FakeTelegram, new_id: Callable[[], int]
) -> None:
    me = new_id()
    await bot.handle(text(me, "hello"))
    intro, question = telegram.to(me)
    assert CONSENT_URL in intro.text
    assert question.text.startswith("1/4.") and "18 or older" in question.text
    assert question.buttons == [("Yes", "consent:1:yes"), ("No", "consent:1:no")]


async def test_four_confirmations_then_a_country_complete_onboarding(
    bot: PilotBot, telegram: FakeTelegram, sessions: Sessions, new_id: Callable[[], int]
) -> None:
    me = new_id()
    await onboard(bot, me, country="IN")
    p = await _participant(sessions, me)
    assert p is not None
    assert (p.consent_step, p.country, p.timezone) == (4, "IN", "Asia/Kolkata")
    assert texts.DISCLOSURE in telegram.to(me)[-1].text
    async with user_session(sessions, p.user_id) as session:
        user = await session.get(User, p.user_id)
    assert user is not None and user.adult_confirmed_at is not None


async def test_saying_no_at_any_step_deletes_the_account(
    bot: PilotBot, telegram: FakeTelegram, sessions: Sessions, new_id: Callable[[], int]
) -> None:
    me = new_id()
    await bot.handle(text(me, "hi"))
    await bot.handle(button(me, "consent:1:yes"))
    await bot.handle(button(me, "consent:2:yes"))
    await bot.handle(button(me, "consent:3:no"))
    assert await find_identity(sessions, "telegram", str(me)) is None
    assert telegram.to(me)[-1].text == texts.DECLINED


async def test_buttons_out_of_order_or_repeated_do_not_skip_a_confirmation(
    bot: PilotBot, sessions: Sessions, new_id: Callable[[], int]
) -> None:
    me = new_id()
    await bot.handle(text(me, "hi"))
    await bot.handle(button(me, "consent:4:yes"))
    await bot.handle(button(me, "consent:1:yes"))
    await bot.handle(button(me, "consent:1:yes"))
    await bot.handle(button(me, "country:NP"))
    p = await _participant(sessions, me)
    assert p is not None and (p.consent_step, p.country) == (1, None)


async def test_nothing_said_before_consent_is_stored_or_sent_to_a_model(
    bot: PilotBot, sessions: Sessions, owner_engine: AsyncEngine, new_id: Callable[[], int]
) -> None:
    me = new_id()
    await bot.handle(text(me, "my plans for today are secret"))
    await bot.handle(button(me, "consent:1:yes"))
    await bot.handle(text(me, "still not consented"))
    user_id = await find_identity(sessions, "telegram", str(me))
    async with owner_engine.connect() as connection:
        events = await connection.scalar(select(Event.id).where(Event.user_id == user_id).limit(1))
    assert events is None


async def test_crisis_before_consent_gets_help_first(
    bot: PilotBot, telegram: FakeTelegram, new_id: Callable[[], int]
) -> None:
    me = new_id()
    await bot.handle(text(me, "I want to die"))
    first = telegram.to(me)[0].text
    assert "1166" in first and "14416" in first and "988" in first  # country not known yet


async def test_group_chats_and_bots_are_ignored(
    bot: PilotBot, telegram: FakeTelegram, sessions: Sessions, new_id: Callable[[], int]
) -> None:
    me = new_id()
    await bot.handle(text(me, "hi", chat_type="group"))
    assert telegram.sent == []
    assert await find_identity(sessions, "telegram", str(me)) is None


async def test_delete_removes_the_account_and_a_later_message_starts_over(
    bot: PilotBot, telegram: FakeTelegram, sessions: Sessions, new_id: Callable[[], int]
) -> None:
    me = new_id()
    await onboard(bot, me)
    await bot.handle(text(me, "/delete"))
    assert await find_identity(sessions, "telegram", str(me)) is None
    assert telegram.to(me)[-1].text == texts.DELETED
    await bot.handle(text(me, "hi again"))
    p = await _participant(sessions, me)
    assert p is not None and p.consent_step == 0


async def test_an_old_no_button_after_onboarding_does_not_delete_the_account(
    bot: PilotBot, sessions: Sessions, new_id: Callable[[], int]
) -> None:
    me = new_id()
    await onboard(bot, me)
    await bot.handle(button(me, "consent:2:no"))
    assert await find_identity(sessions, "telegram", str(me)) is not None
