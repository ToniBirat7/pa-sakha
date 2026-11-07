from decimal import Decimal
from pathlib import Path

import pytest
from genai_prices import Usage, calc_price
from pydantic import ValidationError
from pydantic_ai.usage import RequestUsage

from pa_sakha_core.llm.registry import TIERS, Registry, cost, load_registry

REGISTRY = load_registry()
# genai-prices has wrong DeepSeek data (docs/research/10 section 2); we price it ourselves.
NOT_IN_GENAI_PRICES = {"deepseek_flash"}


def test_shipped_registry_covers_every_tier_with_known_endpoints() -> None:
    assert set(REGISTRY.tiers) == set(TIERS)
    for tier in REGISTRY.tiers.values():
        assert all(name in REGISTRY.endpoints for name in tier.chain)


def test_deepseek_is_not_routed_until_the_founder_decides() -> None:
    routed = {name for tier in REGISTRY.tiers.values() for name in tier.chain}
    assert "deepseek_flash" not in routed


def test_cost_bills_cache_reads_and_writes_apart_from_fresh_input() -> None:
    usage = RequestUsage(input_tokens=10_000, cache_read_tokens=8_000, output_tokens=300)
    assert cost(REGISTRY.endpoints["sonnet5"].price, usage) == Decimal("0.0086")


@pytest.mark.parametrize("name", sorted(set(REGISTRY.endpoints) - NOT_IN_GENAI_PRICES))
def test_registry_prices_match_genai_prices(name: str) -> None:
    """Price drift alarm: our table and pydantic's price data should agree."""
    endpoint = REGISTRY.endpoints[name]
    usage = Usage(input_tokens=100_000, output_tokens=100_000)  # below long-context thresholds
    theirs = calc_price(usage, model_ref=endpoint.model, provider_id=endpoint.provider)
    ours = cost(endpoint.price, RequestUsage(input_tokens=100_000, output_tokens=100_000))
    assert Decimal(str(theirs.total_price)) == ours


@pytest.mark.parametrize(
    ("reported", "expected"),
    [
        ("claude-sonnet-5", "sonnet5"),
        ("claude-sonnet-5-20260901", "sonnet5"),
        ("gpt-6-luna", "luna"),
        ("gpt-6-luna-mini", None),
        ("claude-sonnet-5-preview", None),
        ("unknown-model", None),
    ],
)
def test_reported_model_names_map_only_to_exact_or_dated_ids(
    reported: str, expected: str | None
) -> None:
    found = REGISTRY.endpoint_for_model(reported)
    assert (found[0] if found else None) == expected


def _raw(**changes: object) -> dict[str, object]:
    raw = REGISTRY.model_dump(mode="json")
    raw.update(changes)
    return raw


def test_invalid_registries_are_rejected(tmp_path: Path) -> None:
    tiers = dict(REGISTRY.model_dump(mode="json")["tiers"])
    missing_tier = {k: v for k, v in tiers.items() if k != "batch"}
    unknown_endpoint = {**tiers, "fast": {"chain": ["nope"]}}
    for bad in (
        _raw(tiers=missing_tier),
        _raw(tiers=unknown_endpoint),
        _raw(budgets={"free": {"soft_usd": "2", "hard_usd": "1"}}),
    ):
        with pytest.raises(ValidationError):
            Registry.model_validate(bad)
    negative = REGISTRY.model_dump(mode="json")
    negative["endpoints"]["luna"]["price"]["input"] = "-1"
    with pytest.raises(ValidationError):
        Registry.model_validate(negative)
    path = tmp_path / "models.toml"
    path.write_text("version = 1\n[budgets]\n[endpoints]\n[tiers]\n")
    with pytest.raises(ValidationError, match="tiers missing"):
        load_registry(path)


def test_an_uncapped_registry_meters_everything_and_refuses_nothing() -> None:
    """The beta refuses no one at a cap (the founder, 2026-11-07: "Voice is used up for today"
    after an hour of testing); the budgets still exist, beyond reach."""
    from pa_sakha_core.llm.runtime import Spent, budget_state
    from pa_sakha_core.settings import Settings, caps_on

    registry = load_registry(Path("packages/core-py/src/pa_sakha_core/llm/models.free.toml"))
    free = registry.budgets["free"]
    heavy = Spent(usd=Decimal("5"), tokens=5_000_000)
    assert budget_state(heavy, free) == "hard"
    loose = registry.uncapped()
    assert set(loose.budgets) == set(registry.budgets) and loose.version == registry.version
    assert all(budget_state(heavy, b) == "ok" for b in loose.budgets.values())
    settings = Settings(_env_file=None)  # pyright: ignore[reportCallIssue]
    assert not caps_on(settings)  # local
    assert caps_on(settings.model_copy(update={"environment": "production"}))
    assert caps_on(settings.model_copy(update={"budget_caps": True}))
    assert not caps_on(
        settings.model_copy(update={"environment": "production", "budget_caps": False})
    )
