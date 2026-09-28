from api_harness import Api


async def test_the_user_starts_checks_and_stops_debug_sharing(api: Api) -> None:
    headers = await api.adult("user_debugging")
    off = (await api.client.get("/v1/me/debug", headers=headers)).json()
    assert off == {"sharing_until": None, "captures": 0, "reads": []}
    on = await api.client.post("/v1/me/debug", headers=headers, json={"days": 3})
    assert on.status_code == 200 and on.json()["sharing_until"] is not None
    too_long = await api.client.post("/v1/me/debug", headers=headers, json={"days": 30})
    assert too_long.status_code == 422
    stopped = await api.client.delete("/v1/me/debug", headers=headers)
    assert stopped.json() == off


async def test_debug_sharing_needs_an_adult(api: Api) -> None:
    tokens = await api.sign_in("user_not_confirmed")
    headers = {"Authorization": f"Bearer {tokens['access_token']}"}
    assert (await api.client.post("/v1/me/debug", headers=headers, json={})).status_code == 403
