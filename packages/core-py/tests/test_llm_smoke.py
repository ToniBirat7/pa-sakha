import pytest

from pa_sakha_core.llm import smoke
from pa_sakha_core.llm.registry import TIERS


async def test_smoke_reports_every_tier_down_without_keys(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    for provider in ("ANTHROPIC", "OPENAI", "GEMINI", "DEEPSEEK"):
        monkeypatch.delenv(f"PA_SAKHA_{provider}_API_KEY", raising=False)
    monkeypatch.chdir("/")  # no .env file with real keys
    assert await smoke.main() == 1
    out = capsys.readouterr().out
    assert "MissingApiKeyError" in out
    assert out.count("TIER DOWN") == len(TIERS)


async def test_smoke_for_one_provider_lists_its_endpoints_and_never_fails(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    from pa_sakha_core.llm import registry

    free = registry.__file__.replace("registry.py", "models.free.toml")
    monkeypatch.setenv("PA_SAKHA_MODEL_REGISTRY", free)
    monkeypatch.delenv("PA_SAKHA_NVIDIA_API_KEYS", raising=False)
    monkeypatch.chdir("/")
    assert await smoke.main("nvidia") == 0  # none in a chain, so no tier is judged
    out = capsys.readouterr().out
    assert "nvidia_gpt_oss_20b" in out and "PA_SAKHA_NVIDIA_API_KEYS" in out
    assert "TIER DOWN" not in out and "flash_lite" not in out
