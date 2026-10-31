"""Talking to Sakha aloud (ADR 0035): one utterance's audio is heard, and its words take the
same turn typed words take, or come back alone when the client answers an open card with them.
The audio is never stored."""

from typing import Annotated, Any
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, Form, HTTPException, Request, UploadFile
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from pa_sakha_api.deps import (
    AdultPrincipalDep,
    KeyringDep,
    Principal,
    RuntimeDep,
    SessionsDep,
)
from pa_sakha_api.routes.chat import TurnOut, run_turn
from pa_sakha_core.llm.runtime import BudgetExceededError, LlmRuntime
from pa_sakha_core.speech import (
    KINDS,
    MAX_BYTES,
    Heard,
    NoListenerError,
    NotHeardError,
    listen,
)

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
    turn = await run_turn(principal, sessions, keyring, runtime, heard.text, timezone, client_id=id)
    return VoiceOut(transcript=heard.text, language=heard.language, turn=turn)


@router.post("/v1/voice/words", responses=REFUSALS)
async def voice_words(
    request: Request,
    audio: UploadFile,
    principal: AdultPrincipalDep,
    sessions: SessionsDep,
    runtime: RuntimeDep,
) -> WordsOut:
    """Only the words, no turn: the client answers an open question or approval card with them
    (a spoken choice), or sends them on as a chat message when they choose nothing."""
    heard = await _hear(request, audio, principal, sessions, runtime)
    return WordsOut(transcript=heard.text, language=heard.language)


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
