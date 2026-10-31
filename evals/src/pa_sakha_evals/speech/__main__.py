"""`python -m pa_sakha_evals.speech sheet|stt|tts` (see evals/README.md).

`stt` and `tts` call paid vendor APIs with your recordings or text; set the account-level
data-use opt-outs listed in the README first.
"""

import argparse
import asyncio
from pathlib import Path

import httpx2
from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

from pa_sakha_core.settings import Settings
from pa_sakha_evals.speech.bench import (
    SttEngine,
    TtsEngine,
    find_clips,
    run_stt,
    run_tts,
    save_stt,
    stt_report,
)
from pa_sakha_evals.speech.engines import (
    AzureTts,
    DeepgramStt,
    ElevenLabsStt,
    ElevenLabsTts,
    GeminiStt,
    GeminiTts,
    GroqWhisperStt,
    SarvamStt,
)
from pa_sakha_evals.speech.prompts import reading_sheet

STT = (
    "groq-whisper",
    "groq-whisper-turbo",
    "deepgram",
    "elevenlabs",
    "sarvam",
    "sarvam-codemix",
    "gemini",
)
TTS = ("gemini", "azure", "elevenlabs")


class SpeechSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="PA_SAKHA_SPEECH_", env_file=".env", extra="ignore"
    )

    deepgram_api_key: SecretStr | None = None
    elevenlabs_api_key: SecretStr | None = None
    elevenlabs_voice_id: str | None = None
    sarvam_api_key: SecretStr | None = None
    azure_speech_key: SecretStr | None = None
    azure_speech_region: str | None = None


def _need(value: SecretStr | str | None, variable: str) -> str:
    if value is None:
        raise SystemExit(f"{variable} is not set")
    return value.get_secret_value() if isinstance(value, SecretStr) else value


def stt_engines(names: list[str], client: httpx2.AsyncClient) -> list[SttEngine]:
    s, gemini = SpeechSettings(), Settings().gemini_api_key
    built: list[SttEngine] = []
    for name in names:
        match name:
            case "deepgram":
                key = _need(s.deepgram_api_key, "PA_SAKHA_SPEECH_DEEPGRAM_API_KEY")
                built.append(DeepgramStt(client, key))
            case "elevenlabs":
                key = _need(s.elevenlabs_api_key, "PA_SAKHA_SPEECH_ELEVENLABS_API_KEY")
                built.append(ElevenLabsStt(client, key))
            case "sarvam" | "sarvam-codemix":
                key = _need(s.sarvam_api_key, "PA_SAKHA_SPEECH_SARVAM_API_KEY")
                mode = "codemix" if name.endswith("codemix") else "transcribe"
                built.append(SarvamStt(client, key, mode))
            case "gemini":
                built.append(GeminiStt(client, _need(gemini, "PA_SAKHA_GEMINI_API_KEY")))
            case "groq-whisper" | "groq-whisper-turbo":
                keys = Settings().eval_groq_api_keys
                if not keys:
                    raise SystemExit("PA_SAKHA_EVAL_GROQ_API_KEYS is not set")
                model = "whisper-large-v3" + ("-turbo" if name.endswith("turbo") else "")
                built.append(GroqWhisperStt(client, keys[0].get_secret_value(), model))
            case _:
                raise SystemExit(f"unknown STT engine {name}; choose from {', '.join(STT)}")
    return built


def tts_engines(names: list[str], client: httpx2.AsyncClient) -> list[TtsEngine]:
    s, gemini = SpeechSettings(), Settings().gemini_api_key
    built: list[TtsEngine] = []
    for name in names:
        match name:
            case "gemini":
                built.append(GeminiTts(client, _need(gemini, "PA_SAKHA_GEMINI_API_KEY")))
            case "azure":
                key = _need(s.azure_speech_key, "PA_SAKHA_SPEECH_AZURE_SPEECH_KEY")
                region = _need(s.azure_speech_region, "PA_SAKHA_SPEECH_AZURE_SPEECH_REGION")
                built.append(AzureTts(client, key, region))
            case "elevenlabs":
                key = _need(s.elevenlabs_api_key, "PA_SAKHA_SPEECH_ELEVENLABS_API_KEY")
                voice = _need(s.elevenlabs_voice_id, "PA_SAKHA_SPEECH_ELEVENLABS_VOICE_ID")
                built.append(ElevenLabsTts(client, key, voice))
            case _:
                raise SystemExit(f"unknown TTS engine {name}; choose from {', '.join(TTS)}")
    return built


async def stt(clips: Path, names: list[str], out: Path) -> None:
    found = find_clips(clips)
    if not found:
        raise SystemExit(f"no clips named like ne01.wav in {clips}")
    async with httpx2.AsyncClient(timeout=120) as client:
        results = await run_stt(stt_engines(names, client), found)
    save_stt(results, out)
    print("\n".join(stt_report(results)))
    print(f"transcripts: {out}")


async def tts(out: Path, names: list[str]) -> None:
    async with httpx2.AsyncClient(timeout=120) as client:
        written = await run_tts(tts_engines(names, client), out)
    print(f"wrote {len(written)} files and {out / 'listening-sheet.csv'}")


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m pa_sakha_evals.speech")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("sheet", help="print the reading sheet to record from")
    s = commands.add_parser("stt", help="transcribe your clips with each engine and score them")
    s.add_argument("--clips", type=Path, default=Path("recordings/speech"))
    s.add_argument("--engines", default=",".join(STT))
    s.add_argument("--out", type=Path, default=Path("recordings/stt-results.jsonl"))
    t = commands.add_parser("tts", help="synthesize the prompts with each engine to rate by ear")
    t.add_argument("--engines", default=",".join(TTS))
    t.add_argument("--out", type=Path, default=Path("recordings/tts"))
    args = parser.parse_args()
    match args.command:
        case "sheet":
            print(reading_sheet(), end="")
        case "stt":
            asyncio.run(stt(args.clips, args.engines.split(","), args.out))
        case _:
            asyncio.run(tts(args.out, args.engines.split(",")))


if __name__ == "__main__":
    main()
