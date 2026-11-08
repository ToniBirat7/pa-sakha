import time
from collections.abc import AsyncIterator
from decimal import Decimal
from pathlib import Path

import httpx2
import pytest
from api_harness import Api
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from pa_sakha_api.app import create_app
from pa_sakha_api.auth import PROVIDER
from pa_sakha_core import voice_tries
from pa_sakha_core.db.accounts import find_identity
from pa_sakha_core.db.keyring import Keyring
from pa_sakha_core.db.models import ModelCall, ProviderAttempt, SpeechTicket, VoiceTiming
from pa_sakha_core.db.session import user_session
from pa_sakha_core.documents import LocalBlobStore
from pa_sakha_core.llm.registry import load_registry
from pa_sakha_core.llm.runtime import MeteredCall, record_calls
from pa_sakha_core.questions import ask_tool
from pa_sakha_core.settings import Settings
from pa_sakha_core.speaking import NotSaidError, Said
from pa_sakha_core.speech import Heard, NotHeardError, attempted

KTM = "Asia/Kathmandu"
CLIP = b"\x1aE\xdf\xa3" + b"\x00" * 2000  # a webm header and silence; the fake never reads it


def heard(text: str, cost: str = "0.0003") -> Heard:
    return Heard(
        text=text,
        language="nepali",
        seconds=6.5,
        call=MeteredCall(
            tier="stt", endpoint="whisper", model="whisper-large-v3", input_tokens=0,
            cache_read_tokens=0, cache_write_tokens=0, output_tokens=0,
            cost_usd=Decimal(cost), fallback=False, zdr=True,
        ),
    )  # fmt: skip


def said(api: Api, text: str) -> list[tuple[bytes, str]]:
    """Puts a fake listener on the app that hears `text`; returns what it was given."""
    given: list[tuple[bytes, str]] = []

    async def transcribe(audio: bytes, kind: str) -> Heard:
        given.append((audio, kind))
        return heard(text)

    assert api.app is not None
    api.app.state.transcribe = transcribe
    return given


def capped(api: Api) -> None:
    """Outside staging and production the app refuses nothing (`settings.caps_on`); the cap
    tests put the free plan's caps back on the runtime."""
    assert api.app is not None
    api.app.state.runtime.registry = load_registry(api.app.state.settings.model_registry)


async def post(api: Api, headers: dict[str, str], kind: str = "audio/webm", clip: bytes = CLIP):
    return await api.client.post(
        "/v1/voice",
        headers=headers,
        files={"audio": ("said.webm", clip, kind)},
        data={"timezone": KTM},
    )


async def test_what_is_said_takes_the_turn_typed_words_take(
    api: Api, sessions: async_sessionmaker[AsyncSession]
) -> None:
    headers = await api.adult("user_speaker")
    given = said(api, "Bholi bihana Sita didi lai phone garnu chha")
    response = await post(api, headers, "audio/webm;codecs=opus")
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["transcript"] == "Bholi bihana Sita didi lai phone garnu chha"
    assert body["language"] == "nepali"
    # No model key in tests: the turn is held, as a typed one is.
    assert body["turn"]["held"]
    assert given == [(CLIP, "audio/webm")]
    messages = (await api.client.get("/v1/chat", headers=headers)).json()
    assert messages[0]["role"] == "user"
    assert messages[0]["text"] == "Bholi bihana Sita didi lai phone garnu chha"
    identity = await find_identity(sessions, PROVIDER, "user_speaker")
    assert identity is not None
    async with user_session(sessions, identity) as db:
        calls = (await db.scalars(select(ModelCall).where(ModelCall.tier == "stt"))).all()
    assert [(c.endpoint, c.cost_usd) for c in calls] == [("whisper", Decimal("0.0003"))]


async def test_a_clip_is_refused_before_it_is_heard(api: Api) -> None:
    headers = await api.adult("user_refused_clip")
    given = said(api, "anything")
    assert (await post(api, headers, "text/plain")).status_code == 415
    big = b"\x00" * (2 * 1024 * 1024 + 1)
    assert (await post(api, headers, clip=big)).status_code == 413
    bad_zone = await api.client.post(
        "/v1/voice",
        headers=headers,
        files={"audio": ("said.webm", CLIP, "audio/webm")},
        data={"timezone": "Nowhere/Land"},
    )
    assert bad_zone.status_code == 422
    assert given == []


async def test_silence_starts_no_turn(api: Api) -> None:
    headers = await api.adult("user_silent")
    said(api, "")
    assert (await post(api, headers)).status_code == 422
    assert (await api.client.get("/v1/chat", headers=headers)).json() == []


async def test_without_a_listener_the_microphone_says_so(api: Api) -> None:
    # The test settings carry no Groq key, so no listener that keeps nothing is set up.
    headers = await api.adult("user_no_listener")
    response = await post(api, headers)
    assert (response.status_code, response.json()["detail"]) == (503, "voice is not set up")


async def test_nothing_is_heard_past_the_daily_cap(
    api: Api, sessions: async_sessionmaker[AsyncSession]
) -> None:
    headers = await api.adult("user_capped")
    capped(api)
    given = said(api, "one more thing")
    identity = await find_identity(sessions, PROVIDER, "user_capped")
    assert identity is not None
    async with user_session(sessions, identity) as db:
        await record_calls(db, identity, [heard("x", "5").call], 1)
    assert (await post(api, headers)).status_code == 429
    assert given == []


async def test_words_alone_start_no_turn_and_are_metered(
    api: Api, sessions: async_sessionmaker[AsyncSession]
) -> None:
    # A spoken choice answers an open card: it must not also reach the model as a chat message.
    headers = await api.adult("user_chooser")
    given = said(api, "the second one")
    response = await api.client.post(
        "/v1/voice/words", headers=headers, files={"audio": ("said.ogg", CLIP, "audio/ogg")}
    )
    assert response.status_code == 200, response.text
    assert response.json() == {"transcript": "the second one", "language": "nepali", "choice": None}
    assert given == [(CLIP, "audio/ogg")]
    assert (await api.client.get("/v1/chat", headers=headers)).json() == []
    identity = await find_identity(sessions, PROVIDER, "user_chooser")
    assert identity is not None
    async with user_session(sessions, identity) as db:
        calls = (await db.scalars(select(ModelCall).where(ModelCall.tier == "stt"))).all()
    assert len(calls) == 1
    # With the open card's id, the words are matched to its option on the server (2.3).
    assert api.app is not None
    tool = ask_tool(sessions, api.app.state.keyring, identity)
    which = {"header": "Which", "question": "Which meeting?", "options": ["The dentist", "Prakash"]}
    await tool.run(tool.args.model_validate(which))
    (card,) = (await api.client.get("/v1/questions", headers=headers)).json()
    chosen = await api.client.post(
        "/v1/voice/words", headers=headers, data={"question_id": card["id"]},
        files={"audio": ("said.ogg", CLIP, "audio/ogg")},
    )  # fmt: skip
    assert chosen.json()["choice"] == "Prakash"
    said(api, "prakash ko")
    chosen = await api.client.post(
        "/v1/voice/words", headers=headers, data={"question_id": card["id"]},
        files={"audio": ("said.ogg", CLIP, "audio/ogg")},
    )  # fmt: skip
    assert chosen.json()["choice"] == "Prakash"
    said(api, "hmm")
    none = await api.client.post(
        "/v1/voice/words", headers=headers, data={"question_id": card["id"]},
        files={"audio": ("said.ogg", CLIP, "audio/ogg")},
    )  # fmt: skip
    assert none.json()["choice"] is None
    assert (await api.client.get("/v1/chat", headers=headers)).json() == []
    said(api, "")
    silent = await api.client.post(
        "/v1/voice/words", headers=headers, files={"audio": ("said.ogg", CLIP, "audio/ogg")}
    )
    assert silent.status_code == 422


def speaks(api: Api, cost: str = "0.0002") -> list[str]:
    """Puts a fake voice on the app; returns the sentences it was given."""
    given: list[str] = []

    async def speak(text: str) -> Said:
        given.append(text)
        return Said(
            audio=b"ID3 " + text.encode(),
            call=MeteredCall(
                tier="tts", endpoint="azure", model="en-IN-NeerjaNeural", input_tokens=0,
                cache_read_tokens=0, cache_write_tokens=0, output_tokens=0,
                cost_usd=Decimal(cost), fallback=False, zdr=True,
            ),
        )  # fmt: skip

    assert api.app is not None
    api.app.state.speak = speak
    return given


async def test_a_sentence_comes_back_said_and_metered(
    api: Api, sessions: async_sessionmaker[AsyncSession]
) -> None:
    headers = await api.adult("user_listener")
    given = speaks(api)
    response = await api.client.post(
        "/v1/voice/speech", headers=headers, json={"text": " Call Sita first.​ "}
    )
    assert response.status_code == 200, response.text
    assert response.headers["content-type"] == "audio/mpeg"
    assert response.headers["cache-control"] == "no-store"
    assert response.content == b"ID3 Call Sita first."
    assert given == ["Call Sita first."]  # invisible characters are not read out
    identity = await find_identity(sessions, PROVIDER, "user_listener")
    assert identity is not None
    async with user_session(sessions, identity) as db:
        calls = (await db.scalars(select(ModelCall).where(ModelCall.tier == "tts"))).all()
    assert [(c.endpoint, c.cost_usd) for c in calls] == [("azure", Decimal("0.0002"))]


async def test_only_a_sentence_is_said(api: Api) -> None:
    headers = await api.adult("user_long_reply")
    given = speaks(api)
    for text in ["", "​ ", "x" * 601]:
        response = await api.client.post("/v1/voice/speech", headers=headers, json={"text": text})
        assert response.status_code == 422, text
    assert given == []


async def test_without_a_voice_the_device_says_it(api: Api) -> None:
    # The test settings carry no Azure key, so no speaker that keeps nothing is set up.
    headers = await api.adult("user_no_voice")
    response = await api.client.post("/v1/voice/speech", headers=headers, json={"text": "Hi."})
    assert (response.status_code, response.json()["detail"]) == (503, "no voice is set up")


async def test_nothing_is_said_past_the_daily_cap(
    api: Api, sessions: async_sessionmaker[AsyncSession]
) -> None:
    headers = await api.adult("user_capped_voice")
    capped(api)
    given = speaks(api)
    identity = await find_identity(sessions, PROVIDER, "user_capped_voice")
    assert identity is not None
    async with user_session(sessions, identity) as db:
        await record_calls(db, identity, [heard("x", "5").call], 1)
    response = await api.client.post("/v1/voice/speech", headers=headers, json={"text": "Hi."})
    assert response.status_code == 429
    assert given == []


def streams(api: Api, *, starts: bool = True) -> list[str]:
    """Puts a fake streaming voice on the app: two pieces of PCM per sentence, or, with
    `starts` false, a voice that never starts. Returns the sentences it was given."""
    given: list[str] = []

    async def stream(text: str, calls: list[MeteredCall]) -> AsyncIterator[bytes]:
        given.append(text)
        if not starts:
            raise NotSaidError("no speaker answered")
        yield b"\x01\x00" * 960
        yield b"\x02\x00" * 960
        calls.append(
            MeteredCall(
                tier="tts", endpoint="gemini", model="gemini-3.8-flash-tts", input_tokens=0,
                cache_read_tokens=0, cache_write_tokens=0, output_tokens=0,
                cost_usd=Decimal(0), fallback=False, zdr=False,
            )
        )  # fmt: skip

    assert api.app is not None
    api.app.state.stream_speech = stream
    return given


async def test_a_sentence_is_streamed_once_by_its_ticket_and_metered(
    api: Api, sessions: async_sessionmaker[AsyncSession]
) -> None:
    headers = await api.adult("user_ticketed")
    given = streams(api)
    handed = await api.client.post(
        "/v1/voice/speech/stream", headers=headers, json={"text": " Call Sita first.​ "}
    )
    assert handed.status_code == 201, handed.text
    url = handed.json()["url"]
    assert url.startswith("/v1/voice/speech/stream/") and "Sita" not in url
    other = await api.adult("user_streamed_other")
    assert (await api.client.get(url, headers=other)).status_code == 404  # not theirs
    response = await api.client.get(url, headers=headers)
    assert response.status_code == 200, response.text
    assert response.headers["content-type"] == "audio/wav"
    assert response.headers["cache-control"] == "no-store"
    head, pcm = response.content[:44], response.content[44:]
    assert head[:4] == b"RIFF" and head[36:40] == b"data"
    assert int.from_bytes(head[40:44], "little") == 0xFFFFFFFF  # a length not known yet
    assert int.from_bytes(head[24:28], "little") == 24_000
    assert pcm == b"\x01\x00" * 960 + b"\x02\x00" * 960
    assert given == ["Call Sita first."]
    assert (await api.client.get(url, headers=headers)).status_code == 404  # once
    identity = await find_identity(sessions, PROVIDER, "user_ticketed")
    assert identity is not None
    async with user_session(sessions, identity) as db:
        calls = (await db.scalars(select(ModelCall).where(ModelCall.tier == "tts"))).all()
    assert [c.endpoint for c in calls] == ["gemini"]


async def test_a_sentence_taken_by_one_task_is_streamed_by_another(
    api: Api, sessions: async_sessionmaker[AsyncSession], keyring: Keyring, tmp_path: Path
) -> None:
    # Hardening backlog B3: tickets were one process's memory, so a second task answered 404.
    headers = await api.adult("user_streamed_elsewhere")
    url = (await api.client.post(
        "/v1/voice/speech/stream", headers=headers, json={"text": "Call Sita first."}
    )).json()["url"]  # fmt: skip
    identity = await find_identity(sessions, PROVIDER, "user_streamed_elsewhere")
    assert identity is not None
    async with user_session(sessions, identity) as db:
        (kept,) = (await db.scalars(select(SpeechTicket))).all()
    assert b"Sita" not in kept.content and url.rsplit("/", 1)[1] not in kept.code_hash
    settings = Settings(_env_file=None, environment="test")  # pyright: ignore[reportCallIssue]
    other = create_app(
        settings, sessions=sessions, keyring=keyring, provider=api.workos, run_workflows=False,
        blobs=LocalBlobStore(tmp_path),
    )  # fmt: skip
    async with (
        other.router.lifespan_context(other),
        httpx2.AsyncClient(transport=httpx2.ASGITransport(app=other), base_url="http://t") as c,
    ):
        given = streams(Api(c, api.workos, other))
        response = await c.get(url, headers=headers)
    assert response.status_code == 200, response.text
    assert given == ["Call Sita first."]
    async with user_session(sessions, identity) as db:
        assert (await db.scalars(select(SpeechTicket))).all() == []  # taken once, gone


async def test_a_stream_no_voice_starts_answers_503_and_a_capped_day_none(
    api: Api, sessions: async_sessionmaker[AsyncSession]
) -> None:
    headers = await api.adult("user_streamed_not")
    streams(api, starts=False)
    url = (await api.client.post(
        "/v1/voice/speech/stream", headers=headers, json={"text": "Hi."}
    )).json()["url"]  # fmt: skip
    response = await api.client.get(url, headers=headers)
    assert (response.status_code, response.json()["detail"]) == (503, "could not speak just now")
    # The sentence waits on under its ticket, so the player's retry gets a fresh try (report 48
    # D16); once a stream starts, the ticket is spent.
    streams(api)
    assert (await api.client.get(url, headers=headers)).status_code == 200
    assert (await api.client.get(url, headers=headers)).status_code == 404
    for text in ["", "\u200b ", "x" * 601]:
        refused = await api.client.post(
            "/v1/voice/speech/stream", headers=headers, json={"text": text}
        )
        assert refused.status_code == 422, text
    identity = await find_identity(sessions, PROVIDER, "user_streamed_not")
    assert identity is not None
    async with user_session(sessions, identity) as db:
        await record_calls(db, identity, [heard("x", "5").call], 1)
    capped(api)
    refused = await api.client.post(
        "/v1/voice/speech/stream", headers=headers, json={"text": "Hi."}
    )
    assert refused.status_code == 429


async def test_a_spoken_turns_timings_are_kept_with_no_one_in_them(
    api: Api, sessions: async_sessionmaker[AsyncSession]
) -> None:
    headers = await api.adult("user_timed")
    times = {"platform": "android", "heard_ms": 1800, "written_ms": 2600, "sounded_ms": 3900}
    response = await api.client.post("/v1/voice/timings", headers=headers, json=times)
    assert response.status_code == 204
    async with sessions() as db:
        kept = (await db.scalars(select(VoiceTiming))).all()
    assert [(t.platform, t.heard_ms, t.written_ms, t.sounded_ms, t.total_ms) for t in kept] == [
        ("android", 1800, 2600, 3900, None)
    ]
    # A clock that jumped, a platform it does not know, or no one signed in: nothing kept.
    for wrong in [{**times, "heard_ms": 200_000}, {**times, "platform": "ios"}]:
        response = await api.client.post("/v1/voice/timings", headers=headers, json=wrong)
        assert response.status_code == 422
    assert (await api.client.post("/v1/voice/timings", json=times)).status_code in (401, 403)


async def test_a_hearing_that_came_to_nothing_leaves_its_attempts_for_ops_health(
    api: Api, sessions: async_sessionmaker[AsyncSession]
) -> None:
    headers = await api.adult("user_unheard")

    async def transcribe(audio: bytes, kind: str) -> Heard:
        attempted("google:listen-test", "k1", 429, time.perf_counter())
        attempted("groq:listen-test", "k2", 0, time.perf_counter())
        raise NotHeardError("no listener answered")

    assert api.app is not None
    api.app.state.transcribe = transcribe
    response = await api.client.post(
        "/v1/voice/words", headers=headers, files={"audio": ("said.ogg", CLIP, "audio/ogg")}
    )
    assert response.status_code == 503
    async with sessions() as db:
        kept = (
            await db.scalars(
                select(ProviderAttempt).where(ProviderAttempt.endpoint.like("%:listen-test"))
            )
        ).all()
    assert sorted((a.endpoint, a.status) for a in kept) == [
        ("google:listen-test", 429),
        ("groq:listen-test", 0),
    ]


async def test_an_hours_voice_has_a_limit_while_the_beta_refuses_no_spend(
    api: Api, monkeypatch: pytest.MonkeyPatch
) -> None:
    """N41: a token that leaked must not spend the free keys every tester shares."""
    monkeypatch.setattr(voice_tries, "LIMITS", {"hear": 2, "say": 1})
    headers = await api.adult("user_who_talks_a_lot")
    given = said(api, "one more thing")
    assert [(await post(api, headers)).status_code for _ in range(3)] == [200, 200, 429]
    assert len(given) == 2  # the third clip reached no listener
    spoken = speaks(api)
    first = await api.client.post("/v1/voice/speech", headers=headers, json={"text": "Hi."})
    again = await api.client.post("/v1/voice/speech", headers=headers, json={"text": "Hi."})
    streamed = await api.client.post(
        "/v1/voice/speech/stream", headers=headers, json={"text": "Hi."}
    )
    assert (first.status_code, again.status_code, streamed.status_code) == (200, 429, 429)
    assert len(spoken) == 1
