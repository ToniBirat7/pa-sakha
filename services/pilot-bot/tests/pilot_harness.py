"""A fake Telegram, a scripted model, and a bot wired to the test database."""

import tempfile
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, time
from pathlib import Path
from typing import Any

from pydantic_ai.exceptions import ModelHTTPError
from pydantic_ai.messages import ModelMessage, ModelResponse, ToolCallPart, UserPromptPart
from pydantic_ai.models import Model
from pydantic_ai.models.function import AgentInfo, FunctionModel
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from pa_sakha_core.db.keyring import Keyring
from pa_sakha_core.documents import LocalBlobStore
from pa_sakha_core.llm.registry import Endpoint, load_registry
from pa_sakha_core.llm.router import Router
from pa_sakha_core.llm.runtime import LlmRuntime
from pa_sakha_core.settings import Settings
from pa_sakha_pilot.bot import PilotBot
from pa_sakha_pilot.settings import PilotSettings
from pa_sakha_pilot.telegram import Buttons, TelegramError, Update

ADMIN_CHAT = 999
CONSENT_URL = "https://example.org/sakha-pilot"


@dataclass
class Sent:
    chat_id: int
    text: str
    buttons: Buttons | None


@dataclass
class FakeTelegram:
    sent: list[Sent] = field(default_factory=list[Sent])
    answered: list[str] = field(default_factory=list[str])
    down: bool = False

    async def get_updates(self, offset: int | None, wait_seconds: int) -> list[Update]:
        return []

    async def send_message(self, chat_id: int, text: str, buttons: Buttons | None = None) -> None:
        if self.down:
            raise TelegramError("sendMessage failed: unreachable")
        self.sent.append(Sent(chat_id, text, buttons))

    async def answer_callback(self, callback_id: str) -> None:
        self.answered.append(callback_id)

    def to(self, chat_id: int) -> list[Sent]:
        return [s for s in self.sent if s.chat_id == chat_id]


@dataclass
class ScriptedModel:
    """Every endpoint answers with `output`; records each prompt the model saw."""

    output: dict[str, Any] = field(
        default_factory=lambda: {"personal_topic": False, "reply": "Start with the report."}
    )
    failing: bool = False
    prompts: list[str] = field(default_factory=list[str])

    def build(self, endpoint: Endpoint) -> Model:
        def respond(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
            if self.failing:
                raise ModelHTTPError(503, endpoint.model, "overloaded")
            self.prompts.append(_last_prompt(messages))
            tool = info.output_tools[0].name
            return ModelResponse(parts=[ToolCallPart(tool, self.output)], model_name=endpoint.model)

        return FunctionModel(respond, model_name=endpoint.model)


def _last_prompt(messages: list[ModelMessage]) -> str:
    parts = [p for m in messages for p in m.parts if isinstance(p, UserPromptPart)]
    return str(parts[-1].content)


@dataclass
class Clock:
    now: datetime = field(default_factory=lambda: datetime(2026, 10, 5, 3, 0, tzinfo=UTC))

    def __call__(self) -> datetime:
        return self.now


def make_bot(
    sessions: async_sessionmaker[AsyncSession],
    keyring: Keyring,
    *,
    telegram: FakeTelegram,
    model: ScriptedModel,
    clock: Clock,
    ends_on: date | None = None,
) -> PilotBot:
    settings = Settings(_env_file=None, environment="test")  # pyright: ignore[reportCallIssue]
    router = Router(load_registry(), settings, model.build)
    pilot = PilotSettings(
        _env_file=None,  # pyright: ignore[reportCallIssue]
        consent_url=CONSENT_URL,
        admin_chat_id=ADMIN_CHAT,
        morning_at=time(8, 0),
        evening_at=time(20, 30),
        ends_on=ends_on,
    )
    return PilotBot(
        sessions=sessions,
        keyring=keyring,
        runtime=LlmRuntime(router, sessions),
        telegram=telegram,
        settings=pilot,
        blobs=LocalBlobStore(Path(tempfile.mkdtemp())),
        clock=clock,
    )


_update_ids = iter(range(1, 1_000_000))


def text(telegram_id: int, said: str, chat_type: str = "private") -> Update:
    return Update.model_validate(
        {
            "update_id": next(_update_ids),
            "message": {
                "message_id": 1,
                "chat": {"id": telegram_id, "type": chat_type},
                "from": {"id": telegram_id, "is_bot": False},
                "text": said,
            },
        }
    )


def button(telegram_id: int, data: str) -> Update:
    return Update.model_validate(
        {
            "update_id": next(_update_ids),
            "callback_query": {
                "id": f"cb{telegram_id}",
                "from": {"id": telegram_id, "is_bot": False},
                "data": data,
            },
        }
    )


async def onboard(bot: PilotBot, telegram_id: int, country: str = "NP") -> None:
    """First message, all four confirmations, and a country."""
    await bot.handle(text(telegram_id, "hi"))
    for step in range(1, 5):
        await bot.handle(button(telegram_id, f"consent:{step}:yes"))
    await bot.handle(button(telegram_id, f"country:{country}"))
