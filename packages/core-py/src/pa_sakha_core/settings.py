from typing import Literal

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Process configuration, read from `PA_SAKHA_*` environment variables."""

    model_config = SettingsConfigDict(env_prefix="PA_SAKHA_", env_file=".env", extra="ignore")

    environment: Literal["local", "test", "staging", "production"] = "local"
    database_url: str = "postgresql+psycopg://pasakha:pasakha@127.0.0.1:5434/pasakha"
    # Role the application runs as; row-level security applies to it (ADR 0017).
    database_app_role: str = "pa_sakha_app"
    # Base64 32-byte root key for the local key wrapper (dev and test only; KMS elsewhere).
    local_root_key: SecretStr | None = None
