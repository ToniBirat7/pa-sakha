"""Run STT engines over recorded clips and TTS engines over the prompts; report by style.

Recordings are the founder's own voice: they stay outside the repository (the default folder
is `recordings/`, which git ignores) and are sent only to the engines named on the command line.
"""

import csv
import json
import re
import statistics
import time
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Protocol

from pa_sakha_evals.speech.prompts import BY_ID, PROMPTS, Prompt, Style
from pa_sakha_evals.speech.score import error_rates

LANGUAGE: dict[Style, str] = {"ne": "ne", "ne_mix": "ne", "en": "en", "hi": "hi"}
MIME = {".wav": "audio/wav", ".mp3": "audio/mpeg", ".m4a": "audio/mp4", ".ogg": "audio/ogg",
        ".flac": "audio/flac", ".webm": "audio/webm"}  # fmt: skip
_CLIP_NAME = re.compile(r"(?P<id>[a-z]{2}\d{2})(?:-(?P<tag>[a-z0-9]+))?")


class SttEngine(Protocol):
    name: str

    async def transcribe(self, audio: bytes, mime: str, language: str) -> str: ...


class TtsEngine(Protocol):
    name: str

    async def synthesize(self, text: str, language: str) -> tuple[bytes, str]:
        """Audio bytes and a file extension such as ".mp3" or ".wav"."""
        ...


@dataclass(frozen=True)
class Clip:
    path: Path
    prompt: Prompt
    tag: str  # "" for a quiet take, else the suffix, for example "noisy"

    @property
    def mime(self) -> str:
        return MIME[self.path.suffix.lower()]


@dataclass(frozen=True)
class SttResult:
    engine: str
    clip: str
    style: Style
    tag: str
    text: str
    cer: float | None
    wer: float | None
    seconds: float
    error: str | None = None


def find_clips(folder: Path) -> list[Clip]:
    if not folder.exists():
        return []
    clips: list[Clip] = []
    for path in sorted(folder.iterdir()):
        match = _CLIP_NAME.fullmatch(path.stem)
        if match and path.suffix.lower() in MIME and match["id"] in BY_ID:
            clips.append(Clip(path, BY_ID[match["id"]], match["tag"] or ""))
    return clips


async def run_stt(engines: Sequence[SttEngine], clips: Sequence[Clip]) -> list[SttResult]:
    results: list[SttResult] = []
    for engine in engines:
        for clip in clips:
            audio = clip.path.read_bytes()
            started = time.perf_counter()
            try:
                text = await engine.transcribe(audio, clip.mime, LANGUAGE[clip.prompt.style])
            except Exception as exc:  # one failing engine or clip must not stop the run
                results.append(
                    SttResult(engine.name, clip.path.name, clip.prompt.style, clip.tag, "",
                              None, None, time.perf_counter() - started, type(exc).__name__)
                )  # fmt: skip
                continue
            seconds = time.perf_counter() - started
            errors = error_rates(clip.prompt.refs, text)
            results.append(
                SttResult(engine.name, clip.path.name, clip.prompt.style, clip.tag, text,
                          errors.cer, errors.wer, seconds)
            )  # fmt: skip
    return results


def stt_report(results: Sequence[SttResult]) -> list[str]:
    """Mean CER and WER, median latency and failures per engine and style (tags pooled)."""
    groups: dict[tuple[str, str], list[SttResult]] = defaultdict(list)
    for r in results:
        groups[(r.engine, r.style)].append(r)
    lines = [
        f"{'engine':<14} {'style':<7} {'clips':>5} {'CER':>7} {'WER':>7} {'p50 s':>6} {'failed':>6}"
    ]
    for (engine, style), rows in sorted(groups.items()):
        scored = [r for r in rows if r.cer is not None]
        cer = statistics.fmean(r.cer for r in scored if r.cer is not None) if scored else None
        wer = statistics.fmean(r.wer for r in scored if r.wer is not None) if scored else None
        p50 = statistics.median(r.seconds for r in rows)
        lines.append(
            f"{engine:<14} {style:<7} {len(rows):>5} {_pct(cer):>7} {_pct(wer):>7} "
            f"{p50:>6.2f} {len(rows) - len(scored):>6}"
        )
    return lines


def _pct(value: float | None) -> str:
    return "-" if value is None else f"{value:.1%}"


def save_stt(results: Sequence[SttResult], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(asdict(r), ensure_ascii=False) + "\n" for r in results))


async def run_tts(
    engines: Sequence[TtsEngine], out: Path, prompts: Sequence[Prompt] = PROMPTS
) -> list[Path]:
    """Synthesize every prompt with every engine and write a listening sheet to rate by ear."""
    written: list[Path] = []
    rows: list[dict[str, str]] = []
    for engine in engines:
        folder = out / engine.name
        folder.mkdir(parents=True, exist_ok=True)
        for prompt in prompts:
            try:
                audio, ext = await engine.synthesize(prompt.text, LANGUAGE[prompt.style])
            except Exception as exc:
                rows.append({"engine": engine.name, "id": prompt.id, "text": prompt.text,
                             "file": "", "error": type(exc).__name__})  # fmt: skip
                continue
            path = folder / f"{prompt.id}{ext}"
            path.write_bytes(audio)
            written.append(path)
            rows.append({"engine": engine.name, "id": prompt.id, "text": prompt.text,
                         "file": str(path.relative_to(out)), "error": ""})  # fmt: skip
    with (out / "listening-sheet.csv").open("w", newline="") as sheet:
        # Rate blind if you can: shuffle rows and hide the engine column while listening.
        fields = ["engine", "id", "text", "file", "error", "naturalness_1_to_5",
                  "mispronounced_words", "same_voice_across_languages"]  # fmt: skip
        writer = csv.DictWriter(sheet, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)
    return written
