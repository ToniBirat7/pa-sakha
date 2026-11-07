from api_harness import CONSENT, Api

KTM = "Asia/Kathmandu"


async def test_a_minor_signal_pauses_the_account_until_adulthood_is_confirmed_again(
    api: Api,
) -> None:
    headers = await api.adult("user_maybe_minor")
    turn = await api.client.post(
        "/v1/chat", headers=headers, json={"text": "ma 15 barsa ko hu", "timezone": KTM}
    )
    assert "only for adults" in turn.json()["reply"]
    blocked = await api.client.get("/v1/items", headers=headers)
    assert (blocked.status_code, blocked.json()["detail"]) == (403, "adult_confirmation_required")
    me = (await api.client.get("/v1/me", headers=headers)).json()
    assert me["adult_confirmed"] is False
    again = await api.client.post("/v1/me/adult-confirmation", headers=headers, json=CONSENT)
    assert again.status_code == 204
    assert (await api.client.get("/v1/items", headers=headers)).status_code == 200


async def test_onboarding_with_a_minor_signal_sets_nothing_up(api: Api) -> None:
    headers = await api.adult("user_onboarding_minor")
    answers: dict[str, object] = {"name": "Asha", "role": "I am in class 9"}
    welcome = await api.client.post(
        "/v1/onboarding", headers=headers, json={"answers": answers, "timezone": KTM}
    )
    assert "only for adults" in welcome.json()["message"]
    assert (await api.client.get("/v1/onboarding", headers=headers)).status_code == 403


async def test_a_dump_with_a_minor_signal_is_paused_not_sorted(api: Api) -> None:
    headers = await api.adult("user_dump_minor")
    dump = await api.client.post(
        "/v1/dumps", headers=headers, json={"text": "main 14 saal ka hoon", "timezone": KTM}
    )
    assert (dump.json()["status"], "only for adults" in dump.json()["message"]) == (
        "paused",
        True,
    )
    assert (await api.client.get("/v1/items", headers=headers)).status_code == 403
