import csv
from pathlib import Path

import pytest

from pa_sakha_evals.speech.bench import find_clips, run_stt, run_tts, save_stt, stt_report
from pa_sakha_evals.speech.prompts import BY_ID, PROMPTS, reading_sheet
from pa_sakha_evals.speech.score import error_rates, normalize


def test_normalize_folds_what_does_not_change_meaning() -> None:
    assert normalize("भोलि ७ बजे।") == normalize("भोलि 7 बजे")
    assert normalize("फ़ोन") == normalize("फोन")  # nukta
    assert normalize("माँ") == normalize("मां")  # chandrabindu vs anusvara
    assert normalize("Client, MEETING!") == "client meeting"


def test_perfect_and_empty_transcripts() -> None:
    refs = BY_ID["ne02"].refs
    assert error_rates(refs, refs[0]).cer == 0.0
    assert error_rates(refs, "").cer == 1.0


def test_scoring_picks_the_closest_reference_script() -> None:
    refs = BY_ID["mx02"].refs
    romanised = error_rates(refs, "aaja gym jaana man chhaina tara jaanai parchha")
    assert romanised.cer == 0.0 and romanised.reference == refs[1]
    assert error_rates(refs, "आज gym जान मन छैन तर जानै पर्छ").cer == 0.0


def test_one_wrong_word_counts_once() -> None:
    errors = error_rates(
        ("what are my top three priorities for today",), "what are my top tree priorities for today"
    )
    assert errors.wer == pytest.approx(1 / 8)
    assert 0 < errors.cer < 0.05


def test_prompts_are_unique_and_the_sheet_lists_them() -> None:
    assert len(BY_ID) == len(PROMPTS)
    sheet = reading_sheet()
    assert all(f"`{p.id}`" in sheet for p in PROMPTS)


class EchoStt:
    """Returns the reference for known clips; fails on one to exercise error handling."""

    name = "echo"

    async def transcribe(self, audio: bytes, mime: str, language: str) -> str:
        if audio == b"boom":
            raise ConnectionError("down")
        return BY_ID[audio.decode()].text


async def test_stt_run_scores_clips_and_survives_failures(tmp_path: Path) -> None:
    (tmp_path / "ne01.wav").write_bytes(b"ne01")
    (tmp_path / "mx02-noisy.wav").write_bytes(b"mx02")
    (tmp_path / "en01.wav").write_bytes(b"boom")
    (tmp_path / "zz99.wav").write_bytes(b"unknown prompt")
    (tmp_path / "notes.txt").write_text("ignored")
    assert find_clips(tmp_path / "does-not-exist") == []
    clips = find_clips(tmp_path)
    assert sorted(c.path.name for c in clips) == ["en01.wav", "mx02-noisy.wav", "ne01.wav"]
    results = await run_stt([EchoStt()], clips)
    save_stt(results, tmp_path / "sub" / "out.jsonl")
    assert (tmp_path / "sub" / "out.jsonl").exists()
    by_clip = {r.clip: r for r in results}
    assert by_clip["ne01.wav"].cer == 0.0
    assert by_clip["mx02-noisy.wav"].tag == "noisy"
    assert by_clip["en01.wav"].error == "ConnectionError" and by_clip["en01.wav"].cer is None
    report = "\n".join(stt_report(results))
    assert "echo" in report and "ne_mix" in report


class ToneTts:
    name = "tone"

    async def synthesize(self, text: str, language: str) -> tuple[bytes, str]:
        if language == "hi":
            raise TimeoutError
        return text.encode(), ".wav"


async def test_tts_run_writes_audio_and_a_listening_sheet(tmp_path: Path) -> None:
    written = await run_tts([ToneTts()], tmp_path, [BY_ID["ne01"], BY_ID["hi01"]])
    assert [p.name for p in written] == ["ne01.wav"]
    with (tmp_path / "listening-sheet.csv").open() as sheet:
        rows = list(csv.DictReader(sheet))
    assert [(r["id"], r["error"]) for r in rows] == [("ne01", ""), ("hi01", "TimeoutError")]
    assert "naturalness_1_to_5" in rows[0]
