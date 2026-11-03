from decimal import Decimal

from api_harness import Api
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from pa_sakha_api.auth import PROVIDER
from pa_sakha_core.db.accounts import find_identity
from pa_sakha_core.db.models import ModelCall, VoiceTiming
from pa_sakha_core.db.session import user_session
from pa_sakha_core.llm.runtime import MeteredCall, record_calls
from pa_sakha_core.speaking import Said
from pa_sakha_core.speech import Heard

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
    assert response.json() == {"transcript": "the second one", "language": "nepali"}
    assert given == [(CLIP, "audio/ogg")]
    assert (await api.client.get("/v1/chat", headers=headers)).json() == []
    identity = await find_identity(sessions, PROVIDER, "user_chooser")
    assert identity is not None
    async with user_session(sessions, identity) as db:
        calls = (await db.scalars(select(ModelCall).where(ModelCall.tier == "stt"))).all()
    assert len(calls) == 1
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
    given = speaks(api)
    identity = await find_identity(sessions, PROVIDER, "user_capped_voice")
    assert identity is not None
    async with user_session(sessions, identity) as db:
        await record_calls(db, identity, [heard("x", "5").call], 1)
    response = await api.client.post("/v1/voice/speech", headers=headers, json={"text": "Hi."})
    assert response.status_code == 429
    assert given == []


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
