from api_harness import Api

KTM = "Asia/Kathmandu"


async def test_chat_without_provider_keys_saves_and_says_so(api: Api) -> None:
    headers = await api.adult("user_chatter")
    turn = await api.client.post(
        "/v1/chat", headers=headers, json={"text": "Plan my morning", "timezone": KTM}
    )
    assert turn.status_code == 200, turn.text
    body = turn.json()
    assert body["held"] and body["reply"] == "Sakha can't answer right now. Your message is saved."
    assert body["disclosure"] == "Sakha is an AI assistant, not a person."
    crisis = await api.client.post(
        "/v1/chat", headers=headers, json={"text": "मर्न मन छ", "timezone": KTM}
    )
    assert crisis.json()["crisis"] and "1166" in crisis.json()["reply"]
    assert crisis.json()["disclosure"] is None  # once per session
    messages = (await api.client.get("/v1/chat", headers=headers)).json()
    assert [(m["role"], m["crisis"]) for m in messages] == [
        ("user", False),
        ("assistant", False),
        ("user", False),
        ("assistant", True),
    ]
    # The AI notice is read back with the reply that carried it, so a reload keeps it.
    assert [m["disclosure"] for m in messages] == [
        None,
        "Sakha is an AI assistant, not a person.",
        None,
        None,
    ]
    assert all(m["citations"] == [] for m in messages)
    # Read back from the newest: each page is the messages just older than its first one.
    newest = (await api.client.get("/v1/chat?limit=3", headers=headers)).json()
    assert [m["id"] for m in newest] == [m["id"] for m in messages[1:]]
    older = await api.client.get(f"/v1/chat?limit=3&before={newest[0]['id']}", headers=headers)
    assert [m["id"] for m in older.json()] == [messages[0]["id"]]
    oldest = f"/v1/chat?before={messages[0]['id']}"
    assert (await api.client.get(oldest, headers=headers)).json() == []
    stranger = await api.adult("user_not_chatter")
    assert (await api.client.get("/v1/chat", headers=stranger)).json() == []
    # Someone else's message id is no cursor into anything.
    assert (await api.client.get(oldest, headers=stranger)).json() == []


async def test_chat_input_is_validated(api: Api) -> None:
    headers = await api.adult("user_validated")
    bad_zone = await api.client.post(
        "/v1/chat", headers=headers, json={"text": "hi", "timezone": "Nowhere/Land"}
    )
    empty = await api.client.post("/v1/chat", headers=headers, json={"text": "", "timezone": KTM})
    assert (bad_zone.status_code, empty.status_code) == (422, 422)
