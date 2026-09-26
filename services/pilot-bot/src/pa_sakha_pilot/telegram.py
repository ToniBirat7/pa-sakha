"""The slice of the official Telegram Bot API the pilot uses (https://core.telegram.org/bots/api)."""

from typing import Any, Protocol

import httpx2
from pydantic import BaseModel, ConfigDict, Field


class _Model(BaseModel):
    model_config = ConfigDict(extra="ignore", populate_by_name=True)


class Chat(_Model):
    id: int
    type: str


class TelegramUser(_Model):
    id: int
    is_bot: bool = False
    language_code: str | None = None


class Message(_Model):
    message_id: int
    chat: Chat
    sender: TelegramUser | None = Field(default=None, alias="from")
    text: str | None = None


class CallbackQuery(_Model):
    id: str
    sender: TelegramUser = Field(alias="from")
    message: Message | None = None
    data: str | None = None


class Update(_Model):
    update_id: int
    message: Message | None = None
    callback_query: CallbackQuery | None = None


type Buttons = list[tuple[str, str]]  # (label, callback data), one row


class TelegramError(RuntimeError):
    pass


class TelegramApi(Protocol):
    async def get_updates(self, offset: int | None, wait_seconds: int) -> list[Update]: ...

    async def send_message(
        self, chat_id: int, text: str, buttons: Buttons | None = None
    ) -> None: ...

    async def answer_callback(self, callback_id: str) -> None: ...


class BotApiClient:
    """Long polling, so the bot needs no public URL and runs anywhere with outbound HTTPS."""

    def __init__(
        self,
        token: str,
        client: httpx2.AsyncClient | None = None,
        api_base: str = "https://api.telegram.org",
    ) -> None:
        self._base = f"{api_base.rstrip('/')}/bot{token}"
        self._client = client or httpx2.AsyncClient(timeout=70)

    async def get_updates(self, offset: int | None, wait_seconds: int) -> list[Update]:
        body: dict[str, Any] = {
            "timeout": wait_seconds,
            "allowed_updates": ["message", "callback_query"],
        }
        if offset is not None:
            body["offset"] = offset
        result = await self._call("getUpdates", body)
        return [Update.model_validate(u) for u in result]

    async def send_message(self, chat_id: int, text: str, buttons: Buttons | None = None) -> None:
        body: dict[str, Any] = {
            "chat_id": chat_id,
            "text": text,
            "link_preview_options": {"is_disabled": True},
        }
        if buttons:
            keyboard = [[{"text": label, "callback_data": data} for label, data in buttons]]
            body["reply_markup"] = {"inline_keyboard": keyboard}
        await self._call("sendMessage", body)

    async def answer_callback(self, callback_id: str) -> None:
        await self._call("answerCallbackQuery", {"callback_query_id": callback_id})

    async def close(self) -> None:
        await self._client.aclose()

    async def _call(self, method: str, body: dict[str, Any]) -> Any:
        try:
            response = await self._client.post(f"{self._base}/{method}", json=body)
            payload = response.json()
        except (httpx2.HTTPError, ValueError) as exc:
            # Never let the URL (it holds the bot token) reach logs through the exception.
            raise TelegramError(f"{method} failed: {type(exc).__name__}") from None
        if not payload.get("ok"):
            raise TelegramError(f"{method} failed: {payload.get('description', 'unknown error')}")
        return payload["result"]
