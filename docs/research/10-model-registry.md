# 10 - Model registry and router design (issue #16)

Research date: 2026-09-26.
Every external fact carries its source link; "checked 2026-09-26" applies to every link in this report unless another date is given.
Pydantic AI facts come from the `pydantic-ai-slim` 2.51.0 wheel source (read with grep, cited as file paths inside the wheel) and the docs at pydantic.dev.
Items I could not verify from a primary source are marked "(unverified)".
Inputs: [ADR 0004](../adr/0004-model-strategy.md), [04 sections 1, 3, 7](04-llm-and-agent-stack.md), [07 section 4.5](07-privacy-legal-safety.md), `tools/cost-model/cost_model.py`, and IdeaBin's `models.py`, `settings.py` and `models_smoke.py` (read with `gh api`).

## 0. TL;DR

- Use Pydantic AI's own building blocks: provider-prefixed model strings, `FallbackModel` per tier, `RunUsage` for tokens, `output_type` for the Decider, `TestModel`/`FunctionModel` for tests.
- Keep our own price table in a TOML registry as the source of truth for cost and budgets, and use `genai-prices` only as a drift alarm; its bundled and live DeepSeek data is wrong for V4.1 Flash today.
- Count spend in Postgres (an append-only `model_calls` ledger plus a `user_daily_spend` counter, both under RLS), not in memory.
- Sensitivity routing fails closed: an intimate turn only goes to endpoints flagged `zdr = true`, and today no endpoint qualifies because no ZDR contract is signed.
- No price changed since report 04 (2026-09-25), but two corrections apply: DeepSeek's API name is `deepseek-flash` and its price doubles in peak hours that overlap the Nepal working day.

## 1. Pydantic AI APIs (version 2.51.0)

### 1.1 Version, date, licence

- `pydantic-ai-slim` 2.51.0 was uploaded 2026-09-25 23:32 UTC; the licence is MIT; it needs Python 3.10 or later ([PyPI JSON](https://pypi.org/pypi/pydantic-ai-slim/json)).
- Our `exclude-newer = "1 day"` gate hides 2.51.0 until about 2026-09-26 23:32 UTC, so `uv lock` today resolves 2.50.0 (uploaded 2026-09-25 05:03 UTC, same source); pin `pydantic-ai-slim[anthropic,openai,google]>=2.50`.
- 2.51.0 requires `genai-prices>=0.1.9`, `httpx2>=2.7` and `opentelemetry-api>=1.28.0`; the extras pull `anthropic>=1.8.0` (MIT), `openai>=3.19.0` (Apache-2.0) and `google-genai>=2.25.0` (Apache-2.0), all allowed by [ADR 0014](../adr/0014-dependency-license-policy.md) ([wheel METADATA](https://pypi.org/project/pydantic-ai-slim/2.51.0/), [anthropic](https://pypi.org/pypi/anthropic/json), [openai](https://pypi.org/pypi/openai/json), [google-genai](https://pypi.org/pypi/google-genai/json)).

### 1.2 Model strings and provider classes

Source: `pydantic_ai/models/__init__.py` (`infer_model`) and `pydantic_ai/providers/__init__.py` in the 2.51.0 wheel, and [models overview](https://pydantic.dev/docs/ai/models/overview/).

| Provider | Model string | Class | Provider class |
|---|---|---|---|
| Anthropic API | `anthropic:claude-sonnet-5` | `AnthropicModel` | `AnthropicProvider(api_key=...)` |
| OpenAI | `openai:gpt-6-luna` (Responses API); `openai-chat:` for Chat Completions | `OpenAIResponsesModel` / `OpenAIChatModel` | `OpenAIProvider(api_key=...)` |
| Gemini Developer API | `google:gemini-3.8-flash` | `GoogleModel` | `GoogleProvider(api_key=...)` |
| Vertex AI (Gemini) | `google-cloud:gemini-3.8-flash` | `GoogleModel` | `GoogleCloudProvider(...)` (ADC or Express Mode key) |
| DeepSeek | `deepseek:deepseek-flash` | `OpenAIChatModel` | `DeepSeekProvider` |
| TypeSafe Jev | `typesafe:jev-latest` | `TypeSafeModel` (a `DecisionModel`) | `TypeSafeProvider` |

- The old `google-gla:` and `google-vertex:` prefixes are gone from `infer_model`; IdeaBin already uses `GoogleModel(name, provider=GoogleProvider(api_key=...))`, which is the pattern to copy.
- `KnownModelName` lists `deepseek:deepseek-v4-flash` but not `deepseek-flash`; any string with a known prefix is still accepted.
- `response.provider_name` is `anthropic`, `openai`, `google`, `google-cloud`, `deepseek` or `typesafe` (the `name` property of each provider class).

### 1.3 FallbackModel

Source: `pydantic_ai/models/fallback.py`, `pydantic_ai/exceptions.py`, `pydantic_ai/models/anthropic.py` in the 2.51.0 wheel; [API docs](https://pydantic.dev/docs/ai/api/models/fallback/).
- Signature: `FallbackModel(default_model, *fallback_models, fallback_on=(ModelAPIError,))`; models are tried in order, and when all fail it raises `FallbackExceptionGroup`.
- `ModelAPIError` covers `ModelHTTPError` (any 4xx or 5xx, with `status_code`, `body`, `headers`) and SDK connection errors, which the Anthropic and OpenAI models map to `ModelAPIError`.
- `DecisionHandOff` (Jev's `UnfillableRoute` and `UnsureRoute`) subclasses `ModelAPIError`, so a Jev-then-LLM chain hands off by default.
- `ContentFilterError` and `UsageLimitExceeded` are not `ModelAPIError`, so a refusal or a budget stop never silently moves to another vendor.
- `fallback_on` also accepts exception types, a sync or async `Callable[[Exception], bool]`, a response handler typed `Callable[[ModelResponse], bool]`, or a list mixing them.
- Recommendation: fall back on `ModelAPIError` except `ModelHTTPError` with status 400 or 422, which signal our bug and would fail on every model.

### 1.4 Usage and cost per run

Source: `pydantic_ai/usage.py`, `pydantic_ai/_genai_prices.py`, `pydantic_ai/_agent_graph.py` in the 2.51.0 wheel; [usage API](https://pydantic.dev/docs/ai/api/usage/).
- `result.usage` is a property in 2.x (not a method) and returns `RunUsage` with `requests`, `tool_calls`, `input_tokens`, `cache_write_tokens`, `cache_read_tokens`, `output_tokens`, audio counters, `details` and `cost`; each response carries a `RequestUsage` with the same token fields.
- `input_tokens` includes cache reads and cache writes on every provider; Anthropic's raw counts are normalized to this convention, so uncached input is `input - cache_read - cache_write`.
- `usage.cost` is a best-effort `Decimal` in USD computed with `genai-prices`, or `None` when the model is unknown; `ModelResponse.cost()` returns the full `PriceCalculation` and raises instead.
- `UsageLimits(cost_limit=Decimal(...), request_limit=50, per_request_input_tokens_limit=...)` stops a run when `usage.cost` passes the limit.
- `after_model_request` hooks run before `fill_response_cost`, and that function never overwrites a cost that is already set, so a hook can set `response.usage.cost` from our registry and `cost_limit` then enforces our prices.
- The wheel contains no wrapper for provider Batch APIs (grep for `batches` finds none), so the batch tier runs synchronously until we add one.

### 1.5 Structured output for a typed Decider

Source: `pydantic_ai/models/decision.py` in the 2.51.0 wheel; [output docs](https://pydantic.dev/docs/ai/output/), [decision models](https://pydantic.dev/docs/ai/models/decision/).
- `Agent(model, output_type=TurnRoute)` returns a validated `TurnRoute` in `result.output`.
- The same `output_type` also runs on a `DecisionModel` such as Jev: a `bool` field is a yes/no, a `Literal` or `Enum` of strings is a pick-one, and the field description is the question.
- `DecisionModelSettings(decision_boolean_threshold=0.9)` raises the bar for a `True`; confidences land in `ModelResponse.provider_details`, so one `TurnRoute` schema serves GPT-6 Luna today and Jev later.

### 1.6 Test doubles

Source: `pydantic_ai/models/test.py`, `function.py`, `__init__.py` in the 2.51.0 wheel; [testing docs](https://pydantic.dev/docs/ai/testing/).
- `TestModel(custom_output_args=..., custom_output_text=..., call_tools='all')` answers without network and fills structured output from the schema.
- `FunctionModel(fn, model_name=...)` runs our function; a `ModelResponse` it returns with explicit `usage=RequestUsage(...)` keeps that usage, otherwise usage is estimated.
- `pydantic_ai.models.ALLOW_MODEL_REQUESTS = False` makes real models raise `RuntimeError` before any request; `override_allow_model_requests(False)` is the scoped form; `agent.override(model=...)` swaps the model in a test.

### 1.7 Instrumentation

Source: `pydantic_ai/models/instrumented.py`, `_instrumentation.py`, `agent/__init__.py` in the 2.51.0 wheel; [Logfire docs](https://pydantic.dev/docs/ai/logfire/).
- `InstrumentationSettings(include_content=True, include_binary_content=True, version=5)` controls the OpenTelemetry GenAI spans; `Agent.instrument_all(settings)` applies it to every agent.
- `include_content=False` drops prompts, completions, tool arguments and tool results from spans; we need that because turns are intimate ([ADR 0009](../adr/0009-security-privacy-baseline.md)).
- Model request spans carry `gen_ai.*` token attributes and `operation.cost` (the genai-prices cost, computed before our hook), and `FallbackModel` records which model answered.

## 2. Cost calculation: genai-prices vs our own table

- `genai-prices` exists, is MIT, and 0.1.9 was uploaded 2026-09-25 03:47 UTC ([PyPI JSON](https://pypi.org/pypi/genai-prices/json)).
- The repo is active: the last push was 2026-09-25 18:09 UTC and commits land daily, for example Bedrock GPT-6 prices on 2026-09-23 ([GitHub API](https://api.github.com/repos/pydantic/genai-prices/commits)).
- API: `calc_price(Usage(input_tokens=..., cache_read_tokens=..., output_tokens=...), "claude-sonnet-5", provider_id="anthropic")` returns `total_price` as a `Decimal`; it models date and time-of-day price rules (source: `genai_prices/__init__.py` in the 0.1.9 wheel).
- Checked against the official pages below, 0.1.9 matches Claude Sonnet 5, Opus 5.5, Haiku 4.5, GPT-6 Luna and Sol, Gemini 3.8 Flash (including the 2027-01-01 rise) and Gemini 3.1 Flash-Lite.
- It is wrong for DeepSeek: it has no `deepseek-flash`, and `deepseek-v4-flash` still carries V4 prices ($0.22 in, $0.66 out after 2026-08-17), in both the bundled data and the live `data.json` ([live data](https://raw.githubusercontent.com/pydantic/genai-prices/refs/heads/main/prices/new_data/v2/data.json)).

Recommendation: our registry is authoritative, and genai-prices is a test-time drift alarm.
- The registry already has to hold fallbacks, ZDR flags and retention, so prices belong next to them in one reviewed diff.
- Budgets need prices that do not change under a running process; `pydantic_ai.prices.update_in_background()` would fetch from GitHub at runtime, which is a network and supply-chain dependency in production.
- Our real prices will diverge from list (the 1.1x `inference_geo: "us"` multiplier, 10% regional uplift at OpenAI, negotiated discounts), and genai-prices cannot know them.
- The cost is one monthly edit, already required by the project rules; a unit test that compares the registry with the bundled genai-prices data flags drift for free.

## 3. Current ids and prices for the default tiers

USD per million tokens, from official pages, checked 2026-09-26.

| Tier use | Model | API id | Input | Cache read | Cache write | Output | Context | Source |
|---|---|---|---|---|---|---|---|---|
| decider, fast | GPT-6 Luna | `gpt-6-luna` | 0.10 | 0.01 | 0.125 | 0.50 | 1,050,000 | [pricing](https://developers.openai.com/api/docs/pricing), [model](https://developers.openai.com/api/docs/models/gpt-6-luna) |
| agent | Claude Sonnet 5 | `claude-sonnet-5` | 2.00 | 0.20 | 2.50 (5m), 4.00 (1h) | 10.00 | 1M | [pricing](https://platform.claude.com/docs/en/about-claude/pricing), [models](https://platform.claude.com/docs/en/about-claude/models/overview) |
| deep | Claude Opus 5.5 | `claude-opus-5-5` | 4.00 | 0.20 | 5.00 (5m), 8.00 (1h) | 20.00 | 1M | same |
| batch, fast fallback | Gemini 3.8 Flash | `gemini-3.8-flash` | 0.75 | 0.075 | storage 0.50 per MTok-hour | 3.75 | 1M (genai-prices data) | [pricing](https://ai.google.dev/gemini-api/docs/pricing) |
| frugal fast | DeepSeek V4.1 Flash | `deepseek-flash` | 0.15 off-peak, 0.30 peak | 0.003 / 0.006 | none listed | 0.60 / 1.20 | 1M | [pricing](https://api-docs.deepseek.com/quick_start/pricing) |
| fallbacks | GPT-6 Sol / Claude Haiku 4.5 / Gemini 3.1 Flash-Lite | `gpt-6-sol` / `claude-haiku-4-5-20251001` / `gemini-3.1-flash-lite` | 2.00 / 1.00 / 0.25 | 0.20 / 0.10 / 0.025 | 2.50 / 1.25 / none | 10.00 / 5.00 / 1.50 | 1,050,000 / 200K / 1M | pages above |

- GPT-6 prompts over 272K input tokens cost 2x input and cache and 1.5x output for the whole request ([model page](https://developers.openai.com/api/docs/models/gpt-6-luna)); cap requests below that with `per_request_input_tokens_limit`.
- Gemini 3.8 Flash doubles on 2027-01-01 to $1.50 / $0.15 / $7.50 ([pricing](https://ai.google.dev/gemini-api/docs/pricing)).
- Claude Haiku 4.5 retires "not sooner than October 15, 2026"; Sonnet 5 not sooner than 2027-06-30; Opus 5.5 not sooner than 2027-09-22 ([models](https://platform.claude.com/docs/en/about-claude/models/overview)).
- Batch is 50% off at Anthropic, OpenAI and Google ([Anthropic](https://platform.claude.com/docs/en/about-claude/pricing), [OpenAI](https://developers.openai.com/api/docs/pricing), [Google](https://ai.google.dev/gemini-api/docs/pricing)).
- Jev is $0.042 per million input tokens with free output ([TypeSafe blog, 2026-09-25](https://typesafe.ai/blog/introducing-system-one-models-and-jev)); genai-prices lists `jev-1.13.0` at the same input price.

Changes since 2026-09-25:
- No list price changed for Anthropic, OpenAI or Google.
- Correction, not a change: DeepSeek renamed the model to `deepseek-flash` on 2026-09-10, and `deepseek-v4-flash` now only aliases to it ([change log](https://api-docs.deepseek.com/updates)).
- Correction: DeepSeek's $0.15 / $0.60 used in report 04 and `cost_model.py` is the off-peak price; peak (01:00-04:00 and 06:00-10:00 UTC, weekdays) is double ([pricing](https://api-docs.deepseek.com/quick_start/pricing)), and those windows are 06:45-09:45 and 11:45-15:45 Nepal time, so the registry prices DeepSeek at peak.

Changes since 2026-10-14 (checked 2026-10-20):
- `deepseek-flash` is served by DeepSeek-V4.1-Flash-1017 since 2026-10-17; "the API calling method and pricing remain unchanged" and the new model has shorter outputs ([change log](https://api-docs.deepseek.com/updates/)).
  The prices in the table and the registry hold: $0.30 in, $0.006 cache hit, $1.20 out at peak, half off-peak, 1M context, 384K maximum output, JSON output, tool calls and vision ([pricing](https://api-docs.deepseek.com/quick_start/pricing/)).
- Thinking is the default mode; the router already turns it off for DeepSeek, since a thinking request refuses a forced tool call, so the new model costs no hidden reasoning tokens here.
- `deepseek-v4-pro` (DeepSeek-V4-Pro-0813) costs $1.32 in, $0.044 cache hit, $3.96 out at peak, 4.4 times Flash on input and 3.3 times on output, with no vision ([pricing](https://api-docs.deepseek.com/quick_start/pricing/)); not added, since DeepSeek is an eval overflow route only (A-82) and Flash answers those calls.
- DeepSeek now sells web Search and Fetch APIs at $0.75 per 1,000 successful requests each, billed per request, not per token ([Search and Fetch guide](https://api-docs.deepseek.com/guides/search/)).
  Not used: a person's search words or link would reach a provider that stores data in the PRC and may train on it ([privacy policy](https://cdn.deepseek.com/policies/en-US/deepseek-privacy-policy.html)), and a link a person gives is fetched only by `pa_sakha_core.links.fetch`, which tells no third party the address.

### 3.1 Zero data retention by provider

| Provider | ZDR offer and how to get it | Limits |
|---|---|---|
| Anthropic API | Per organization, through the sales team; "Anthropic does not store customer prompts or responses at rest after the API response is returned" ([retention](https://platform.claude.com/docs/en/manage-claude/api-and-data-retention)) | Messages API and prompt caching are eligible; Batch API is not (29-day retention); Fable 5.x and Mythos 5.x need 30-day retention; flagged content kept up to 2 years; Sonnet 5 and Opus 5.5 are not Covered Models |
| OpenAI | ZDR or Modified Abuse Monitoring need prior approval from sales; the default keeps abuse logs up to 30 days ([your data](https://developers.openai.com/api/docs/guides/your-data)) | `/v1/responses` and `/v1/chat/completions` are eligible "with limitations", and `store` is forced false; `/v1/batches`, `/v1/files` and `/v1/conversations` are not |
| Google Gemini API | Paid tier content is not used to improve products, but prompts are logged "for a limited period" for abuse detection; guaranteed ZDR means Vertex AI ([Gemini ZDR](https://ai.google.dev/gemini-api/docs/zdr)). Correction (2026-09-26): the period is "fifty-five (55) days" for prompts, context and responses ([usage policies](https://ai.google.dev/gemini-api/docs/usage-policies)); the registry recorded 30 and now records 55 | Avoid Search grounding (30 days, cannot be disabled), explicit caching and the Files API; on Vertex, disable caching and request an abuse-logging exception ([07 section 4.5](07-privacy-legal-safety.md), Vertex page not re-fetched today) |
| DeepSeek API | None: data is stored and processed in the PRC and may train models unless the user opts out ([privacy policy](https://cdn.deepseek.com/policies/en-US/deepseek-privacy-policy.html)) | Use only for non-intimate work, or self-host the open weights (hosting terms unverified) |
| TypeSafe Jev | Retention terms not found (unverified) | Treat as `zdr = false` |

## 4. Registry design

- Format: TOML, read by the standard-library `tomllib` and validated by Pydantic, so there is no new dependency, comments are allowed, and dates are native; YAML needs a parser dependency and JSON has no comments.
- IdeaBin keeps routes in `pydantic-settings` with env overrides, which works for one provider; pa-sakha also needs prices, ZDR flags and fallbacks per endpoint, so only the file path is an env setting (`PA_SAKHA_MODEL_REGISTRY`).
- Budget counting: Postgres, because API workers run as several processes and restart, and the ledger is also the cost analytics source; an in-memory counter is lost on restart and wrong with more than one worker.
- Enforcement: before a turn, read today's spend; at the soft cap, downgrade `agent` and `deep` to `fast`; at the hard cap, stop; pass `UsageLimits(cost_limit=remaining)` so one tool loop cannot overshoot.
- Parallel turns can overshoot by at most one run's `cost_limit`; the day is the UTC day in M0, and the user's local day can follow once profiles store a time zone.
- Sensitivity: the router filters the tier's chain to `zdr = true` endpoints for intimate turns and raises `NoZdrRoute` when none is left; `local` and `test` environments may set `allow_non_zdr_intimate`.
- The classifier that marks a turn intimate also reads the turn, so it must run on deterministic rules plus a ZDR decider endpoint, never on a non-ZDR model.
- A crisis turn with no ZDR route still gets the static crisis protocol, which needs no model.
- Founder action: request Anthropic and OpenAI ZDR before launch; until then, intimate turns fail closed in staging and production.

## 5. Testing and smoke

- Unit tests run with `ALLOW_MODEL_REQUESTS = False` in an autouse fixture, and the router takes a `build: Callable[[Endpoint], Model]` seam so tests inject `TestModel` or `FunctionModel`.
- Failover test: a `FunctionModel` that raises `ModelHTTPError(503, ...)`, then a `TestModel`; assert the answer and the metered endpoint come from the second.
- Smoke: `python -m pa_sakha_core.llm.smoke` sends "Reply with the single word: ok" to every endpoint with `UsageLimits(request_limit=1)` and prints status, latency, tokens, registry cost, genai-prices cost, ZDR flag and price age; the decider tier also returns a `TurnRoute`.
- It keeps IdeaBin's shape (one line per route, every failure reported, exit on a missing key), exits non-zero if any tier has no working endpoint, and a `-m live` pytest wraps it.

## 6. Recommended design

Files, all in `packages/core-py/src/pa_sakha_core/llm/`:
- `models.toml` (the registry), `registry.py` (types, loader, `cost()`), `router.py` (`Router.model(tier, intimate=...)`, `build_model()`), `metering.py` (a `Hooks` capability: price, ledger, span attributes), `budget.py` (`remaining()`, `record()`), `decider.py` (`Decider` protocol plus the LLM implementation), `smoke.py`, plus an Alembic migration for `model_calls` and `user_daily_spend` and tests in `packages/core-py/tests/llm/`.

```toml
version = 1  # bump on every change; evals must pass for the new version before merge

[budgets]  # USD per user per UTC day; placeholders until the cost model sets them
free = { soft_usd = "0.10", hard_usd = "0.20" }
paid = { soft_usd = "1.00", hard_usd = "2.00" }

[endpoints.luna]
provider = "openai"
model = "gpt-6-luna"
price = { input = "0.10", cache_read = "0.01", cache_write = "0.125", output = "0.50" }
context_window = 1_050_000
max_input_tokens = 272_000  # long-context price above this
zdr = false                 # true only once our org's ZDR is confirmed
retention_days = 30
checked = 2026-09-26
source = "https://developers.openai.com/api/docs/pricing"
# endpoints.sonnet5, opus55, gemini_flash, flash_lite, haiku45, gpt6_sol, deepseek_flash: same shape

[tiers]
decider = { chain = ["luna", "flash_lite"] }  # prepend "jev" behind a flag once it passes evals
fast = { chain = ["luna", "gemini_flash", "haiku45"] }
agent = { chain = ["sonnet5", "gpt6_sol"] }
deep = { chain = ["opus55", "sonnet5"] }
batch = { chain = ["gemini_flash", "luna"] }
```

```python
type Tier = Literal["decider", "fast", "agent", "deep", "batch"]
type ProviderName = Literal["anthropic", "openai", "google", "google-cloud", "deepseek", "typesafe"]
class Price(BaseModel, frozen=True):  # USD per million tokens
    input: Decimal
    output: Decimal
    cache_read: Decimal = Decimal(0)
    cache_write: Decimal = Decimal(0)
class Endpoint(BaseModel, frozen=True):
    provider: ProviderName
    model: str
    price: Price
    context_window: int
    max_input_tokens: int | None = None
    zdr: bool
    retention_days: int
    checked: date
    source: HttpUrl
class TierConfig(BaseModel, frozen=True):
    chain: list[str] = Field(min_length=1)
class Budget(BaseModel, frozen=True):
    soft_usd: Decimal
    hard_usd: Decimal
class Registry(BaseModel, frozen=True):
    version: int
    budgets: dict[str, Budget]
    endpoints: dict[str, Endpoint]
    tiers: dict[Tier, TierConfig]  # validator: all five tiers present, every chain entry is a known endpoint
def cost(price: Price, usage: RequestUsage) -> Decimal:
    uncached = usage.input_tokens - usage.cache_read_tokens - usage.cache_write_tokens
    return (uncached * price.input + usage.cache_read_tokens * price.cache_read
            + usage.cache_write_tokens * price.cache_write + usage.output_tokens * price.output) / 1_000_000
class TurnRoute(BaseModel):  # the Decider's first question; runs unchanged on an LLM or on Jev
    """Pick the cheapest tier that can answer this turn well."""
    tier: Literal["fast", "agent", "deep"] = Field(description="Which tier should answer this turn?")
```

- `metering.py` looks up the endpoint by `(response.provider_name, response.model_name)`, sets `response.usage.cost`, adds `pa_sakha.tier`, `pa_sakha.endpoint`, `pa_sakha.cost_usd` and `pa_sakha.registry_version` to the current span, and writes the ledger row in the run's `user_session`.
- An unknown model keeps the genai-prices cost and logs a warning, so a missing registry row never makes a call free.
- Every agent is built through one factory that attaches the meter and calls `Agent.instrument_all(InstrumentationSettings(include_content=False))`.

```sql
CREATE TABLE model_calls (          -- no content, so nothing to seal
  id uuid PRIMARY KEY,              -- app-generated UUIDv7
  user_id uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  at timestamptz NOT NULL DEFAULT now(),
  tier text NOT NULL, endpoint text NOT NULL, model text NOT NULL, input_tokens integer NOT NULL,
  cache_read_tokens integer NOT NULL, cache_write_tokens integer NOT NULL, output_tokens integer NOT NULL,
  cost_usd numeric(12, 8) NOT NULL, registry_version integer NOT NULL, fallback boolean NOT NULL, zdr boolean NOT NULL
);
CREATE TABLE user_daily_spend (
  user_id uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE, day date NOT NULL,
  cost_usd numeric(12, 8) NOT NULL DEFAULT 0, PRIMARY KEY (user_id, day)
);
-- Same migration, per ADR 0017: ENABLE and FORCE row level security on both tables,
-- a policy on user_id = current_setting('app.user_id')::uuid, and grants to pa_sakha_app.
-- record(): insert the ledger row, then in the same transaction INSERT INTO user_daily_spend ...
--   ON CONFLICT (user_id, day) DO UPDATE SET cost_usd = user_daily_spend.cost_usd + EXCLUDED.cost_usd;
```

Tests (`packages/core-py/tests/llm/`):
- `test_registry.py`: the shipped file loads; unknown chain entry, missing tier and negative price fail; 10,000 input tokens (8,000 cache reads) plus 300 output on Sonnet 5 cost exactly `Decimal("0.0086")`, which genai-prices 0.1.9 also returns.
- `test_price_drift.py`: every endpoint that genai-prices knows matches its bundled price, with DeepSeek on a named allowlist.
- `test_router.py`: 503 falls back and 400 does not; an intimate turn gets only ZDR endpoints; no ZDR endpoint in production raises `NoZdrRoute`; `local` with the flag passes.
- `test_budget.py` (Postgres): spend accumulates across calls; the soft cap downgrades `agent` to `fast`; the hard cap stops the turn; `cost_limit` stops a `FunctionModel` tool loop; user A cannot read user B's rows.
- `test_decider.py`: `TestModel(custom_output_args={...})` yields a typed `TurnRoute`; with Jev off, the chain has no `typesafe` endpoint.
- `test_smoke.py` (`-m live`): runs the smoke command and asserts every tier has a working endpoint.
