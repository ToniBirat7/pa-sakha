"""Documents (#118, ADR 0025): one capture path for files, sealed end to end.

A file's bytes are sealed with the user's data key (bound to user, table and row) and kept in a
blob store; its name is sealed in `attachments`; its text is extracted per page, without what
a reader would not see (invisible characters, and in a PDF text that does not show on the page:
the usual carriers of hidden instructions), and sealed in `document_chunks`. What the file may
change depends on who wrote it:

- the user's own document (`mine`) is user content: its text becomes an event that extraction
  sorts like any dump;
- anyone else's (a received PDF, a letter, an invoice) is external: it is stored and can be
  read in chat only through the quarantined reader, and never becomes an item, fact,
  preference or instruction on its own (ADR 0006, 0010).

v1 reads files with a text layer (PDF, Word, plain text and Markdown); scans and images wait
for the vision tier the documents suite (S16) will choose.
"""

import asyncio
import hashlib
import io
import re
import shutil
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol
from uuid import UUID, uuid7

from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from pa_sakha_core import pdftext
from pa_sakha_core.crypto import field_aad, key_version_of, open_sealed, seal
from pa_sakha_core.db.events import append_event
from pa_sakha_core.db.keyring import Keyring
from pa_sakha_core.db.models import Attachment, DocumentChunk
from pa_sakha_core.memory.store import Sealer

MAX_BYTES = 10 * 1024 * 1024
MAX_PAGES = 50
MAX_EVENT_CHARS = 20_000  # what of the user's own document goes to extraction as one dump
PDF = "application/pdf"
DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
TEXT = ("text/plain", "text/markdown")
ACCEPTED = (PDF, DOCX, *TEXT)

# Invisible when rendered, read by models: format characters (zero-width, bidirectional
# controls, Unicode tags) and variation selectors. Zero-width joiner and non-joiner stay:
# Devanagari needs them to shape conjuncts.
_KEEP = {"\u200c", "\u200d"}
_SELECTORS = re.compile("[\ufe00-\ufe0f\U000e0100-\U000e01ef]")


class DocumentError(ValueError):
    """The file cannot be taken: too big, too long, or a type v1 does not read."""


class DocumentName(BaseModel):
    """The sealed part of an attachment."""

    name: str


class ChunkText(BaseModel):
    text: str


class BlobStore(Protocol):
    def put(self, key: str, data: bytes) -> None: ...
    def get(self, key: str) -> bytes: ...
    def delete(self, key: str) -> None: ...
    def delete_user(self, user_id: UUID) -> None:
        """Every blob of one user: account deletion (their keys are already gone)."""
        ...


class LocalBlobStore:
    """Sealed blobs as files under one directory (local and tests; staging uses S3)."""

    def __init__(self, root: Path) -> None:
        self.root = root

    def _path(self, key: str) -> Path:
        return self.root / key

    def put(self, key: str, data: bytes) -> None:
        path = self._path(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)

    def get(self, key: str) -> bytes:
        return self._path(key).read_bytes()

    def delete(self, key: str) -> None:
        self._path(key).unlink(missing_ok=True)

    def delete_user(self, user_id: UUID) -> None:
        shutil.rmtree(self.root / str(user_id), ignore_errors=True)


@dataclass(frozen=True)
class Page:
    number: int  # from 1
    text: str
    hidden: int = 0  # characters left out because they do not show on the page


@dataclass(frozen=True)
class Stored:
    attachment_id: UUID
    pages: int
    status: str
    hidden_chars: int
    event_id: UUID | None  # the user's own document, to sort like a dump


def _hidden(ch: str) -> bool:
    return (unicodedata.category(ch) == "Cf" and ch not in _KEEP) or bool(_SELECTORS.match(ch))


def clean(text: str) -> tuple[str, int]:
    """NFC text without invisible characters, and how many were removed."""
    text = unicodedata.normalize("NFC", text)
    kept = "".join(ch for ch in text if not _hidden(ch))
    return kept, len(text) - len(kept)


def extract(mime: str, data: bytes) -> list[Page]:
    """The text of each page (a Word or text file is one page)."""
    if mime == PDF:
        try:
            pages = pdftext.read(data, MAX_PAGES)
        except pdftext.TooLong:
            raise DocumentError(f"PDFs up to {MAX_PAGES} pages for now") from None
        return [Page(n, text, hidden) for n, (text, hidden) in enumerate(pages, 1)]
    if mime == DOCX:
        from docx import Document

        paragraphs = [p.text for p in Document(io.BytesIO(data)).paragraphs]
        return [Page(1, "\n".join(paragraphs))]
    if mime in TEXT:
        return [Page(1, data.decode("utf-8", errors="replace"))]
    raise DocumentError("PDF, Word, plain text or Markdown for now")


def blob_key(user_id: UUID, attachment_id: UUID) -> str:
    return f"{user_id}/{attachment_id}"


async def store_document(
    session: AsyncSession,
    keyring: Keyring,
    blobs: BlobStore,
    user_id: UUID,
    *,
    name: str,
    mime: str,
    data: bytes,
    mine: bool,
) -> Stored:
    """Seal and keep a file, extract its text, and for the user's own document add the event
    that extraction will sort. Raises DocumentError before anything is stored."""
    if len(data) > MAX_BYTES:
        raise DocumentError(f"files up to {MAX_BYTES // (1024 * 1024)} MB for now")
    if mime not in ACCEPTED:
        raise DocumentError("PDF, Word, plain text or Markdown for now")
    try:
        pages = await asyncio.to_thread(extract, mime, data)  # drawing a PDF takes a while
        status = "extracted"
    except DocumentError:
        raise
    except Exception:  # a damaged file is kept, with no text, rather than lost
        pages, status = [], "failed"
    cleaned = [(p.number, *clean(p.text)) for p in pages]
    hidden = sum(removed for _, _, removed in cleaned) + sum(p.hidden for p in pages)
    if status == "extracted" and not any(text.strip() for _, text, _ in cleaned):
        status = "no_text"  # a scan: waits for the vision tier
    attachment_id = uuid7()
    version, dek = await keyring.current(session, user_id)
    sealed = seal(dek, version, data, aad=field_aad(user_id, "attachments", "blob", attachment_id))
    blobs.put(blob_key(user_id, attachment_id), sealed)
    sealer = Sealer(session, keyring, user_id)
    event_id = None
    if mine and status == "extracted":
        text = "\n\n".join(t for _, t, _ in cleaned if t.strip())[:MAX_EVENT_CHARS]
        event_id = await append_event(
            session, keyring, user_id, source="document", trust="user_direct", text=text
        )
    session.add(
        Attachment(
            id=attachment_id, user_id=user_id, event_id=event_id, mime=mime, size=len(data),
            pages=len(pages), trust="user_direct" if mine else "external", status=status,
            hidden_chars=hidden, blob_sha256=hashlib.sha256(sealed).hexdigest(),
            content=await sealer.seal("attachments", attachment_id, DocumentName(name=name[:200])),
        )
    )  # fmt: skip
    await session.flush()
    for number, text, _ in cleaned:
        chunk_id = uuid7()
        session.add(
            DocumentChunk(
                id=chunk_id, user_id=user_id, attachment_id=attachment_id, page=number,
                content=await sealer.seal("document_chunks", chunk_id, ChunkText(text=text)),
            )
        )  # fmt: skip
    await session.flush()
    return Stored(attachment_id, len(pages), status, hidden, event_id)


@dataclass(frozen=True)
class DocumentView:
    id: UUID
    name: str
    mime: str
    pages: int
    mine: bool
    status: str
    hidden_chars: int
    created_at: str


async def list_documents(
    session: AsyncSession, keyring: Keyring, user_id: UUID
) -> list[DocumentView]:
    sealer = Sealer(session, keyring, user_id)
    rows = await session.scalars(
        select(Attachment).where(Attachment.user_id == user_id).order_by(Attachment.created_at)
    )
    return [
        DocumentView(
            a.id, (await sealer.open(DocumentName, "attachments", a.id, a.content)).name, a.mime,
            a.pages, a.trust == "user_direct", a.status, a.hidden_chars, a.created_at.isoformat(),
        )
        for a in rows
    ]  # fmt: skip


async def document_text(
    session: AsyncSession, keyring: Keyring, user_id: UUID, attachment_id: UUID
) -> str | None:
    """The whole extracted text, pages in order; None if the document is not the user's."""
    if await session.get(Attachment, attachment_id) is None:
        return None
    sealer = Sealer(session, keyring, user_id)
    chunks = await session.scalars(
        select(DocumentChunk)
        .where(DocumentChunk.attachment_id == attachment_id)
        .order_by(DocumentChunk.page)
    )
    texts = [
        (await sealer.open(ChunkText, "document_chunks", c.id, c.content)).text for c in chunks
    ]
    return "\n\n".join(texts)


async def original(
    session: AsyncSession, keyring: Keyring, blobs: BlobStore, user_id: UUID, attachment_id: UUID
) -> bytes:
    """The file's bytes, opened with the user's key (and checked against the stored hash)."""
    row = await session.get(Attachment, attachment_id)
    if row is None:
        raise LookupError("no such document")
    sealed = blobs.get(blob_key(user_id, attachment_id))
    if hashlib.sha256(sealed).hexdigest() != row.blob_sha256:
        raise ValueError("the stored file does not match its record")
    dek = await keyring.get(session, user_id, key_version_of(sealed))
    return open_sealed(dek, sealed, aad=field_aad(user_id, "attachments", "blob", attachment_id))


async def delete_document(
    session: AsyncSession, blobs: BlobStore, user_id: UUID, attachment_id: UUID
) -> bool:
    """The row, its chunks and its sealed bytes; the event it made stays, like a dump."""
    row = await session.get(Attachment, attachment_id)
    if row is None:
        return False
    await session.delete(row)
    await session.flush()
    blobs.delete(blob_key(user_id, attachment_id))
    return True
