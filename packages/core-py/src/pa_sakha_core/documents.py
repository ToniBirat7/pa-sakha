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

v1 reads files with a text layer (PDF, Word, plain text and Markdown) and web pages, which
arrive as links fetched by `pa_sakha_core.links` and are always someone else's words; scans
and images wait for the vision tier the documents suite (S16) will choose.
"""

import asyncio
import hashlib
import logging
import shutil
import threading
from collections.abc import Generator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Protocol
from uuid import UUID, uuid7

from pydantic import BaseModel
from sqlalchemy import event, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import SessionTransaction

from pa_sakha_core import pdftext, picture, webpage, wordtext
from pa_sakha_core.crypto import field_aad, key_version_of, open_sealed, seal
from pa_sakha_core.db import undone
from pa_sakha_core.db.events import append_event
from pa_sakha_core.db.keyring import Keyring
from pa_sakha_core.db.models import Attachment, DocumentChunk
from pa_sakha_core.memory.store import Sealer
from pa_sakha_core.safety import visible

MAX_BYTES = 10 * 1024 * 1024
MAX_PAGES = 50
MAX_EVENT_CHARS = 20_000  # what of the user's own document goes to extraction as one dump
MAX_PAGE_CHARS = 100_000  # of one page's text that is kept
PDF = "application/pdf"
DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
TEXT = ("text/plain", "text/markdown")
HTML = "text/html"
ACCEPTED = (PDF, DOCX, HTML, *TEXT)
NOT_TAKEN = "PDF, Word, plain text, Markdown or a picture (JPEG, PNG, WebP) for now"


class DocumentError(ValueError):
    """The file cannot be taken: too big, too long, or a type v1 does not read."""


class ReadersBusyError(DocumentError):
    """Every reader is in use and none came free in time: nothing is wrong with the file."""


# Child processes reading files at once in this process (a Word file, a web page, a picture):
# each may take 1 to 2 GiB of address space, in a task of 1 GiB, so a burst of uploads could
# have the platform kill the task with everyone's requests in it (hardening backlog B4). More
# wait for a place, and one that waits too long is told to try again.
READERS = 2
READER_WAIT_S = 30.0
_readers = threading.BoundedSemaphore(READERS)


@contextmanager
def _reader() -> Generator[None]:
    if not _readers.acquire(timeout=READER_WAIT_S):
        raise ReadersBusyError("Too many files are being read just now. Try again in a moment.")
    try:
        yield
    finally:
        _readers.release()


class DocumentName(BaseModel):
    """The sealed part of an attachment."""

    name: str


@dataclass(frozen=True)
class BlobObject:
    key: str
    modified_at: datetime


class ChunkText(BaseModel):
    text: str


class BlobStore(Protocol):
    def put(self, key: str, data: bytes) -> None: ...
    def get(self, key: str) -> bytes:
        """The bytes under `key`; FileNotFoundError when there are none."""
        ...

    def delete(self, key: str) -> None: ...
    def keys(self, prefix: str) -> list[str]:
        """Every key that starts with `prefix`."""
        ...

    def file_users(self) -> list[UUID]:
        """User prefixes that may hold attachments; exclude restore records."""
        ...

    def objects(self, prefix: str) -> list[BlobObject]:
        """Objects and their modification times under one attachment prefix."""
        ...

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

    def keys(self, prefix: str) -> list[str]:
        start = self._path(prefix)
        folder, name = (start, "") if prefix.endswith("/") else (start.parent, start.name)
        found = folder.glob(f"{name}*") if folder.is_dir() else ()
        return sorted(str(path.relative_to(self.root)) for path in found)

    def file_users(self) -> list[UUID]:
        if not self.root.is_dir():
            return []
        users: list[UUID] = []
        for path in self.root.iterdir():
            if path.is_dir():
                try:
                    user_id = UUID(path.name)
                except ValueError:
                    continue
                if str(user_id) == path.name:
                    users.append(user_id)
        return sorted(users)

    def objects(self, prefix: str) -> list[BlobObject]:
        folder = self._path(prefix)
        if not folder.is_dir():
            return []
        return sorted(
            (
                BlobObject(
                    str(path.relative_to(self.root)),
                    datetime.fromtimestamp(path.stat().st_mtime, UTC),
                )
                for path in folder.iterdir()
                if path.is_file()
            ),
            key=lambda item: item.key,
        )

    def delete_user(self, user_id: UUID) -> None:
        shutil.rmtree(self.root / str(user_id), ignore_errors=True)


@dataclass(frozen=True)
class Page:
    number: int  # from 1
    text: str
    hidden: int = 0  # characters left out because they do not show on the page
    title: str = ""  # a web page's own title


@dataclass(frozen=True)
class Stored:
    attachment_id: UUID
    pages: int
    status: str
    hidden_chars: int
    event_id: UUID | None  # the user's own document, to sort like a dump


@dataclass(frozen=True)
class Reading:
    """A file's text as a reader sees it, before anything is stored."""

    pages: list[Page]
    status: str  # extracted, no_text (a scan: waits for the vision tier) or failed
    hidden: int  # characters left out, across the pages
    cleaned: bytes | None = None  # a picture's cleaned copy: the only bytes of it that are kept

    @property
    def title(self) -> str:
        return self.pages[0].title if self.pages else ""


def extract(mime: str, data: bytes) -> list[Page]:
    """The text of each page that a reader would see (a Word or text file is one page)."""
    if mime == PDF:  # in a child process: PDFium decodes the file's pictures natively
        try:
            with _reader():
                pages = pdftext.read_safely(data, MAX_PAGES)
        except pdftext.TooLong:
            raise DocumentError(f"PDFs up to {MAX_PAGES} pages for now") from None
        return [Page(n, text, hidden) for n, (text, hidden) in enumerate(pages, 1)]
    if mime == DOCX:  # in a child process: a small file can expand to minutes of work
        with _reader():
            return [Page(1, *wordtext.read_safely(data))]
    if mime == HTML:  # in a child process with a CPU limit: a hostile page can cost minutes
        with _reader():
            title, text, hidden = webpage.read_safely(data.decode("utf-8", errors="replace"))
        return [Page(1, text, hidden, title)]
    if mime in TEXT:
        return [Page(1, data.decode("utf-8", errors="replace"))]
    raise DocumentError(NOT_TAKEN)


def read_file(mime: str, data: bytes) -> Reading:
    """Extracts and cleans a file's text. Slow for a long PDF: call `read_document` from async
    code. Raises DocumentError for a file Sakha does not take; a damaged one, or one that would
    cost too much to read, comes back as failed and is kept without text rather than lost."""
    if len(data) > MAX_BYTES:
        raise DocumentError(f"files up to {MAX_BYTES // (1024 * 1024)} MB for now")
    if picture.kind(data) is not None or mime.startswith("image/"):
        # The bytes say what it is, not the upload. No reader for pictures yet (B6): the
        # cleaned copy is kept and waits, as a scanned PDF does.
        try:
            with _reader():
                return Reading([], "no_text", 0, picture.clean_safely(data))
        except picture.PictureError as exc:
            raise DocumentError(str(exc)) from None
    if mime not in ACCEPTED:
        raise DocumentError(NOT_TAKEN)
    try:
        pages = extract(mime, data)
    except DocumentError:
        raise
    except Exception:
        return Reading([], "failed", 0)
    cleaned = [(page, *visible(page.text)) for page in pages]
    hidden = sum(page.hidden + removed for page, _, removed in cleaned)
    # A page's title is someone else's words too, and goes to a model whole (`read_link`).
    pages = [
        Page(page.number, text[:MAX_PAGE_CHARS], page.hidden, _title(page.title))
        for page, text, _ in cleaned
    ]
    status = "extracted" if any(page.text.strip() for page in pages) else "no_text"
    return Reading(pages, status, hidden)


TITLE_CHARS = 200  # of a web page's own title


def _title(title: str) -> str:
    return " ".join(visible(title)[0].split())[:TITLE_CHARS]


async def read_document(mime: str, data: bytes) -> Reading:
    """`read_file` off the event loop. Call it before opening a database session: reading can
    take seconds, and a transaction should not wait for it."""
    return await asyncio.to_thread(read_file, mime, data)


def blob_prefix(user_id: UUID, attachment_id: UUID) -> str:
    """What every stored copy of one file starts with. It is also the whole key of a file
    stored before the key carried a hash."""
    return f"{user_id}/{attachment_id}"


def blob_key(user_id: UUID, attachment_id: UUID, sha256: str) -> str:
    """Where a file's sealed bytes are kept: the key names the hash of exactly those bytes,
    as the row does. Sealing a file again under a new data key writes a new object beside the
    old one and then moves the row, so the row never names bytes that are not there (report
    25 section 4.9)."""
    return f"{blob_prefix(user_id, attachment_id)}.{sha256}"


def sealed_bytes(blobs: BlobStore, user_id: UUID, attachment_id: UUID, sha256: str) -> bytes:
    """The sealed bytes a row names, checked against its hash."""
    try:
        sealed = blobs.get(blob_key(user_id, attachment_id, sha256))
    except FileNotFoundError:  # stored before the key carried the hash
        sealed = blobs.get(blob_prefix(user_id, attachment_id))
    if hashlib.sha256(sealed).hexdigest() != sha256:
        raise ValueError("the stored file does not match its record")
    return sealed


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
    reading: Reading | None = None,
) -> Stored:
    """Seal and keep a file with its text, and for the user's own document add the event that
    extraction will sort. `reading` is the file already read (`read_document`), so that the
    session does not wait for it; without one the file is read here. Raises DocumentError
    before anything is stored."""
    reading = reading or await read_document(mime, data)
    if reading.cleaned is not None:
        # Of a picture only the cleaned copy is kept (A-48), and what it shows is treated as
        # someone else's words whoever took it: a bill, a notice, a screen.
        data, mime, mine = reading.cleaned, picture.CLEANED, False
    attachment_id = uuid7()
    version, dek = await keyring.current(session, user_id)
    sealed = seal(dek, version, data, aad=field_aad(user_id, "attachments", "blob", attachment_id))
    sha256 = hashlib.sha256(sealed).hexdigest()
    key = blob_key(user_id, attachment_id, sha256)
    await asyncio.to_thread(blobs.put, key, sealed)  # S3 blocks: off the event loop
    _removed_unless_committed(session, blobs, key)
    return await _record(
        session, keyring, user_id, attachment_id, sha256,
        name=name, mime=mime, size=len(data), mine=mine, reading=reading,
    )  # fmt: skip


log = logging.getLogger(__name__)
# Deletions of rolled-back bytes still under way, held so none is collected unfinished.
_UNDOING = set[asyncio.Future[None]]()


def _removed_unless_committed(session: AsyncSession, blobs: BlobStore, key: str) -> None:
    """Bytes just written are deleted again when the transaction that is to name them is
    rolled back, whatever fails and wherever: the row's own insert, what the caller does
    next, or the commit (report 29, L5). No row names them then, so nothing else would.
    The rollback runs on the event loop's thread, and an S3 delete blocks: it goes to a
    worker thread, and one that fails is left to the blob sweep (P21)."""
    pending = True

    def undo(_: object, ended: SessionTransaction) -> None:
        nonlocal pending
        if pending and ended.parent is None:  # the whole transaction, not a savepoint in it
            pending = False
            try:
                loop = asyncio.get_running_loop()
            except RuntimeError:  # a session used without a loop
                blobs.delete(key)
                return
            deleting = loop.run_in_executor(None, blobs.delete, key)
            _UNDOING.add(deleting)
            deleting.add_done_callback(_undone)

    def keep(_: object) -> None:
        nonlocal pending
        pending = False

    event.listen(session.sync_session, "after_soft_rollback", undo)
    event.listen(session.sync_session, "after_commit", keep)


def _undone(deleting: asyncio.Future[None]) -> None:
    _UNDOING.discard(deleting)
    if not deleting.cancelled() and (error := deleting.exception()) is not None:
        log.warning("rolled-back bytes were not deleted: %s", type(error).__name__)


async def _record(
    session: AsyncSession, keyring: Keyring, user_id: UUID, attachment_id: UUID, sha256: str,
    *, name: str, mime: str, size: int, mine: bool, reading: Reading,
) -> Stored:  # fmt: skip
    pages, status, hidden = reading.pages, reading.status, reading.hidden
    sealer = Sealer(session, keyring, user_id)
    event_id = None
    if mine and status == "extracted":
        text = "\n\n".join(p.text for p in pages if p.text.strip())[:MAX_EVENT_CHARS]
        event_id = await append_event(
            session, keyring, user_id, source="document", trust="user_direct", text=text
        )
    session.add(
        Attachment(
            id=attachment_id, user_id=user_id, event_id=event_id, mime=mime, size=size,
            pages=len(pages), trust="user_direct" if mine else "external", status=status,
            hidden_chars=hidden, blob_sha256=sha256,
            content=await sealer.seal("attachments", attachment_id, DocumentName(name=name[:200])),
        )
    )  # fmt: skip
    await session.flush()
    for page in pages:
        chunk_id = uuid7()
        session.add(
            DocumentChunk(
                id=chunk_id, user_id=user_id, attachment_id=attachment_id, page=page.number,
                content=await sealer.seal("document_chunks", chunk_id, ChunkText(text=page.text)),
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
    sealed = await asyncio.to_thread(sealed_bytes, blobs, user_id, attachment_id, row.blob_sha256)
    dek = await keyring.get(session, user_id, key_version_of(sealed))
    return open_sealed(dek, sealed, aad=field_aad(user_id, "attachments", "blob", attachment_id))


async def delete_document(
    session: AsyncSession, blobs: BlobStore, user_id: UUID, attachment_id: UUID
) -> list[str] | None:
    """Deletes the row and its chunks; the event it made stays, like a dump. Returns where
    its sealed bytes are kept, every stored copy (one sealed again under a new key leaves the
    older copy beside it), for the caller to delete once the transaction has committed: bytes
    deleted first and a commit that then fails left a row naming a file that was gone
    (report 29, L5). None when there is no such document."""
    row = await session.get(Attachment, attachment_id)
    if row is None:
        return None
    await session.delete(row)
    await session.flush()
    await undone.note(user_id, "document", attachment_id)
    return await asyncio.to_thread(blobs.keys, blob_prefix(user_id, attachment_id))
