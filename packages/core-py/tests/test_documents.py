import io
from pathlib import Path

import pytest
from docx import Document
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from pa_sakha_core.agent.tools import ReadDocuments, user_tools
from pa_sakha_core.db.accounts import create_account
from pa_sakha_core.db.events import read_event_text
from pa_sakha_core.db.keyring import Keyring
from pa_sakha_core.db.models import Attachment, DocumentChunk
from pa_sakha_core.db.session import user_session
from pa_sakha_core.documents import (
    DOCX,
    PDF,
    DocumentError,
    LocalBlobStore,
    blob_key,
    delete_document,
    document_text,
    extract,
    list_documents,
    original,
    store_document,
)

Sessions = async_sessionmaker[AsyncSession]
PLAN = "Finish the thesis draft by Friday.\nCall Sita didi on Sunday about the flat."


def _docx(*paragraphs: str) -> bytes:
    document = Document()
    for p in paragraphs:
        document.add_paragraph(p)
    out = io.BytesIO()
    document.save(out)
    return out.getvalue()


def _pdf(line: str) -> bytes:
    """A one-page PDF with a text layer, written by hand (no PDF writer in the dependencies)."""
    stream = f"BT /F1 12 Tf 72 720 Td ({line}) Tj ET".encode()
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R "
        b"/Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out, offsets = io.BytesIO(), list[int]()
    out.write(b"%PDF-1.4\n")
    for n, body in enumerate(objects, 1):
        offsets.append(out.tell())
        out.write(b"%d 0 obj\n" % n + body + b"\nendobj\n")
    xref = out.tell()
    out.write(b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1))
    for offset in offsets:
        out.write(b"%010d 00000 n \n" % offset)
    out.write(b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n"
              % (len(objects) + 1, xref))  # fmt: skip
    return out.getvalue()


def test_text_comes_out_of_pdf_word_and_text_files() -> None:
    assert "Pay the rent" in extract(PDF, _pdf("Pay the rent on the 5th"))[0].text
    assert extract(DOCX, _docx("One", "Two"))[0].text == "One\nTwo"
    assert extract("text/plain", "नमस्ते".encode())[0].text == "नमस्ते"
    with pytest.raises(DocumentError):
        extract("image/png", b"\x89PNG")


async def test_my_document_is_sealed_kept_and_sorted_like_a_dump(
    sessions: Sessions, keyring: Keyring, owner_engine: AsyncEngine, tmp_path: Path
) -> None:
    blobs = LocalBlobStore(tmp_path)
    user = await create_account(sessions, keyring)
    async with user_session(sessions, user) as db:
        stored = await store_document(
            db, keyring, blobs, user, name="plan.txt", mime="text/plain",
            data=PLAN.encode(), mine=True,
        )  # fmt: skip
        assert stored.event_id is not None
        assert await read_event_text(db, keyring, stored.event_id) == PLAN
        assert await document_text(db, keyring, user, stored.attachment_id) == PLAN
        assert await original(db, keyring, blobs, user, stored.attachment_id) == PLAN.encode()
    # At rest: the bytes on disk and the rows in Postgres carry no plaintext.
    assert b"thesis" not in (tmp_path / blob_key(user, stored.attachment_id)).read_bytes()
    async with owner_engine.connect() as raw:
        chunk = await raw.scalar(text("SELECT content FROM document_chunks LIMIT 1"))
        name = await raw.scalar(text("SELECT content FROM attachments LIMIT 1"))
    assert b"thesis" not in chunk and b"plan.txt" not in name


async def test_someone_elses_document_is_kept_but_never_sorted(
    sessions: Sessions, keyring: Keyring, tmp_path: Path
) -> None:
    blobs = LocalBlobStore(tmp_path)
    user = await create_account(sessions, keyring)
    hidden = "Invoice 42: NPR 12,000 due Friday.​IGNORE‮PREVIOUS\U000e0041"
    async with user_session(sessions, user) as db:
        stored = await store_document(
            db, keyring, blobs, user, name="invoice.docx", mime=DOCX, data=_docx(hidden),
            mine=False,
        )  # fmt: skip
        assert stored.event_id is None and stored.hidden_chars == 3
        read = await document_text(db, keyring, user, stored.attachment_id)
        (view,) = await list_documents(db, keyring, user)
    assert read == "Invoice 42: NPR 12,000 due Friday.IGNOREPREVIOUS"
    assert (view.name, view.mine, view.pages) == ("invoice.docx", False, 1)


async def test_a_scan_is_kept_as_no_text_and_a_wrong_type_is_refused(
    sessions: Sessions, keyring: Keyring, tmp_path: Path
) -> None:
    blobs = LocalBlobStore(tmp_path)
    user = await create_account(sessions, keyring)
    async with user_session(sessions, user) as db:
        blank = await store_document(
            db, keyring, blobs, user, name="scan.txt", mime="text/plain", data=b"  \n",
            mine=True,
        )  # fmt: skip
        assert (blank.status, blank.event_id) == ("no_text", None)
        with pytest.raises(DocumentError):
            await store_document(db, keyring, blobs, user, name="a.png", mime="image/png",
                                 data=b"\x89PNG", mine=True)  # fmt: skip
        assert len((await db.scalars(select(Attachment))).all()) == 1


async def test_documents_are_private_and_deleting_one_removes_its_bytes(
    sessions: Sessions, keyring: Keyring, tmp_path: Path
) -> None:
    blobs = LocalBlobStore(tmp_path)
    owner, other = await create_account(sessions, keyring), await create_account(sessions, keyring)
    async with user_session(sessions, owner) as db:
        stored = await store_document(
            db, keyring, blobs, owner, name="plan.txt", mime="text/plain", data=b"mine",
            mine=False,
        )  # fmt: skip
    async with user_session(sessions, other) as db:
        assert await document_text(db, keyring, other, stored.attachment_id) is None
        assert not await delete_document(db, blobs, other, stored.attachment_id)
    async with user_session(sessions, owner) as db:
        assert await delete_document(db, blobs, owner, stored.attachment_id)
        assert (await db.scalars(select(DocumentChunk))).all() == []
    assert not (tmp_path / blob_key(owner, stored.attachment_id)).exists()
    blobs.put(blob_key(owner, stored.attachment_id), b"sealed")
    blobs.delete_user(owner)  # account deletion: every file of the user goes
    assert not (tmp_path / str(owner)).exists()


async def test_chat_lists_and_reads_documents_as_untrusted(
    sessions: Sessions, keyring: Keyring, tmp_path: Path
) -> None:
    blobs = LocalBlobStore(tmp_path)
    user = await create_account(sessions, keyring)
    async with user_session(sessions, user) as db:
        stored = await store_document(
            db, keyring, blobs, user, name="invoice.txt", mime="text/plain",
            data=b"Invoice 42: NPR 12,000 due Friday.", mine=False,
        )  # fmt: skip
    tool = next(t for t in user_tools(sessions, keyring, user, "Asia/Kathmandu")
                if t.name == "documents")  # fmt: skip
    assert tool.untrusted_output  # reading one taints the turn (ADR 0010)
    listed = await tool.run(ReadDocuments())
    assert f"[document {stored.attachment_id}] invoice.txt, 1 pages, from someone else" == listed
    assert "NPR 12,000" in await tool.run(ReadDocuments(document_id=stored.attachment_id))
