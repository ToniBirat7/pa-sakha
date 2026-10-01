"""Documents (#118, ADR 0025): upload a file, list them, get one back, delete one.

A file is sealed and stored at once; the user's own document is also queued for extraction
like a dump, and anyone else's is kept for the quarantined reader in chat.
"""

from datetime import UTC, datetime
from typing import Annotated
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, Form, HTTPException, Response, UploadFile, status
from pydantic import BaseModel

from pa_sakha_api import workflows
from pa_sakha_api.deps import AdultPrincipalDep, BlobsDep, KeyringDep, SessionsDep
from pa_sakha_core.db.session import user_session
from pa_sakha_core.documents import (
    MAX_BYTES,
    DocumentError,
    delete_document,
    list_documents,
    original,
    read_document,
    store_document,
)
from pa_sakha_core.rituals import mark_engaged

router = APIRouter(tags=["documents"])


class DocumentOut(BaseModel):
    id: UUID
    name: str
    mime: str
    pages: int
    mine: bool
    status: str
    hidden_chars: int
    created_at: str


class StoredOut(BaseModel):
    id: UUID
    pages: int
    status: str
    hidden_chars: int
    queued: bool  # the user's own document is being sorted like a dump
    event_id: UUID | None  # poll GET /v1/dumps/{event_id} for what it became


@router.post("/v1/documents", responses={413: {}, 415: {}})
async def upload(
    file: UploadFile,
    timezone: Annotated[str, Form()],
    principal: AdultPrincipalDep,
    sessions: SessionsDep,
    keyring: KeyringDep,
    blobs: BlobsDep,
    mine: Annotated[
        bool, Form(description="The user wrote it (else someone else's words)")
    ] = False,
) -> StoredOut:
    try:
        ZoneInfo(timezone)
    except ZoneInfoNotFoundError, ValueError:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "unknown time zone") from None
    data = await file.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise HTTPException(status.HTTP_413_CONTENT_TOO_LARGE, "files up to 10 MB for now")
    mime = (file.content_type or "").split(";")[0].strip()
    try:
        reading = await read_document(mime, data)  # before the session: it can take seconds
    except DocumentError as exc:
        raise HTTPException(status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, str(exc)) from None
    async with user_session(sessions, principal.user_id) as db:
        stored = await store_document(
            db, keyring, blobs, principal.user_id, name=file.filename or "document",
            mime=mime, data=data, mine=mine, reading=reading,
        )  # fmt: skip
        await mark_engaged(db, principal.user_id, datetime.now(UTC))
    if stored.event_id is not None and workflows.running():
        await workflows.enqueue_extraction(principal.user_id, stored.event_id, timezone)
    return StoredOut(
        id=stored.attachment_id, pages=stored.pages, status=stored.status,
        hidden_chars=stored.hidden_chars, queued=stored.event_id is not None,
        event_id=stored.event_id,
    )  # fmt: skip


@router.get("/v1/documents")
async def documents(
    principal: AdultPrincipalDep, sessions: SessionsDep, keyring: KeyringDep
) -> list[DocumentOut]:
    async with user_session(sessions, principal.user_id) as db:
        views = await list_documents(db, keyring, principal.user_id)
    return [DocumentOut(**vars(v)) for v in views]


@router.get("/v1/documents/{document_id}/file", response_class=Response)
async def download(
    document_id: UUID,
    principal: AdultPrincipalDep,
    sessions: SessionsDep,
    keyring: KeyringDep,
    blobs: BlobsDep,
) -> Response:
    async with user_session(sessions, principal.user_id) as db:
        try:
            data = await original(db, keyring, blobs, principal.user_id, document_id)
        except LookupError:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "no such document") from None
        views = {v.id: v for v in await list_documents(db, keyring, principal.user_id)}
    view = views[document_id]
    # An attachment, never rendered inline: someone else's file must not run in our origin.
    safe = "".join(ch if ch.isalnum() or ch in "._- " else "_" for ch in view.name)[:100]
    headers = {
        "Content-Disposition": f'attachment; filename="{safe}"',
        "X-Content-Type-Options": "nosniff",
    }
    return Response(data, media_type=view.mime, headers=headers)


@router.delete("/v1/documents/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete(
    document_id: UUID,
    principal: AdultPrincipalDep,
    sessions: SessionsDep,
    blobs: BlobsDep,
) -> None:
    async with user_session(sessions, principal.user_id) as db:
        if not await delete_document(db, blobs, principal.user_id, document_id):
            raise HTTPException(status.HTTP_404_NOT_FOUND, "no such document")
