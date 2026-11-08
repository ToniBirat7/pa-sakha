"""Talking to Sakha aloud (ADR 0035): one utterance's audio is heard, and its words take the
same turn typed words take, or come back alone when the client answers an open card with them.
The audio is never stored."""

from collections.abc import AsyncIterator
from typing import Annotated, Any, Literal
from uuid import UUID, uuid7
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, Form, HTTPException, Request, Response, UploadFile
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from pa_sakha_api import tickets
from pa_sakha_api.deps import (
    AdultPrincipalDep,
    KeyringDep,
    Principal,
    RuntimeDep,
    SessionsDep,
)
from pa_sakha_api.routes.chat import TurnOut, run_turn
from pa_sakha_core import voice_tries
from pa_sakha_core.db.models import VoiceTiming
from pa_sakha_core.db.session import user_session
from pa_sakha_core.llm.keys import ATTEMPTS, Attempt
from pa_sakha_core.llm.runtime import (
    BudgetExceededError,
    LlmRuntime,
    MeteredCall,
    budget_state,
    record_attempts,
    record_calls,
    spent_today,
)
from pa_sakha_core.questions import open_questions
from pa_sakha_core.safety import visible
from pa_sakha_core.speaking import (
    KIND,
    MAX_CHARS,
    NoSpeakerError,
    NotSaidError,
    Stream,
    say,
    streamed_wav_head,
)
from pa_sakha_core.speech import (
    KINDS,
    MAX_BYTES,
    Heard,
    NoListenerError,
    NotHeardError,
    keep_attempts,
    listen,
)
from pa_sakha_core.spoken import spoken_choice

router = APIRouter(tags=["voice"])

REFUSALS: dict[int | str, dict[str, Any]] = {
    413: {"description": "The clip is over 2 MB"},
    415: {"description": "Not a recording this route takes"},
    422: {"description": "Nothing was heard in the clip"},
    429: {"description": "Today's spend cap is reached"},
    503: {"description": "No listener could be reached, or none is set up"},
}


class WordsOut(BaseModel):
    transcript: str
    language: str | None
    # With `question_id`: the option of that open card the words chose, matched on the server
    # (`spoken.spoken_choice`), for the client to light before it is claimed; null when none.
    choice: str | None = None


class VoiceOut(WordsOut):
    turn: TurnOut


@router.post("/v1/voice", responses=REFUSALS)
async def voice(
    request: Request,
    audio: UploadFile,
    timezone: Annotated[str, Form(description="IANA time zone of the device")],
    principal: AdultPrincipalDep,
    sessions: SessionsDep,
    keyring: KeyringDep,
    runtime: RuntimeDep,
    id: Annotated[UUID | None, Form(description="Made by the client for this message")] = None,
) -> VoiceOut:
    try:
        ZoneInfo(timezone)
    except ZoneInfoNotFoundError, ValueError:
        raise HTTPException(status_code=422, detail="unknown time zone") from None
    heard = await _hear(request, audio, principal, sessions, runtime)
    turn = await run_turn(
        principal, sessions, keyring, runtime, heard.text, timezone, client_id=id, spoken=True
    )
    return VoiceOut(transcript=heard.text, language=heard.language, turn=turn)


@router.post("/v1/voice/words", responses=REFUSALS)
async def voice_words(
    request: Request,
    audio: UploadFile,
    principal: AdultPrincipalDep,
    sessions: SessionsDep,
    keyring: KeyringDep,
    runtime: RuntimeDep,
    question_id: Annotated[UUID | None, Form(description="The open card being answered")] = None,
) -> WordsOut:
    """Only the words, no turn: the client answers an open question or approval card with them
    (a spoken choice), or sends them on as a chat message when they choose nothing. With the
    open card's id, the option the words chose is matched here, so every client reads "the
    second one", "dosro" or "दोस्रो" the same way (report 53 section 4)."""
    heard = await _hear(request, audio, principal, sessions, runtime)
    choice = None
    if question_id is not None:
        async with user_session(sessions, principal.user_id) as db:
            cards = await open_questions(db, keyring, principal.user_id)
        card = next((c for c in cards if c.id == question_id), None)
        if card is not None:
            choice = spoken_choice(heard.text, card.options)
    return WordsOut(transcript=heard.text, language=heard.language, choice=choice)


class SpeechIn(BaseModel):
    text: str = Field(min_length=1, max_length=MAX_CHARS, description="One sentence of a reply")


SPOKEN: dict[int | str, dict[str, Any]] = {
    200: {"content": {KIND: {}, "audio/wav": {}}, "description": "The sentence, said"},
    422: {"description": "Nothing to say, or more than one sentence's worth"},
    429: {"description": "Today's spend cap is reached"},
    503: {"description": "No voice could be reached, or none is set up: the device says it"},
}


@router.post("/v1/voice/speech", response_class=Response, responses=SPOKEN)
async def voice_speech(
    request: Request,
    body: SpeechIn,
    principal: AdultPrincipalDep,
    sessions: SessionsDep,
    runtime: RuntimeDep,
) -> Response:
    """One sentence of Sakha's reply in the server's voice (report 36, step 3; A-92). The
    app stores neither the text nor the audio."""
    try:
        said = await say(
            sessions, runtime.registry, request.app.state.speak, principal.user_id, body.text
        )
    except BudgetExceededError:
        raise HTTPException(status_code=429, detail="today's limit is reached") from None
    except ValueError:
        raise HTTPException(status_code=422, detail="nothing to say") from None
    except NoSpeakerError:
        raise HTTPException(status_code=503, detail="no voice is set up") from None
    except NotSaidError:
        raise HTTPException(status_code=503, detail="could not speak just now") from None
    return Response(said.audio, media_type=said.kind, headers={"cache-control": "no-store"})


class StreamOut(BaseModel):
    url: str = Field(description="Where the sentence is streamed, once, within five minutes")


@router.post(
    "/v1/voice/speech/stream",
    status_code=201,
    responses={
        422: {"description": "Nothing to say, or more than one sentence's worth"},
        429: {"description": "Today's spend cap is reached"},
    },
)
async def voice_speech_stream(
    body: SpeechIn,
    principal: AdultPrincipalDep,
    sessions: SessionsDep,
    keyring: KeyringDep,
    runtime: RuntimeDep,
) -> StreamOut:
    """One sentence handed over to be streamed in the server's voice as it is made (report 43
    step 4): the address it gives is for a player, which opens it with the person's sign-in
    and no body. Within the day's budget, as `POST /v1/voice/speech`."""
    text = visible(body.text)[0].strip()
    if not text:
        raise HTTPException(status_code=422, detail="nothing to say")
    async with user_session(sessions, principal.user_id) as session:
        spent = await spent_today(session, principal.user_id)
        if budget_state(spent, runtime.registry.budgets["free"]) == "hard":
            raise HTTPException(status_code=429, detail="today's limit is reached")
        if not await voice_tries.allow(session, principal.user_id, "say"):
            raise HTTPException(status_code=429, detail="enough for this hour")
        ticket = await tickets.put(session, keyring, principal.user_id, text)
    return StreamOut(url=f"/v1/voice/speech/stream/{ticket}")


@router.get(
    "/v1/voice/speech/stream/{ticket}",
    response_class=StreamingResponse,
    responses={
        200: {"content": {"audio/wav": {}}, "description": "The sentence, as it is said"},
        404: {"description": "No such sentence waiting, or it was streamed already"},
        503: {"description": "No voice could start it: the client says it another way"},
    },
)
async def voice_speech_streamed(
    request: Request,
    ticket: str,
    principal: AdultPrincipalDep,
    sessions: SessionsDep,
    keyring: KeyringDep,
    runtime: RuntimeDep,
) -> StreamingResponse:
    """The sentence as a WAV whose length is not known yet, sent as the voice makes it; a
    voice that starts and then stops leaves what was said. Metered when it ends."""
    async with user_session(sessions, principal.user_id) as session:
        text = await tickets.take(session, keyring, principal.user_id, ticket)
    if text is None:
        raise HTTPException(status_code=404, detail="no such sentence")
    stream: Stream = request.app.state.stream_speech
    calls: list[MeteredCall] = []
    attempts: list[Attempt] = []
    user_id, version = principal.user_id, runtime.registry.version
    pieces = aiter(stream(text, calls))
    collecting = ATTEMPTS.set(attempts)
    try:
        first = await anext(pieces)
    except NotSaidError, StopAsyncIteration:
        await keep_attempts(sessions, user_id, attempts)
        # The sentence waits on for the player's retry of the same address (report 48 D16).
        async with user_session(sessions, user_id) as session:
            await tickets.give_back(session, keyring, user_id, ticket, text)
        raise HTTPException(status_code=503, detail="could not speak just now") from None
    finally:
        ATTEMPTS.reset(collecting)

    async def body() -> AsyncIterator[bytes]:
        ATTEMPTS.set(attempts)  # the rest of the stream runs in the response's own task
        try:
            yield streamed_wav_head() + first
            async for piece in pieces:
                yield piece
        finally:
            if calls or attempts:
                async with user_session(sessions, user_id) as session:
                    await record_calls(session, user_id, calls, version)
                    record_attempts(session, attempts)

    return StreamingResponse(body(), media_type="audio/wav", headers={"cache-control": "no-store"})


async def _hear(
    request: Request,
    audio: UploadFile,
    principal: Principal,
    sessions: async_sessionmaker[AsyncSession],
    runtime: LlmRuntime,
) -> Heard:
    kind = (audio.content_type or "").split(";", 1)[0].strip().lower()
    if kind not in KINDS:
        raise HTTPException(status_code=415, detail="not a recording this route takes")
    data = await audio.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise HTTPException(status_code=413, detail="the clip is over 2 MB")
    try:
        heard = await listen(
            sessions, runtime.registry, request.app.state.transcribe, principal.user_id, data, kind
        )
    except BudgetExceededError:
        raise HTTPException(status_code=429, detail="today's limit is reached") from None
    except ValueError:
        raise HTTPException(status_code=415, detail="the clip could not be read") from None
    except NoListenerError:
        raise HTTPException(status_code=503, detail="voice is not set up") from None
    except NotHeardError:
        raise HTTPException(status_code=503, detail="could not listen just now") from None
    finally:
        del data  # the audio goes no further than this request
    if not heard.text:
        raise HTTPException(status_code=422, detail="nothing was heard")
    return heard


# A stage longer than two minutes is a clock that jumped (the phone slept), not a measurement.
Stage = Annotated[int, Field(ge=0, le=120_000)]


class TimingsIn(BaseModel):
    """One spoken turn, each stage measured on the device from the end of speech."""

    platform: Literal["android", "web"]
    transport: Literal["clip", "socket"] = Field(
        default="clip", description="The clip routes, or the live socket"
    )
    heard_ms: Stage | None = Field(default=None, description="Until the words came back")
    written_ms: Stage | None = Field(default=None, description="Until the reply began to show")
    sounded_ms: Stage | None = Field(default=None, description="Until the reply was first heard")
    total_ms: Stage | None = Field(default=None, description="Until the reply had been said")


@router.post("/v1/voice/timings", status_code=204, response_class=Response)
async def voice_timings(
    body: TimingsIn, principal: AdultPrincipalDep, sessions: SessionsDep
) -> Response:
    """How long a spoken turn took, stage by stage (report 43, step 1). Kept with no user, no
    content and no device, so the only thing it says is how fast voice is (`ops voice`)."""
    del principal  # signed in to send, but not kept
    async with sessions() as db:
        db.add(VoiceTiming(id=uuid7(), **body.model_dump()))
        await db.commit()
    return Response(status_code=204)
