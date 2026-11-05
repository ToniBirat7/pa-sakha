import asyncio
import io
import time
import wave
from dataclasses import replace
from decimal import Decimal

import httpx2
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from pa_sakha_core import speech
from pa_sakha_core.db.accounts import create_account
from pa_sakha_core.db.keyring import Keyring
from pa_sakha_core.db.models import ModelCall
from pa_sakha_core.db.session import user_session
from pa_sakha_core.llm.registry import load_registry
from pa_sakha_core.llm.runtime import MeteredCall
from pa_sakha_core.settings import Settings
from pa_sakha_core.speech import (
    PRIMER,
    Heard,
    NoListenerError,
    NotHeardError,
    create_transcriber,
    listen,
    listeners,
)

REGISTRY = load_registry()
CALL = MeteredCall(
    tier="stt",
    endpoint="gemini",
    model="m",
    input_tokens=0,
    cache_read_tokens=0,
    cache_write_tokens=0,
    output_tokens=0,
    cost_usd=Decimal(0),
    fallback=False,
    zdr=False,
)


def settings(*keys: str) -> Settings:
    return Settings(_env_file=None, environment="test", groq_api_keys=list(keys))  # pyright: ignore[reportCallIssue]


def client(answers: list[httpx2.Response], seen: list[httpx2.Request]) -> httpx2.AsyncClient:
    def handle(request: httpx2.Request) -> httpx2.Response:
        seen.append(request)
        return answers.pop(0)

    return httpx2.AsyncClient(transport=httpx2.MockTransport(handle))


def ok(text: str = " Bholi Sita lai phone garnu chha ", seconds: float = 4.0) -> httpx2.Response:
    return httpx2.Response(200, json={"text": text, "language": "nepali", "duration": seconds})


async def test_a_busy_key_hands_the_clip_to_the_next() -> None:
    seen: list[httpx2.Request] = []
    http = client([httpx2.Response(429), ok()], seen)
    transcribe = create_transcriber(REGISTRY, settings("k1", "k2"), http)
    heard = await transcribe(b"clip", "audio/webm")
    assert heard.text == "Bholi Sita lai phone garnu chha"
    assert [r.headers["authorization"] for r in seen] == ["Bearer k1", "Bearer k2"]
    assert seen[0].url.path == "/openai/v1/audio/transcriptions"
    assert b'name="model"\r\n\r\nwhisper-large-v3\r\n' in seen[1].content
    # Primed with fixed words in each way of writing, never anything the person said.
    assert PRIMER.encode() in seen[1].content
    assert (heard.call.tier, heard.call.endpoint, heard.call.fallback) == ("stt", "whisper", False)


async def test_when_large_fails_turbo_hears_it() -> None:
    seen: list[httpx2.Request] = []
    http = client([httpx2.Response(503), ok()], seen)
    heard = await create_transcriber(REGISTRY, settings("k1"), http)(b"clip", "audio/mp4")
    assert b"whisper-large-v3-turbo" in seen[1].content
    assert (heard.call.endpoint, heard.call.fallback) == ("whisper_turbo", True)
    assert b'filename="said.m4a"' in seen[1].content


async def test_a_refused_clip_is_not_tried_again() -> None:
    seen: list[httpx2.Request] = []
    http = client([httpx2.Response(400)], seen)
    with pytest.raises(ValueError):
        await create_transcriber(REGISTRY, settings("k1", "k2"), http)(b"clip", "audio/webm")
    assert len(seen) == 1


async def test_no_answer_anywhere_is_not_heard() -> None:
    seen: list[httpx2.Request] = []
    http = client([httpx2.Response(500)] * 4, seen)
    with pytest.raises(NotHeardError):
        await create_transcriber(REGISTRY, settings("k1", "k2"), http)(b"clip", "audio/webm")
    assert len(seen) == 4


async def test_only_a_listener_that_keeps_nothing_hears_a_person() -> None:
    kept = REGISTRY.model_copy(
        update={
            "listeners": {
                name: listener.model_copy(update={"zdr": False})
                for name, listener in REGISTRY.listeners.items()
            }
        }
    )
    assert listeners(kept, settings("k1")) == []
    with pytest.raises(NoListenerError):
        await create_transcriber(kept, settings("k1"), client([], []))(b"clip", "audio/webm")
    assert listeners(REGISTRY, settings()) == []  # no key, no microphone


def test_a_short_clip_is_billed_as_ten_seconds() -> None:
    paid = load_registry().listeners["whisper"]
    assert paid.cost(3) == paid.cost(10) == Decimal("0.111") * 10 / 3600
    assert paid.cost(60) == Decimal("0.111") * 60 / 3600


def gemini_settings(gemini: list[str], groq: list[str] = []) -> Settings:  # noqa: B006
    return Settings(_env_file=None, environment="test", gemini_api_keys=gemini, groq_api_keys=groq)  # pyright: ignore[reportCallIssue]


def gemini_ok(text: str) -> httpx2.Response:
    return httpx2.Response(
        200,
        json={
            "candidates": [{"content": {"parts": [{"text": text}]}}],
            "usageMetadata": {"promptTokenCount": 120, "candidatesTokenCount": 14},
        },
    )


async def test_gemini_hears_first_and_a_busy_key_hands_on() -> None:
    seen: list[httpx2.Request] = []
    http = client([httpx2.Response(503), gemini_ok(" भोलि Sita lai call ")], seen)
    heard = await create_transcriber(REGISTRY, gemini_settings(["g1", "g2"], ["k1"]), http)(
        b"clip", "audio/aac"
    )
    assert heard.text == "भोलि Sita lai call"
    assert seen[0].url.path == "/v1beta/models/gemini-3.1-flash-lite:generateContent"
    assert {r.headers["x-goog-api-key"] for r in seen} == {"g1", "g2"}
    body = seen[1].read().decode()
    # The clip goes as inline audio with its own type, and the instruction is fixed text.
    assert '"mimeType":"audio/aac"' in body.replace(" ", "")
    assert PRIMER in body
    assert (heard.call.endpoint, heard.call.fallback) == ("gemini", False)


async def test_a_transcription_model_s_words_are_heard() -> None:
    """3.5 Transcribe answers with `audioTranscription` parts and no text (report 50)."""
    said = {"audioTranscription": {"text": " Bholi Sita lai call "}}
    answer = httpx2.Response(
        200, json={"candidates": [{"content": {"parts": [said]}}], "usageMetadata": {}}
    )
    http = client([answer], [])
    heard = await create_transcriber(REGISTRY, gemini_settings(["g1"]), http)(b"clip", "audio/aac")
    assert heard.text == "Bholi Sita lai call"


async def test_when_every_gemini_try_is_busy_whisper_hears_it() -> None:
    seen: list[httpx2.Request] = []
    answers = [httpx2.Response(429)] * 4 + [ok()]
    keys = [f"g{i}" for i in range(6)]
    heard = await create_transcriber(
        REGISTRY, gemini_settings(keys, ["k1"]), client(answers, seen)
    )(b"clip", "audio/webm")
    # A few keys, not all of them, before the next listener: the person is waiting.
    assert len(seen) == 5
    assert (heard.call.endpoint, heard.call.fallback) == ("whisper", True)


def test_a_listener_that_trains_hears_only_with_a_recorded_decision() -> None:
    gemini = REGISTRY.listeners["gemini"]
    assert gemini.trains and gemini.allowed_by == "A-92"
    names = [n for n, _, _ in listeners(REGISTRY, gemini_settings(["g1"], ["k1"]))]
    assert names == ["gemini", "whisper", "whisper_turbo"]
    stripped = REGISTRY.model_copy(
        update={"listeners": {"gemini": gemini.model_copy(update={"allowed_by": None})}}
    )
    assert listeners(stripped, gemini_settings(["g1"])) == []


async def test_a_400_from_gemini_hands_the_clip_to_whisper() -> None:
    # Google answers 400 for a bad or disabled key too, so it is not taken as the clip refused.
    seen: list[httpx2.Request] = []
    http = client([httpx2.Response(400), ok()], seen)
    heard = await create_transcriber(REGISTRY, gemini_settings(["g1", "g2"], ["k1"]), http)(
        b"clip", "audio/webm"
    )
    assert len(seen) == 2
    assert (heard.call.endpoint, heard.call.fallback) == ("whisper", True)


async def test_a_type_gemini_names_otherwise_goes_under_its_name() -> None:
    seen: list[httpx2.Request] = []
    http = client([gemini_ok("Hello")], seen)
    await create_transcriber(REGISTRY, gemini_settings(["g1"]), http)(b"clip", "audio/x-m4a")
    assert '"mimeType":"audio/m4a"' in seen[0].read().decode().replace(" ", "")


def timed(
    answers: dict[str, tuple[float, httpx2.Response]], seen: list[str], ended: list[str]
) -> httpx2.AsyncClient:
    """A client where each listener's host answers after its own delay."""

    async def handle(request: httpx2.Request) -> httpx2.Response:
        host = "gemini" if "googleapis" in request.url.host else "whisper"
        seen.append(host)
        delay, response = answers[host]
        await asyncio.sleep(delay)
        ended.append(host)
        return response

    return httpx2.AsyncClient(transport=httpx2.MockTransport(handle))


@pytest.fixture
def quick_hedge(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(speech, "HEDGE_S", 0.05)


@pytest.mark.usefixtures("quick_hedge")
async def test_a_slow_gemini_is_overtaken_by_whisper() -> None:
    seen: list[str] = []
    ended: list[str] = []
    http = timed({"gemini": (5.0, gemini_ok("late")), "whisper": (0.01, ok())}, seen, ended)
    started = time.monotonic()
    heard = await create_transcriber(REGISTRY, gemini_settings(["g1"], ["k1"]), http)(
        b"clip", "audio/webm"
    )
    assert time.monotonic() - started < 1.0
    assert heard.text == "Bholi Sita lai phone garnu chha"
    assert (heard.call.endpoint, heard.call.fallback) == ("whisper", True)
    assert seen == ["gemini", "whisper"]
    assert ended == ["whisper"]  # Gemini's request was given up, not waited for
    # It was spent all the same: metered at the clip's 4 s Whisper heard, as Gemini counts it.
    assert [(c.endpoint, c.input_tokens, c.cost_usd) for c in heard.unused] == [
        ("gemini", 128, Decimal(0))
    ]


@pytest.mark.usefixtures("quick_hedge")
async def test_a_quick_gemini_asks_nobody_else() -> None:
    seen: list[str] = []
    http = timed({"gemini": (0.0, gemini_ok("Hello")), "whisper": (0.0, ok())}, seen, [])
    heard = await create_transcriber(REGISTRY, gemini_settings(["g1"], ["k1"]), http)(
        b"clip", "audio/webm"
    )
    assert (heard.text, heard.call.endpoint, heard.unused) == ("Hello", "gemini", ())
    assert seen == ["gemini"]


@pytest.mark.usefixtures("quick_hedge")
async def test_a_slow_gemini_that_still_comes_first_is_taken() -> None:
    seen: list[str] = []
    ended: list[str] = []
    http = timed({"gemini": (0.1, gemini_ok("भोलि")), "whisper": (5.0, ok())}, seen, ended)
    heard = await create_transcriber(REGISTRY, gemini_settings(["g1"], ["k1"]), http)(
        b"clip", "audio/webm"
    )
    assert (heard.text, heard.call.endpoint, heard.call.fallback) == ("भोलि", "gemini", False)
    assert seen == ["gemini", "whisper"]
    assert ended == ["gemini"]
    # Whisper, given up, bills its minimum when the clip's length is not known.
    minimum = REGISTRY.listeners["whisper"].cost(0).quantize(Decimal("0.00000001"))
    assert [(c.endpoint, c.cost_usd) for c in heard.unused] == [("whisper", minimum)]
    assert minimum > 0


@pytest.mark.usefixtures("quick_hedge")
async def test_a_refusal_from_the_second_ends_the_wait_for_the_first() -> None:
    http = timed(
        {"gemini": (5.0, gemini_ok("late")), "whisper": (0.0, httpx2.Response(413))}, [], []
    )
    started = time.monotonic()
    with pytest.raises(ValueError):
        await create_transcriber(REGISTRY, gemini_settings(["g1"], ["k1"]), http)(
            b"clip", "audio/webm"
        )
    assert time.monotonic() - started < 1.0


@pytest.mark.usefixtures("quick_hedge")
async def test_when_both_answer_at_once_the_first_listeners_words_win_and_both_are_metered() -> (
    None
):
    both = asyncio.Event()
    lead = Heard("from gemini", None, 0.0, CALL)
    other = Heard("from whisper", "nepali", 4.0, replace(CALL, endpoint="whisper"))

    async def answer(heard: Heard) -> Heard:
        await both.wait()
        return heard

    async def later() -> None:
        await asyncio.sleep(0.1)
        both.set()

    opened = asyncio.ensure_future(later())
    heard = await speech._hedged(answer(lead), answer(other))  # pyright: ignore[reportPrivateUsage]
    await opened
    assert heard is not None
    assert heard.text == "from gemini"
    assert heard.unused == (other.call,)


@pytest.mark.usefixtures("quick_hedge")
async def test_a_first_listener_that_fails_slowly_still_leaves_the_rest() -> None:
    seen: list[str] = []
    answers = {"gemini": (0.1, httpx2.Response(500)), "whisper": (0.3, ok())}
    heard = await create_transcriber(REGISTRY, gemini_settings(["g1"], ["k1"]), timed(
        answers, seen, []
    ))(b"clip", "audio/webm")  # fmt: skip
    assert heard.call.endpoint == "whisper"


@pytest.mark.usefixtures("quick_hedge")
async def test_a_first_listener_that_keeps_missing_rests_and_is_asked_again_after(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    seen: list[str] = []
    http = timed({"gemini": (5.0, gemini_ok("late")), "whisper": (0.0, ok())}, seen, [])
    transcribe = create_transcriber(REGISTRY, gemini_settings(["g1"], ["k1"]), http)
    for _ in range(speech.MISSES_TO_REST):
        await transcribe(b"clip", "audio/webm")
    assert seen.count("gemini") == speech.MISSES_TO_REST
    seen.clear()
    started = time.monotonic()
    heard = await transcribe(b"clip", "audio/webm")
    # Resting, Gemini is not asked and the clip waits out no hedge.
    assert time.monotonic() - started < speech.HEDGE_S
    assert (seen, heard.call.endpoint, heard.call.fallback) == (["whisper"], "whisper", True)
    seen.clear()
    later = time.monotonic() + speech.REST_S + 1

    class Clock:
        perf_counter = staticmethod(time.perf_counter)

        @staticmethod
        def monotonic() -> float:
            return later

    monkeypatch.setattr(speech, "time", Clock)
    await transcribe(b"clip", "audio/webm")
    assert seen[0] == "gemini"


async def test_a_key_google_refuses_for_itself_is_not_asked_again(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(speech, "_refused", {})
    monkeypatch.setattr(speech, "_turn", {})
    seen: list[httpx2.Request] = []
    http = client([httpx2.Response(403), gemini_ok("Hello"), gemini_ok("Again")], seen)
    transcribe = create_transcriber(REGISTRY, gemini_settings(["dead", "live"]), http)
    assert (await transcribe(b"clip", "audio/webm")).text == "Hello"
    assert (await transcribe(b"clip", "audio/webm")).text == "Again"
    assert [r.headers["x-goog-api-key"] for r in seen] == ["dead", "live", "live"]


def silence(seconds: float) -> bytes:
    out = io.BytesIO()
    with wave.open(out, "wb") as clip:
        clip.setnchannels(1)
        clip.setsampwidth(2)
        clip.setframerate(16_000)
        clip.writeframes(b"\0\0" * int(16_000 * seconds))
    return out.getvalue()


@pytest.mark.usefixtures("quick_hedge")
async def test_a_hearing_given_up_meters_what_it_had_sent() -> None:
    # A peek overtaken by more words: both listeners were out, and both heard two seconds.
    http = timed({"gemini": (5.0, gemini_ok("late")), "whisper": (5.0, ok())}, [], [])
    cut: list[MeteredCall] = []
    token = speech.CUT_OFF.set(cut)
    try:
        transcribe = create_transcriber(REGISTRY, gemini_settings(["g1"], ["k1"]), http)
        hearing = asyncio.ensure_future(transcribe(silence(2.0), "audio/wav"))
        await asyncio.sleep(0.3)
        hearing.cancel()
        with pytest.raises(asyncio.CancelledError):
            await hearing
    finally:
        speech.CUT_OFF.reset(token)
    whisper = REGISTRY.listeners["whisper"].cost(2.0).quantize(Decimal("0.00000001"))
    assert sorted((c.endpoint, c.input_tokens, c.cost_usd) for c in cut) == [
        ("gemini", 64, Decimal(0)),
        ("whisper", 0, whisper),
    ]


async def test_listen_records_a_cancelled_hearings_spend(
    sessions: async_sessionmaker[AsyncSession], keyring: Keyring
) -> None:
    user = await create_account(sessions, keyring)
    out = asyncio.Event()

    async def transcribe(_audio: bytes, _kind: str) -> Heard:
        cut = speech.CUT_OFF.get()
        assert cut is not None
        cut.append(replace(CALL, input_tokens=64))
        out.set()
        await asyncio.sleep(60)
        raise AssertionError("not given up")

    hearing = asyncio.ensure_future(listen(sessions, REGISTRY, transcribe, user, b"", "audio/wav"))
    await out.wait()
    hearing.cancel()
    with pytest.raises(asyncio.CancelledError):
        await hearing
    async with user_session(sessions, user) as session:
        rows = list(await session.scalars(select(ModelCall).where(ModelCall.user_id == user)))
    assert [(r.tier, r.endpoint, r.input_tokens) for r in rows] == [("stt", "gemini", 64)]
