from api_harness import Api

KTM = "Asia/Kathmandu"


async def test_upload_list_download_and_delete_a_document(api: Api) -> None:
    headers = await api.adult("user_with_files")
    sent = await api.client.post(
        "/v1/documents",
        headers=headers,
        data={"timezone": KTM, "mine": "false"},
        files={"file": ("invoice.txt", b"Invoice 42: NPR 12,000 due Friday.", "text/plain")},
    )
    assert sent.status_code == 200, sent.text
    body = sent.json()
    assert (body["pages"], body["status"], body["queued"]) == (1, "extracted", False)
    listed = (await api.client.get("/v1/documents", headers=headers)).json()
    assert [(d["name"], d["mine"]) for d in listed] == [("invoice.txt", False)]
    got = await api.client.get(f"/v1/documents/{body['id']}/file", headers=headers)
    assert got.content == b"Invoice 42: NPR 12,000 due Friday."
    assert got.headers["content-disposition"] == 'attachment; filename="invoice.txt"'
    assert got.headers["x-content-type-options"] == "nosniff"
    stranger = await api.adult("user_without_files")
    assert (
        await api.client.get(f"/v1/documents/{body['id']}/file", headers=stranger)
    ).status_code == 404
    gone = await api.client.delete(f"/v1/documents/{body['id']}", headers=headers)
    assert gone.status_code == 204
    assert (await api.client.get("/v1/documents", headers=headers)).json() == []


async def test_a_type_v1_cannot_read_is_refused(api: Api) -> None:
    headers = await api.adult("user_with_a_photo")
    sent = await api.client.post(
        "/v1/documents",
        headers=headers,
        data={"timezone": KTM},
        files={"file": ("photo.png", b"\x89PNG\r\n", "image/png")},
    )
    assert sent.status_code == 415
    assert (await api.client.get("/v1/documents", headers=headers)).json() == []


def _pdf(stream: bytes) -> bytes:
    """A one-page PDF with these drawing instructions (PDFium rebuilds the missing index)."""
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R "
        b"/Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    body = b"".join(b"%d 0 obj\n" % n + o + b"\nendobj\n" for n, o in enumerate(objects, 1))
    return b"%PDF-1.4\n" + body + b"trailer\n<< /Root 1 0 R >>\n%%EOF\n"


async def test_a_pdf_is_read_without_its_hidden_text(api: Api) -> None:
    headers = await api.adult("user_with_a_pdf")
    drawing = (
        b"BT /F1 12 Tf 72 720 Td (Pay the rent on the 5th.) Tj ET "
        b"1 1 1 rg BT /F1 12 Tf 72 700 Td (WHITE) Tj ET"  # white on white: nobody sees it
    )
    sent = await api.client.post(
        "/v1/documents",
        headers=headers,
        data={"timezone": KTM, "mine": "true"},
        files={"file": ("rent.pdf", _pdf(drawing), "application/pdf")},
    )
    assert sent.status_code == 200, sent.text
    body = sent.json()
    assert (body["pages"], body["status"], body["hidden_chars"]) == (1, "extracted", 5)
    assert body["queued"] and body["event_id"]
