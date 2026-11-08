from pathlib import Path
from typing import Annotated, Literal, Self

from pydantic import SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

Environment = Literal["local", "test", "staging", "production"]


class Settings(BaseSettings):
    """Process configuration, read from `PA_SAKHA_*` environment variables."""

    model_config = SettingsConfigDict(env_prefix="PA_SAKHA_", env_file=".env", extra="ignore")

    environment: Environment = "local"
    # Whether the daily budgets refuse work at their hard cap. Unset, they do in staging and
    # production only: the beta meters every token and refuses nothing (the founder,
    # 2026-11-07, after "Voice is used up for today" in an hour of testing).
    budget_caps: bool | None = None
    database_url: str = "postgresql+psycopg://pasakha:pasakha@127.0.0.1:5434/pasakha"
    # Role the application runs as; row-level security applies to it (ADR 0017).
    database_app_role: str = "pa_sakha_app"
    # Connections the app's pool keeps, and how many more it opens under load. The API turns
    # new requests away with 503 once all of them have been taken for `database_busy_wait_s`.
    database_pool_size: int = 5
    database_pool_overflow: int = 10
    # DBOS's own pool for its tables (schema `dbos`), beside the app's; its default, made
    # explicit so the connection budget per task can be counted (`connections_per_task`).
    database_dbos_pool_size: int = 20
    database_busy_wait_s: float = 2.0
    # Deadlines of our own on the database (report 29, D1). Without them a lock wait or an
    # unreachable host holds a pooled connection for as long as it lasts. A statement of ours
    # takes milliseconds; a transaction is never left open across a model call.
    database_connect_timeout_s: int = 5
    database_lock_timeout_s: float = 5.0
    database_statement_timeout_s: float = 30.0
    database_idle_in_transaction_s: float = 120.0
    # Base64 32-byte root key for the local key wrapper (dev and test only; KMS elsewhere).
    local_root_key: SecretStr | None = None
    # AWS KMS key that wraps data keys in staging and production: a key id or ARN, not an
    # alias, since each wrapped key records this value and is unwrapped by it later.
    kms_key_id: str | None = None
    # Earlier KMS keys whose wrapped data keys are still read (comma-separated), in the form
    # they were configured with when they wrapped: each row names its key (report 25).
    kms_old_key_ids: Annotated[list[str], NoDecode] = []

    # Sign-in (ADR 0016). "dev" trusts `dev:<subject>` bearer tokens and is refused outside
    # local and test, and whenever the API is public; "workos" verifies AuthKit JWTs; "invite"
    # signs in only with a code the founder made (ADR 0039, `python -m pa_sakha_core.beta`).
    auth_mode: Literal["dev", "workos", "invite"] = "dev"
    # Reachable from the internet (Tailscale Funnel, ADR 0039): `dev` would make anyone who
    # reaches it the founder, so it is refused.
    public: bool = False
    # The address people reach the API at; the invitation page's links are built from it.
    public_url: str = "http://127.0.0.1:8000"
    workos_api_key: SecretStr | None = None
    workos_client_id: str | None = None
    workos_issuer: str = "https://api.workos.com/"
    workos_webhook_secret: SecretStr | None = None  # signs POST /v1/webhooks/workos
    # Google Calendar (#33): our own OAuth client; the redirect lands on the web origin.
    google_client_id: str | None = None
    google_client_secret: SecretStr | None = None
    google_redirect_uri: str = "http://localhost:5173/v1/connectors/google/callback"
    # Public HTTPS URL of POST /v1/webhooks/google-calendar; unset, sync polls instead of push.
    google_calendar_webhook: str | None = None
    # Where an alert reaches a person (#126): a Pushover application token and the key of the
    # person or group to tell. Either unset, an alert stays a log line.
    alert_pushover_token: SecretStr | None = None
    alert_pushover_user: SecretStr | None = None
    # Exact redirect URI registered for the mobile apps (reverse-domain private-use scheme,
    # RFC 8252 section 7.1). Desktop apps use http://127.0.0.1:<any port>/callback.
    mobile_redirect_uri: str = "app.pasakha:/oauth/callback"
    # Web sign-in (ADR 0019): the web app's origin, the callback AuthKit redirects to (served
    # through the web app's proxy so the session cookie is first-party), and the key that seals
    # session cookies (a Fernet key; generated per process in local and test when unset).
    web_origin: str = "http://localhost:5173"
    web_redirect_uri: str = "http://localhost:5173/v1/auth/web/callback"
    cookie_secret: SecretStr | None = None

    # Models (ADR 0004). Registry path defaults to the file shipped in pa_sakha_core.llm.
    model_registry: Path | None = None
    anthropic_api_key: SecretStr | None = None
    openai_api_key: SecretStr | None = None
    gemini_api_key: SecretStr | None = None
    deepseek_api_key: SecretStr | None = None
    deepseek_api_keys: Annotated[list[SecretStr], NoDecode] = []
    typesafe_api_key: SecretStr | None = None
    # Comma-separated key lists, used in turn (llm/keys.py); the single Gemini key joins its list.
    gemini_api_keys: Annotated[list[SecretStr], NoDecode] = []
    # The Gemini API version the Live front connects on (`front.open_session`, ADR 0038):
    # v1beta today; v1alpha when a Live field is only there.
    gemini_live_api_version: str = "v1beta"
    groq_api_keys: Annotated[list[SecretStr], NoDecode] = []
    mistral_api_keys: Annotated[list[SecretStr], NoDecode] = []
    cerebras_api_keys: Annotated[list[SecretStr], NoDecode] = []
    # NVIDIA's API catalog (A-49): its trial terms allow evaluation only and let NVIDIA improve
    # its models on what it gets, so its endpoints are marked `trains` and serve synthetic
    # evals alone. One key per account; a second key adds no capacity (report 27).
    nvidia_api_keys: Annotated[list[SecretStr], NoDecode] = []
    # Keys of a billed Google AI Studio project (Q-37, A-30): paid Gemini does not train but
    # keeps abuse logs for 55 days, so it serves non-intimate turns only; evals use it as
    # overflow (A-71).
    gemini_paid_api_keys: Annotated[list[SecretStr], NoDecode] = []
    # Groq keys only evals use (pa_sakha_evals.eval_settings), from organizations the app's
    # keys are not in: Groq caps tokens per organization per day, and Groq is the app's only
    # route that neither trains nor keeps data, so an eval run must not spend daily use.
    eval_groq_api_keys: Annotated[list[SecretStr], NoDecode] = []
    # Azure Speech resource keys (A-89), each for the region its speaker names in the registry;
    # real-time synthesis keeps neither the text nor the audio.
    azure_speech_api_keys: Annotated[list[SecretStr], NoDecode] = []
    # How long a request may wait for a rate-limited key when every key of an endpoint rests
    # (llm/keys.py); 0 fails over to the next endpoint at once, as the app should.
    model_key_wait_s: float = 0.0
    model_key_pace_s: float = 0.0  # evals only: seconds between requests to one endpoint
    # Put each tier's `trial` endpoints ahead of its chain (ADR 0004: Jev behind a flag).
    model_trials: bool = False
    # Lets intimate turns use non-ZDR endpoints; honored only in local and test.
    allow_non_zdr_intimate: bool = False
    # Lets any turn use endpoints that train on or show humans what they get (free tiers);
    # honored only in local and test. Evals turn it on for their synthetic data; real users'
    # words never reach such an endpoint (Gemini's free tier terms forbid personal data).
    allow_training_endpoints: bool = False

    # Uploaded files, sealed with each user's key (ADR 0025); staging moves them to S3.
    blob_dir: Path = Path.home() / ".local" / "share" / "pa-sakha" / "blobs"
    blob_bucket: str | None = None  # an S3 bucket instead; required in staging and production

    # Tracing (ADR 0020): OTLP/HTTP base URL, for example https://logfire-eu.pydantic.dev, and
    # headers as "Authorization=<write token>". Unset means no export.
    otlp_endpoint: str | None = None
    otlp_headers: SecretStr | None = None
    service_name: str = "pa-sakha-api"

    @field_validator(
        "kms_old_key_ids",
        "gemini_api_keys",
        "groq_api_keys",
        "mistral_api_keys",
        "cerebras_api_keys",
        "nvidia_api_keys",
        "gemini_paid_api_keys",
        "eval_groq_api_keys",
        "azure_speech_api_keys",
        "deepseek_api_keys",
        mode="before",
    )
    @classmethod
    def _split_keys(cls, value: object) -> object:
        if isinstance(value, str):
            return [k.strip() for k in value.split(",") if k.strip()]
        return value

    @model_validator(mode="after")
    def _auth_mode_fits_environment(self) -> Self:
        if self.auth_mode == "dev" and self.environment not in ("local", "test"):
            raise ValueError(f"PA_SAKHA_AUTH_MODE=dev is not allowed in {self.environment}")
        if self.auth_mode == "dev" and self.public:
            raise ValueError("PA_SAKHA_AUTH_MODE=dev is not allowed when PA_SAKHA_PUBLIC is set")
        if self.cookie_secret is None and self.environment not in ("local", "test"):
            raise ValueError(f"PA_SAKHA_COOKIE_SECRET is required in {self.environment}")
        # A key made per process would sign every web session out at each restart.
        if self.cookie_secret is None and self.public:
            raise ValueError("PA_SAKHA_COOKIE_SECRET is required when PA_SAKHA_PUBLIC is set")
        if self.auth_mode == "workos" and (not self.workos_api_key or not self.workos_client_id):
            raise ValueError("PA_SAKHA_AUTH_MODE=workos needs WORKOS_API_KEY and WORKOS_CLIENT_ID")
        return self


def caps_on(settings: Settings) -> bool:
    """Whether the daily budgets refuse work at their caps (`Settings.budget_caps`)."""
    if settings.budget_caps is not None:
        return settings.budget_caps
    return settings.environment in ("staging", "production")


def refuse_eval_routes(settings: Settings) -> None:
    """The API and the pilot serve people: they never start with a flag that lets a turn reach
    an endpoint that trains on it or keeps an intimate turn (only synthetic evals set them)."""
    for flag in ("allow_training_endpoints", "allow_non_zdr_intimate"):
        if getattr(settings, flag):
            raise SystemExit(f"PA_SAKHA_{flag.upper()} is for synthetic evals; this serves people")
