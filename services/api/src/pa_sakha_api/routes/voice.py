"""Talking to Sakha aloud (ADR 0035): one utterance's audio is heard, and its words take the
same turn typed words take. The audio is never stored."""

from typing import Annotated
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, Form, HTTPException, Request, UploadFile
from pydantic import BaseModel

from pa_sakha_api.deps import AdultPrincipalDep, KeyringDep, RuntimeDep, SessionsDep
from pa_sakha_api.routes.chat import TurnOut, run_turn
from pa_sakha_core.llm.runtime import BudgetExceededError
from pa_sakha_core.speech import KINDS, MAX_BYTES, NoListenerError, NotHeardError, listen

router = APIRouter(tags=["voice"])


class VoiceOut(BaseModel):
    transcript: str
    language: str | None
    turn: TurnOut


@router.post(
    "/v1/voice",
    responses={
        413: {"description": "The clip is over 2 MB"},
        415: {"description": "Not a recording this route takes"},
        422: {"description": "Nothing was heard in the clip"},
        429: {"description": "Today's spend cap is reached"},
        503: {"description": "No listener could be reached, or none is set up"},
    },
)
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
    turn = await run_turn(principal, sessions, keyring, runtime, heard.text, timezone, client_id=id)
    return VoiceOut(transcript=heard.text, language=heard.language, turn=turn)
