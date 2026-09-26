from api_harness import Api

KTM = "Asia/Kathmandu"
ANSWERS = {
    "name": "Birat",
    "role": "shop and study",
    "morning_at": "06:45",
    "evening_at": "21:30",
    "goals": ["Pass the exam"],
    "people": ["Sita, sister"],
    "style": "detailed",
    "weekly_day": "Sunday",
}


async def test_onboarding_end_to_end(api: Api) -> None:
    headers = await api.adult("user_onboarding")
    before = (await api.client.get("/v1/onboarding", headers=headers)).json()
    assert before["done"] is False and len(before["questions"]) == 8
    bad = await api.client.post(
        "/v1/onboarding",
        headers=headers,
        json={"answers": {**ANSWERS, "goals": ["a", "b", "c", "d"]}, "timezone": KTM},
    )
    assert bad.status_code == 422
    done = await api.client.post(
        "/v1/onboarding", headers=headers, json={"answers": ANSWERS, "timezone": KTM}
    )
    assert done.status_code == 200, done.text
    assert done.json()["first_plan"] and not done.json()["crisis"]
    assert (await api.client.get("/v1/onboarding", headers=headers)).json()["done"] is True
    (plan,) = (await api.client.get("/v1/rituals/today", headers=headers)).json()
    assert plan["kind"] == "morning"
    memory = (await api.client.get("/v1/memory", headers=headers)).json()
    values = {f["value"] for g in memory["groups"] for f in g["facts"]}
    assert {"Birat", "Pass the exam", "sister", "detailed"} <= values
    settings = (await api.client.get("/v1/me/settings", headers=headers)).json()
    assert (settings["morning_at"], settings["weekly_day"]) == ("06:45:00", 6)
