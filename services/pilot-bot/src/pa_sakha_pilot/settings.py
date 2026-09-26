from datetime import date, time

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class PilotSettings(BaseSettings):
    """Pilot bot configuration, read from `PA_SAKHA_PILOT_*` environment variables."""

    model_config = SettingsConfigDict(env_prefix="PA_SAKHA_PILOT_", env_file=".env", extra="ignore")

    # From @BotFather. The bot also serves as its own privacy policy host: `consent_url` must be
    # a public copy of docs/legal/pilot-consent.md (Telegram bot terms section 4).
    telegram_bot_token: SecretStr | None = None
    # Official Bot API, or a self-hosted Bot API server (https://github.com/tdlib/telegram-bot-api).
    api_base: str = "https://api.telegram.org"
    consent_url: str | None = None
    # The founder's own Telegram chat, for content-free crisis alerts.
    admin_chat_id: int | None = None
    morning_at: time = time(8, 0)
    evening_at: time = time(20, 30)
    # Prompts stop after this day and the reading tool stops working (pilot-consent.md).
    ends_on: date | None = None
