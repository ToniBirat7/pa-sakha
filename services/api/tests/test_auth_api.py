import asyncio

import pytest
from api_harness import CONSENT, VERIFIER, Api
from sqlalchemy import event
from workos_fake import access_token

from pa_sakha_api.auth import Claims, KeysUnreachableError


async def test_health(api: Api) -> None:
    response = await api.client.get("/health")
    assert response.json() == {"status": "ok", "environment": "test"}


async def test_authorize_returns_the_provider_url_for_registered_redirects(api: Api) -> None:
    body = {
        "platform": "windows",
        "redirect_uri": "http://127.0.0.1:51234/callback",
        "code_challenge": "c" * 43,
        "state": "s" * 32,
    }
    response = await api.client.post("/v1/auth/native/authorize", json=body)
    assert response.status_code == 200
    assert "code_challenge=" + "c" * 43 in response.json()["url"]
    body["redirect_uri"] = "http://evil.example/callback"
    assert (await api.client.post("/v1/auth/native/authorize", json=body)).status_code == 400


async def test_first_sign_in_creates_an_unconfirmed_account_and_a_device(api: Api) -> None:
    first = await api.sign_in("user_new")
    assert first["adult_confirmed"] is False
    assert api.workos.verifiers == [VERIFIER]
    again = await api.client.post(
        "/v1/auth/native/token",
        json={
            "platform": "android",
            "code": api.workos.issue_code("user_new"),
            "code_verifier": VERIFIER,
            "device_id": first["device_id"],
        },
    )
    assert again.json()["device_id"] == first["device_id"]


async def test_codes_are_single_use(api: Api) -> None:
    code = api.workos.issue_code("user_once")
    body = {"platform": "android", "code": code, "code_verifier": VERIFIER}
    assert (await api.client.post("/v1/auth/native/token", json=body)).status_code == 200
    replay = await api.client.post("/v1/auth/native/token", json=body)
    assert replay.status_code == 401
    assert replay.json()["detail"] == "invalid_grant"


async def test_concurrent_first_sign_ins_share_one_account(api: Api) -> None:
    results = await asyncio.gather(*(api.sign_in("user_race") for _ in range(4)))
    headers = [{"Authorization": f"Bearer {r['access_token']}"} for r in results]
    await api.client.post("/v1/me/adult-confirmation", headers=headers[0], json=CONSENT)
    for h in headers:
        assert (await api.client.get("/v1/me", headers=h)).json() == {"adult_confirmed": True}


async def test_requests_without_a_valid_token_are_refused(api: Api) -> None:
    await api.sign_in("user_known")
    for headers in (
        {},
        {"Authorization": "Bearer garbage"},
        {"Authorization": "Basic dXNlcjpwYXNz"},
        {"Authorization": f"Bearer {access_token('user_known', expires_in=-60)}"},
        {"Authorization": f"Bearer {access_token('user_never_signed_in')}"},
    ):
        response = await api.client.get("/v1/me", headers=headers)
        assert response.status_code == 401
        assert response.headers["www-authenticate"] == "Bearer"


async def test_product_routes_need_the_adult_confirmation(api: Api) -> None:
    tokens = await api.sign_in("user_minor_check")
    headers = {"Authorization": f"Bearer {tokens['access_token']}"}
    event = {"text": "Exam on Friday", "source": "android"}
    blocked = await api.client.post("/v1/events", json=event, headers=headers)
    assert blocked.status_code == 403
    assert blocked.json()["detail"] == "adult_confirmation_required"
    await api.client.post("/v1/me/adult-confirmation", headers=headers, json=CONSENT)
    created = await api.client.post("/v1/events", json=event, headers=headers)
    assert created.status_code == 201
    read = await api.client.get(f"/v1/events/{created.json()['id']}", headers=headers)
    assert read.json()["text"] == "Exam on Friday"


async def test_users_cannot_read_each_others_events(api: Api) -> None:
    alice = await api.adult("user_alice")
    bob = await api.adult("user_bob")
    created = await api.client.post(
        "/v1/events", json={"text": "alice only", "source": "windows"}, headers=alice
    )
    stolen = await api.client.get(f"/v1/events/{created.json()['id']}", headers=bob)
    assert stolen.status_code == 404


async def test_refresh_rotates_tokens_and_retires_the_old_refresh_token(api: Api) -> None:
    tokens = await api.sign_in("user_refresh")
    body = {"refresh_token": tokens["refresh_token"]}
    rotated = await api.client.post("/v1/auth/native/refresh", json=body)
    assert rotated.status_code == 200
    assert rotated.json()["refresh_token"] != tokens["refresh_token"]
    assert (await api.client.post("/v1/auth/native/refresh", json=body)).status_code == 401


async def test_logout_revokes_the_session(api: Api) -> None:
    headers = await api.adult("user_logout")
    assert (await api.client.post("/v1/auth/logout", headers=headers)).status_code == 204
    assert api.workos.revoked == ["session_user_logout"]


async def test_a_request_is_told_to_come_back_when_the_signing_keys_cannot_be_fetched(
    api: Api, monkeypatch: pytest.MonkeyPatch
) -> None:
    headers = await api.adult("user_during_an_outage")

    async def unreachable(access_token: str) -> Claims:
        raise KeysUnreachableError("PyJWKClientConnectionError")

    monkeypatch.setattr(api.workos, "verify", unreachable)
    response = await api.client.get("/v1/me", headers=headers)
    assert response.status_code == 503 and response.headers["retry-after"] == "5"
    monkeypatch.undo()
    assert (await api.client.get("/v1/me", headers=headers)).status_code == 200


async def test_who_is_asking_takes_one_connection(api: Api) -> None:
    """Every signed-in request asks who it is from. Two lookups, each on a connection of its
    own, were a quarter of the API's work under load (the load run, 2026-10-11)."""
    headers = await api.adult("user_asked_often")
    assert api.app is not None
    engine = api.app.state.sessions.kw["bind"].sync_engine
    taken = 0

    def checkout(*_: object) -> None:
        nonlocal taken
        taken += 1

    event.listen(engine, "checkout", checkout)
    try:
        assert (await api.client.get("/v1/me", headers=headers)).status_code == 200
    finally:
        event.remove(engine, "checkout", checkout)
    assert taken == 1
