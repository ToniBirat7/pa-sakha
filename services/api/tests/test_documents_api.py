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
