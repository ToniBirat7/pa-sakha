from urllib.parse import parse_qs, urlsplit

import httpx2
from api_harness import CONSENT, Api
from cryptography.fernet import Fernet
from pydantic import SecretStr
from workos_fake import access_token

from pa_sakha_api.web_session import FLOW_COOKIE, SESSION_COOKIE, CookieSealer
from pa_sakha_core.settings import Settings

CSRF = {"X-Pa-Sakha-Csrf": "1"}


async def _sign_in(api: Api, subject: str, next_path: str = "/today") -> httpx2.Response:
    login = await api.client.get("/v1/auth/web/login", params={"next": next_path})
    assert login.status_code == 302
    query = parse_qs(urlsplit(login.headers["location"]).query)
    assert query["redirect_uri"] == ["http://localhost:5173/v1/auth/web/callback"]
    code = api.workos.issue_code(subject)
    return await api.client.get(
        "/v1/auth/web/callback", params={"code": code, "state": query["state"][0]}
    )


async def test_browser_sign_in_sets_a_sealed_cookie_session(api: Api) -> None:
    callback = await _sign_in(api, "user_browser")
    assert callback.status_code == 302
    assert callback.headers["location"] == "http://localhost:5173/today"
    set_cookie = callback.headers.get_list("set-cookie")
    session = next(c for c in set_cookie if c.startswith(f"{SESSION_COOKIE}="))
    assert "HttpOnly" in session and "SameSite=lax" in session
    assert "access" not in session and "user_browser" not in session  # sealed, not readable
    assert (await api.client.get("/v1/me")).json() == {"adult_confirmed": False}
    # Changes need the CSRF header when the cookie is the credential.
    assert (await api.client.post("/v1/me/adult-confirmation", json=CONSENT)).status_code == 403
    assert (
        await api.client.post("/v1/me/adult-confirmation", headers=CSRF, json=CONSENT)
    ).status_code == 204
    assert (await api.client.get("/v1/items")).status_code == 200
    assert (await api.client.post("/v1/auth/logout", headers=CSRF)).status_code == 204
    assert (await api.client.get("/v1/me")).status_code == 401


async def test_the_callback_refuses_a_wrong_state_or_a_replayed_code(api: Api) -> None:
    login = await api.client.get("/v1/auth/web/login")
    state = parse_qs(urlsplit(login.headers["location"]).query)["state"][0]
    code = api.workos.issue_code("user_state")
    wrong = await api.client.get("/v1/auth/web/callback", params={"code": code, "state": "x" * 32})
    assert wrong.status_code == 400
    api.client.cookies.delete(FLOW_COOKIE, path="/v1/auth/web")
    no_flow = await api.client.get("/v1/auth/web/callback", params={"code": code, "state": state})
    assert no_flow.status_code == 400


async def test_next_never_leaves_the_web_app(api: Api) -> None:
    for evil in ("//evil.example/x", "https://evil.example", "/\\evil.example"):
        callback = await _sign_in(api, "user_redirect", evil)
        assert callback.headers["location"] == "http://localhost:5173/"


async def test_an_expired_cookie_session_is_refreshed_in_place(api: Api) -> None:
    await _sign_in(api, "user_refresh")
    assert api.app is not None
    cookies: CookieSealer = api.app.state.cookies
    api.workos.refresh_tokens["refresh_1"] = "user_refresh"
    stale = cookies.seal(
        {"access": access_token("user_refresh", expires_in=-60), "refresh": "refresh_1"}
    )
    api.client.cookies.set(SESSION_COOKIE, stale)
    me = await api.client.get("/v1/me")
    assert me.status_code == 200
    renewed = next(c for c in me.headers.get_list("set-cookie") if c.startswith(SESSION_COOKIE))
    assert renewed and "refresh_1" not in api.workos.refresh_tokens
    api.client.cookies.set(SESSION_COOKIE, stale)  # the old refresh token is spent
    assert (await api.client.get("/v1/me")).status_code == 401


async def test_a_forged_cookie_is_refused(api: Api) -> None:
    api.client.cookies.set(SESSION_COOKIE, "not-a-sealed-cookie")
    assert (await api.client.get("/v1/me")).status_code == 401
    secret = SecretStr(Fernet.generate_key().decode())
    other = CookieSealer(Settings(_env_file=None, environment="test", cookie_secret=secret))  # pyright: ignore[reportCallIssue]
    forged = other.seal({"access": access_token("user_forged"), "refresh": "x"})
    api.client.cookies.set(SESSION_COOKIE, forged)
    assert (await api.client.get("/v1/me")).status_code == 401
