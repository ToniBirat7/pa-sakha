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
    stranger = await api.adult("user_not_chatter")
    assert (await api.client.get("/v1/chat", headers=stranger)).json() == []


async def test_chat_input_is_validated(api: Api) -> None:
    headers = await api.adult("user_validated")
    bad_zone = await api.client.post(
        "/v1/chat", headers=headers, json={"text": "hi", "timezone": "Nowhere/Land"}
    )
    empty = await api.client.post("/v1/chat", headers=headers, json={"text": "", "timezone": KTM})
    assert (bad_zone.status_code, empty.status_code) == (422, 422)
