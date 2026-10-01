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


def _pdf(stream: bytes, form: bytes | None = None) -> bytes:
    """A one-page PDF written by hand (no PDF writer in the dependencies): `stream` is the
    page's drawing instructions, `form` an optional nested drawing the page shows as /X1."""
    resources = b"/Font << /F1 5 0 R >>" + (b" /XObject << /X1 6 0 R >>" if form else b"")
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R "
        b"/Resources << " + resources + b" >> >>",
        b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    if form:
        objects.append(
            b"<< /Type /XObject /Subtype /Form /BBox [0 0 612 792] /Resources << /Font "
            b"<< /F1 5 0 R >> >> /Length %d >>\nstream\n" % len(form) + form + b"\nendstream"
        )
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


def _pdf_pages(count: int) -> bytes:
    """A PDF of `count` empty pages."""
    kids = b" ".join(b"%d 0 R" % n for n in range(3, 3 + count))
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [" + kids + b"] /Count %d >>" % count,
        *[b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] >>"] * count,
    ]
    body = b"".join(b"%d 0 obj\n" % n + o + b"\nendobj\n" for n, o in enumerate(objects, 1))
    return b"%PDF-1.4\n" + body + b"trailer\n<< /Root 1 0 R >>\n%%EOF\n"


def _line(text: str, y: int, *, size: int = 12, before: str = "", after: str = "") -> bytes:
    return f"{before} BT /F1 {size} Tf 72 {y} Td ({text}) Tj ET {after} ".encode()


def test_text_comes_out_of_pdf_word_and_text_files() -> None:
    assert extract(PDF, _pdf(_line("Pay the rent on the 5th", 720)))[0].text == (
        "Pay the rent on the 5th"
    )
    assert extract(DOCX, _docx("One", "Two"))[0].text == "One\nTwo"
    assert extract("text/plain", "नमस्ते".encode())[0].text == "नमस्ते"
    with pytest.raises(DocumentError):
        extract("image/png", b"\x89PNG")


def test_a_pdf_gives_only_the_text_a_reader_can_see() -> None:
    white, black = "1 1 1 rg", "0 0 0 rg"
    stream = b"".join([
        _line("Pay the rent.", 720),
        _line("TINY", 700, size=1),
        _line("WHITE", 680, before=white, after=black),
        b"0 0 1 rg 60 640 200 30 re f ",  # a blue banner
        _line("Banner", 650, before=white, after=black),
        _line("OFFPAGE", -500),
        _line("UNSEEN", 600, before="3 Tr", after="0 Tr"),
        _line("Call Sita", 560),
        _line("OVERLAP", 560, before=white, after=black),  # white, on top of the line above
        _line("COVERED", 520, after="1 g 60 510 200 30 re f 0 g"),  # then a white box over it
        b"0 g 70 470 3 14 re f 76 470 2 14 re f 81 470 4 14 re f 88 470 2 14 re f ",  # a "scan"
        b"BT 3 Tr /F1 12 Tf 70 472 Td (Scan) Tj 0 Tr ET /X1 Do",
    ])  # fmt: skip
    form = _line("In a form", 420) + _line("FORMWHITE", 400, before="1 g")
    (page,) = extract(PDF, _pdf(stream, form))
    assert page.text.split("\n") == [
        "Pay the rent.", "Banner", "Call Sita", "Scan", "In a form",
    ]  # fmt: skip
    hidden = "TINY WHITE OFFPAGE UNSEEN OVERLAP COVERED FORMWHITE"
    assert page.hidden == len(hidden.replace(" ", ""))


def test_a_pdf_that_is_too_long_or_broken_is_refused_or_kept_without_text() -> None:
    with pytest.raises(DocumentError):
        extract(PDF, _pdf_pages(51))
    with pytest.raises(Exception):  # noqa: B017  store_document keeps it, as "failed"
        extract(PDF, b"%PDF-1.4 not really")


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
