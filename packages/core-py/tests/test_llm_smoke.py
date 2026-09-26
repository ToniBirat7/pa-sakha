import pytest

from pa_sakha_core.llm import smoke


async def test_smoke_reports_every_tier_down_without_keys(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    for provider in ("ANTHROPIC", "OPENAI", "GEMINI", "DEEPSEEK"):
        monkeypatch.delenv(f"PA_SAKHA_{provider}_API_KEY", raising=False)
    monkeypatch.chdir("/")  # no .env file with real keys
    assert await smoke.main() == 1
    out = capsys.readouterr().out
    assert "MissingApiKeyError" in out
    assert out.count("TIER DOWN") == 5
