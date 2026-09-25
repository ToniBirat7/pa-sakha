from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Process configuration, read from `PA_SAKHA_*` environment variables."""

    model_config = SettingsConfigDict(env_prefix="PA_SAKHA_", env_file=".env", extra="ignore")

    environment: Literal["local", "test", "staging", "production"] = "local"
