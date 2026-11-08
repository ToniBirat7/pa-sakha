"""Documents (#118, ADR 0025): upload a file or keep a link, list them, get one back, delete
one.

A file is sealed and stored at once; the user's own document is also queued for extraction
like a dump, and anyone else's is kept for the quarantined reader in chat. A link is fetched
by the server into a snapshot of the page, which is always someone else's words.
"""

import asyncio
import logging
from datetime import UTC, datetime, timedelta
from typing import Annotated
from urllib.parse import quote
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, Form, HTTPException, Response, UploadFile, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select

from pa_sakha_api import workflows
from pa_sakha_api.deps import (
    AdultPrincipalDep,
    BlobsDep,
    KeyringDep,
    LinkFetcherDep,
    LinkTriesDep,
    SessionsDep,
)
from pa_sakha_core.db.models import Attachment
from pa_sakha_core.db.session import user_session
from pa_sakha_core.documents import (
    MAX_BYTES,
    DocumentError,
    ReadersBusyError,
    delete_document,
    list_documents,
    original,
    read_document,
    store_document,
)
from pa_sakha_core.dump.extract import record_queued
from pa_sakha_core.links import MAX_URL, LinkError
from pa_sakha_core.rituals import mark_engaged
from pa_sakha_core.safety import visible

log = logging.getLogger(__name__)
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


def _busy(exc: Exception) -> HTTPException:
    """Every file reader is in use: nothing is wrong with the file (hardening backlog B4)."""
    return HTTPException(
        status.HTTP_503_SERVICE_UNAVAILABLE, str(exc), headers={"retry-after": "10"}
    )


# What one person may upload in a day: the blobs sit on a disk the database shares locally, and
# every file costs a read.
UPLOADED_A_DAY = 100
UPLOADED_BYTES_A_DAY = 200 * 1024 * 1024


@router.post("/v1/documents", responses={413: {}, 415: {}, 429: {}})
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
    async with user_session(sessions, principal.user_id) as db:
        count, size = (
            await db.execute(
                select(func.count(), func.coalesce(func.sum(Attachment.size), 0)).where(
                    Attachment.created_at > datetime.now(UTC) - timedelta(days=1)
                )
            )
        ).one()
    if count >= UPLOADED_A_DAY or size + len(data) > UPLOADED_BYTES_A_DAY:
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "That is enough for today.")
    mime = (file.content_type or "").split(";")[0].strip()
    try:
        reading = await read_document(mime, data)  # before the session: it can take seconds
    except ReadersBusyError as exc:
        raise _busy(exc) from None
    except DocumentError as exc:
        raise HTTPException(status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, str(exc)) from None
    async with user_session(sessions, principal.user_id) as db:
        stored = await store_document(
            db, keyring, blobs, principal.user_id, name=file.filename or "document",
            mime=mime, data=data, mine=mine, reading=reading,
        )  # fmt: skip
        await mark_engaged(db, principal.user_id, datetime.now(UTC))
        if stored.event_id is not None:
            await record_queued(db, principal.user_id, stored.event_id, timezone)
    if stored.event_id is not None and workflows.running():
        try:
            await workflows.enqueue_extraction(principal.user_id, stored.event_id, timezone)
        except Exception as exc:  # stored, and recorded as owed a sorting: the sweep queues it
            log.error("a document's sorting was not queued: %s", type(exc).__name__)
    if reading.cleaned is not None and workflows.running():
        try:  # a picture is read afterwards; one left unread is found by the hourly sweep
            await workflows.enqueue_picture(principal.user_id, stored.attachment_id)
        except Exception as exc:
            log.error("a picture's reading was not queued: %s", type(exc).__name__)
    return StoredOut(
        id=stored.attachment_id, pages=stored.pages, status=stored.status,
        hidden_chars=stored.hidden_chars, queued=stored.event_id is not None,
        event_id=stored.event_id,
    )  # fmt: skip


class LinkIn(BaseModel):
    url: str = Field(min_length=1, max_length=MAX_URL)


TITLE_CHARS = 80  # of a page's own title in the name; someone else wrote it
KEPT_A_DAY = 100  # documents from others a person may add in a day, links among them


@router.post("/v1/links", responses={422: {}, 429: {}})
async def keep_link(
    body: LinkIn,
    principal: AdultPrincipalDep,
    sessions: SessionsDep,
    keyring: KeyringDep,
    blobs: BlobsDep,
    fetch: LinkFetcherDep,
    tries: LinkTriesDep,
) -> StoredOut:
    """Fetches the page once and keeps a snapshot of what a visitor reads. Nothing of the
    user's goes with the request, and the page is never sorted into items: it is someone
    else's words (ADR 0025)."""
    # The server fetches on the user's word, so one account must not be a way to make it
    # fetch without end.
    async with user_session(sessions, principal.user_id) as db:
        today = await db.scalar(
            select(func.count())
            .select_from(Attachment)
            .where(
                Attachment.trust == "external",
                Attachment.created_at > datetime.now(UTC) - timedelta(days=1),
            )
        )
        allowed = (today or 0) < KEPT_A_DAY and await tries.allow(db, principal.user_id)
    if not allowed:
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "That is enough for now.")
    try:
        page = await fetch(body.url)
        reading = await read_document(page.mime, page.data)
    except ReadersBusyError as exc:
        raise _busy(exc) from None
    except (LinkError, DocumentError) as exc:
        reason = f"Sakha could not keep that link: {exc}."
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, reason) from None
    title = " ".join(visible(reading.title)[0].split())[:TITLE_CHARS]
    name = f"{title} - {page.url}" if title else page.url
    async with user_session(sessions, principal.user_id) as db:
        stored = await store_document(
            db, keyring, blobs, principal.user_id, name=name, mime=page.mime, data=page.data,
            mine=False, reading=reading,
        )  # fmt: skip
        await mark_engaged(db, principal.user_id, datetime.now(UTC))
    return StoredOut(
        id=stored.attachment_id, pages=stored.pages, status=stored.status,
        hidden_chars=stored.hidden_chars, queued=False, event_id=None,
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
        except (FileNotFoundError, ValueError) as exc:
            # The row is there and its bytes are not, or are not the ones it names.
            log.error("a stored file could not be read: %s", type(exc).__name__)
            raise HTTPException(status.HTTP_404_NOT_FOUND, "the stored file is missing") from None
        views = {v.id: v for v in await list_documents(db, keyring, principal.user_id)}
    view = views[document_id]
    # An attachment, never rendered inline: someone else's file must not run in our origin.
    headers = {"Content-Disposition": _attachment(view.name), "X-Content-Type-Options": "nosniff"}
    return Response(data, media_type=view.mime, headers=headers)


NAME_CHARS = 100  # of a file's name in the download's header


def _attachment(name: str) -> str:
    """The download's name: a header is Latin-1, so a name in Devanagari goes as RFC 6266's
    `filename*` beside an ASCII stand-in for the clients that read only `filename`."""
    name = name[:NAME_CHARS]
    plain = "".join(c if c.isascii() and (c.isalnum() or c in "._- ") else "_" for c in name)
    header = f'attachment; filename="{plain.strip() or "document"}"'
    if plain != name:
        header += f"; filename*=UTF-8''{quote(name, safe='')}"
    return header


@router.delete("/v1/documents/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete(
    document_id: UUID,
    principal: AdultPrincipalDep,
    sessions: SessionsDep,
    blobs: BlobsDep,
) -> None:
    async with user_session(sessions, principal.user_id) as db:
        stored = await delete_document(db, blobs, principal.user_id, document_id)
        if stored is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "no such document")
    for key in stored:  # after the commit, so a row never names bytes that are gone
        await asyncio.to_thread(blobs.delete, key)
