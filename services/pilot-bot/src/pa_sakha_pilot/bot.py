"""The concierge pilot bot (#23): consent gate, rituals, and the safety order of operations.

Every user message goes through, in order:
1. the crisis screen (fixed resources, founder alert, no model call);
2. the personal-topic screen (fixed redirect, no model call; A-14);
3. the model, whose `personal_topic` flag swaps its reply for the same redirect.
Messages from steps 1 and 2, and flagged ones from step 3, are stored as held and never sent
to a model again.
"""

import logging
from collections.abc import Callable
from datetime import UTC, date, datetime, time, timedelta
from typing import cast, get_args
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic_ai.exceptions import AgentRunError, FallbackExceptionGroup
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from pa_sakha_core.db.accounts import (
    account_for_identity,
    confirm_adult,
    find_identity,
)
from pa_sakha_core.db.erasures import erase
from pa_sakha_core.db.keyring import Keyring
from pa_sakha_core.db.models import Ritual
from pa_sakha_core.db.session import user_session
from pa_sakha_core.documents import BlobStore
from pa_sakha_core.llm.registry import schema_words
from pa_sakha_core.llm.router import MissingApiKeyError
from pa_sakha_core.llm.runtime import BudgetExceededError, LlmRuntime
from pa_sakha_pilot import store, texts
from pa_sakha_pilot.reply import PilotReply, build_prompt, reply_agent
from pa_sakha_pilot.safety import (
    COUNTRIES,
    DEFAULT_TIMEZONES,
    Country,
    crisis_message,
    is_crisis,
    is_personal,
    personal_redirect,
)
from pa_sakha_pilot.settings import PilotSettings
from pa_sakha_pilot.telegram import CallbackQuery, Message, TelegramApi, TelegramError, Update

log = logging.getLogger(__name__)
CONSENT_STEPS = len(texts.CONSENT_QUESTIONS)
SESSION_GAP = timedelta(minutes=30)  # a new conversation starts after this much silence
DISCLOSURE_EVERY = timedelta(hours=3)  # ai-disclosure.md, New York GBL Article 47
PROMPT_WINDOW = timedelta(hours=2)  # a late start never sends a stale morning prompt
RITUALS: tuple[Ritual, ...] = get_args(Ritual)


def utc_now() -> datetime:
    return datetime.now(UTC)


class PilotBot:
    def __init__(
        self,
        *,
        sessions: async_sessionmaker[AsyncSession],
        keyring: Keyring,
        runtime: LlmRuntime,
        telegram: TelegramApi,
        settings: PilotSettings,
        blobs: BlobStore,  # where a deletion is put on record (`pa_sakha_core.db.erasures`)
        clock: Callable[[], datetime] = utc_now,
    ) -> None:
        if not settings.consent_url:
            # Telegram bot terms section 4: the privacy policy must be easily accessible.
            raise ValueError("PA_SAKHA_PILOT_CONSENT_URL must link a public copy of the consent")
        self._consent_url = settings.consent_url
        self._sessions = sessions
        self._blobs = blobs
        self._keyring = keyring
        self._runtime = runtime
        self._telegram = telegram
        self._settings = settings
        self._clock = clock
        self._agent = reply_agent()

    # Updates

    async def handle(self, update: Update) -> None:
        if update.callback_query is not None:
            await self._on_button(update.callback_query)
        elif (message := update.message) is not None and _is_private_text(message):
            assert message.sender is not None and message.text is not None
            await self._on_text(message.sender.id, message.text)

    async def _on_text(self, telegram_id: int, said: str) -> None:
        command = _command(said)
        if command == "/delete":
            await self._delete(telegram_id)
            return
        user_id = await self._account(telegram_id)
        async with user_session(self._sessions, user_id) as session:
            p = await store.participant(session, user_id)
            step, paused = p.consent_step, p.paused
            country = cast(Country | None, p.country)
        if step < CONSENT_STEPS or country is None:
            if is_crisis(said):
                # Help comes first, even before consent; nothing is stored or forwarded.
                await store.count_crisis(self._sessions, self._clock().date())
                await self._send(telegram_id, crisis_message(country))
            if step < CONSENT_STEPS:
                await self._ask_consent(telegram_id, step)
            else:
                await self._ask_country(telegram_id)
            return
        match command:
            case "/start":
                await self._set(user_id, paused=False)
                await self._send(telegram_id, texts.RESUMED if paused else texts.HELP)
            case "/stop":
                await self._set(user_id, paused=True)
                await self._send(telegram_id, texts.STOPPED)
            case "/help":
                await self._send(telegram_id, texts.HELP)
            case "/timezone":
                await self._set_timezone(user_id, telegram_id, said)
            case None:
                await self._converse(user_id, telegram_id, said, country)
            case _:
                await self._send(telegram_id, texts.HELP)

    async def _on_button(self, query: CallbackQuery) -> None:
        await self._telegram.answer_callback(query.id)
        telegram_id, data = query.sender.id, query.data or ""
        user_id = await find_identity(self._sessions, store.PROVIDER, str(telegram_id))
        if user_id is None:
            await self._send(telegram_id, texts.SEND_START)
            return
        kind, _, value = data.partition(":")
        if kind == "consent":
            await self._on_consent(user_id, telegram_id, value)
        elif kind == "country" and value in COUNTRIES:
            await self._on_country(user_id, telegram_id, value)

    # Consent (pilot-consent.md): four separate confirmations, in order; any "no" deletes.

    async def _on_consent(self, user_id: UUID, telegram_id: int, value: str) -> None:
        number, _, answer = value.partition(":")
        async with user_session(self._sessions, user_id) as session:
            p = await store.participant(session, user_id)
            if number != str(p.consent_step + 1) or answer not in ("yes", "no"):
                return  # a stale or repeated button; the open question stands
            if answer == "yes":
                p.consent_step += 1
            step = p.consent_step
        if answer == "no":
            await erase(self._sessions, self._keyring, self._blobs, user_id)
            await self._send(telegram_id, texts.DECLINED)
            return
        if step == 1:
            await confirm_adult(self._sessions, user_id)
        if step < CONSENT_STEPS:
            await self._ask_consent(telegram_id, step)
        else:
            await self._ask_country(telegram_id)

    async def _ask_consent(self, telegram_id: int, step: int) -> None:
        if step == 0:
            await self._send(telegram_id, texts.intro(self._consent_url))
        question = texts.CONSENT_QUESTIONS[step]
        number = step + 1
        await self._telegram.send_message(
            telegram_id,
            f"{number}/{CONSENT_STEPS}. {question}",
            [("Yes", f"consent:{number}:yes"), ("No", f"consent:{number}:no")],
        )

    async def _ask_country(self, telegram_id: int) -> None:
        buttons = [(name, f"country:{code}") for code, name in COUNTRIES.items()]
        await self._telegram.send_message(telegram_id, texts.ASK_COUNTRY, buttons)

    async def _on_country(self, user_id: UUID, telegram_id: int, country: Country) -> None:
        async with user_session(self._sessions, user_id) as session:
            p = await store.participant(session, user_id)
            if p.consent_step < CONSENT_STEPS:
                return
            p.country = country
            p.timezone = p.timezone or DEFAULT_TIMEZONES[country]
            timezone = p.timezone
        await self._send(telegram_id, texts.welcome(self._settings, timezone))

    # Conversation

    async def _converse(self, user_id: UUID, telegram_id: int, said: str, country: Country) -> None:
        now = self._clock()
        disclose = await self._touch(user_id, now)
        if is_crisis(said):
            await self._hold(user_id, said)
            await store.count_crisis(self._sessions, now.date())
            await self._send(telegram_id, crisis_message(country))
            await self._alert_founder(telegram_id)
            return
        if is_personal(said):
            await self._hold(user_id, said)
            await self._send(telegram_id, _prefixed(disclose, personal_redirect(country)))
            return

        async with user_session(self._sessions, user_id) as session:
            p = await store.participant(session, user_id)
            local_day = _local_day(now, p.timezone)
            ritual = await store.mark_replied(session, user_id, local_day, now)
            earlier = await store.history(session, self._keyring, user_id)
        try:
            result = await self._runtime.run(
                self._agent,
                build_prompt(earlier, ritual, said),
                user_id=user_id,
                tier="fast",
                also=(schema_words(PilotReply),),
            )
        except BudgetExceededError:
            await self._save(user_id, (store.USER, said))
            await self._send(telegram_id, _prefixed(disclose, texts.DAILY_LIMIT))
            return
        except (AgentRunError, FallbackExceptionGroup, MissingApiKeyError) as exc:
            log.error("reply failed: %s", type(exc).__name__)  # type only, never content
            await self._save(user_id, (store.USER, said))
            await self._send(telegram_id, _prefixed(disclose, texts.REPLY_FAILED))
            return
        out: PilotReply = result.output
        if out.personal_topic:
            await self._hold(user_id, said)
            await self._send(telegram_id, _prefixed(disclose, personal_redirect(country)))
            return
        await self._save(user_id, (store.USER, said), (store.BOT, out.reply))
        await self._send(telegram_id, _prefixed(disclose, out.reply))

    async def _touch(self, user_id: UUID, now: datetime) -> bool:
        """Record activity; True when this reply must carry the AI reminder (ai-disclosure.md)."""
        async with user_session(self._sessions, user_id) as session:
            p = await store.participant(session, user_id)
            new_session = p.last_message_at is None or now - p.last_message_at >= SESSION_GAP
            overdue = p.last_disclosure_at is None or now - p.last_disclosure_at >= DISCLOSURE_EVERY
            p.last_message_at = now
            if new_session or overdue:
                p.last_disclosure_at = now
            return new_session or overdue

    async def _hold(self, user_id: UUID, said: str) -> None:
        await self._save(user_id, (store.HELD, said))

    async def _save(self, user_id: UUID, *messages: tuple[str, str]) -> None:
        async with user_session(self._sessions, user_id) as session:
            for source, said in messages:
                await store.save_message(session, self._keyring, user_id, source, said)

    async def _alert_founder(self, telegram_id: int) -> None:
        """Content-free: who to review, never what they said (crisis-protocol.md pilot note)."""
        if self._settings.admin_chat_id is None:
            log.warning("crisis screen matched and no admin chat is configured")
            return
        await self._send(self._settings.admin_chat_id, texts.founder_alert(telegram_id))

    # Account and settings

    async def _account(self, telegram_id: int) -> UUID:
        account = await account_for_identity(
            self._sessions, self._keyring, store.PROVIDER, str(telegram_id)
        )
        return account.user_id

    async def _delete(self, telegram_id: int) -> None:
        user_id = await find_identity(self._sessions, store.PROVIDER, str(telegram_id))
        if user_id is not None:
            await erase(self._sessions, self._keyring, self._blobs, user_id)
        await self._send(telegram_id, texts.DELETED)

    async def _set(self, user_id: UUID, *, paused: bool) -> None:
        async with user_session(self._sessions, user_id) as session:
            (await store.participant(session, user_id)).paused = paused

    async def _set_timezone(self, user_id: UUID, telegram_id: int, said: str) -> None:
        name = said.split(maxsplit=1)[1].strip() if len(said.split()) > 1 else ""
        try:
            ZoneInfo(name)
        except ZoneInfoNotFoundError, ValueError:
            await self._send(telegram_id, texts.TIMEZONE_HELP)
            return
        async with user_session(self._sessions, user_id) as session:
            (await store.participant(session, user_id)).timezone = name
        await self._send(telegram_id, texts.timezone_set(name))

    async def _send(self, chat_id: int, message: str) -> None:
        await self._telegram.send_message(chat_id, message)

    # Rituals

    async def send_due_prompts(self) -> int:
        """Send each active participant's morning or evening prompt once, near its local time."""
        now = self._clock()
        ends_on = self._settings.ends_on
        sent = 0
        for entry in await store.roster(self._sessions):
            if not entry.active or entry.timezone is None:
                continue
            local = now.astimezone(ZoneInfo(entry.timezone))
            if ends_on is not None and local.date() > ends_on:
                continue
            for ritual in RITUALS:
                if _due(local, self._ritual_time(ritual)):
                    sent += await self._prompt(entry, local.date(), ritual)
        return sent

    async def _prompt(self, entry: store.RosterEntry, local_day: date, ritual: Ritual) -> int:
        async with user_session(self._sessions, entry.user_id) as session:
            if not await store.claim_ritual(session, entry.user_id, local_day, ritual):
                return 0
        try:
            await self._send(entry.telegram_id, texts.RITUAL_PROMPTS[ritual])
        except TelegramError:
            # Release the claim so the next tick retries within the window.
            async with user_session(self._sessions, entry.user_id) as session:
                await store.unclaim_ritual(session, entry.user_id, local_day, ritual)
            log.warning("could not send the %s prompt", ritual)
            return 0
        return 1

    def _ritual_time(self, ritual: Ritual) -> time:
        return self._settings.morning_at if ritual == "morning" else self._settings.evening_at


def _is_private_text(message: Message) -> bool:
    sender = message.sender
    return (
        message.chat.type == "private"
        and message.text is not None
        and sender is not None
        and not sender.is_bot
    )


def _command(said: str) -> str | None:
    """`/start`, `/stop@SakhaBot args` and the like, lowercased; None for ordinary text."""
    if not said.startswith("/"):
        return None
    return said.split(maxsplit=1)[0].split("@", 1)[0].lower()


def _prefixed(disclose: bool, reply: str) -> str:
    return f"{texts.DISCLOSURE}\n\n{reply}" if disclose else reply


def _local_day(now: datetime, timezone: str | None) -> date:
    return now.astimezone(ZoneInfo(timezone)).date() if timezone else now.date()


def _due(local: datetime, at: time) -> bool:
    start = local.replace(hour=at.hour, minute=at.minute, second=0, microsecond=0)
    return start <= local < start + PROMPT_WINDOW
