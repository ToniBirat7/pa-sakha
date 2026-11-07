"""Sign-in by invitation (ADR 0039): the page, the grant, the exchange, and their refusals."""

from collections.abc import AsyncIterator
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import httpx2
import pytest
from api_harness import CONSENT, VERIFIER, Api
from pydantic import ValidationError
from sqlalchemy import func, text, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from pa_sakha_api.app import create_app
from pa_sakha_core import beta
from pa_sakha_core.db import sign_ins
from pa_sakha_core.db.keyring import Keyring
from pa_sakha_core.db.models import SignIn
from pa_sakha_core.db.session import user_session
from pa_sakha_core.documents import LocalBlobStore
from pa_sakha_core.settings import Settings

Sessions = async_sessionmaker[AsyncSession]
PUBLIC_URL = "https://sakha.example"
MOBILE = "app.pasakha:/oauth/callback"
STATE = "s" * 32


@pytest.fixture
async def invited(
    sessions: Sessions, keyring: Keyring, tmp_path: Path
) -> AsyncIterator[httpx2.AsyncClient]:
    settings = Settings(
        _env_file=None,  # pyright: ignore[reportCallIssue]
        environment="test",
        auth_mode="invite",
        public=True,
        public_url=PUBLIC_URL,
    )
    app = create_app(
        settings, sessions=sessions, keyring=keyring, run_workflows=False,
        blobs=LocalBlobStore(tmp_path),
    )  # fmt: skip
    transport = httpx2.ASGITransport(app=app)
    async with (
        app.router.lifespan_context(app),
        httpx2.AsyncClient(transport=transport, base_url="http://test") as client,
    ):
        yield client


async def _page_url(client: httpx2.AsyncClient) -> str:
    response = await client.post(
        "/v1/auth/native/authorize",
        json={
            "platform": "android",
            "redirect_uri": MOBILE,
            "code_challenge": sign_ins.challenge_of(VERIFIER),
            "state": STATE,
        },
    )
    assert response.status_code == 200, response.text
    return response.json()["url"]


async def _grant(client: httpx2.AsyncClient, code: str) -> httpx2.Response:
    url = urlsplit(await _page_url(client))
    form = {k: v[0] for k, v in parse_qs(url.query).items()} | {"code": code}
    return await client.post(url.path, data=form)


async def _sign_in(client: httpx2.AsyncClient, code: str) -> dict[str, str]:
    granted = await _grant(client, code)
    assert granted.status_code == 303, granted.text
    grant = parse_qs(urlsplit(granted.headers["location"]).query)["code"][0]
    tokens = await client.post(
        "/v1/auth/native/token",
        json={"platform": "android", "code": grant, "code_verifier": VERIFIER},
    )
    assert tokens.status_code == 200, tokens.text
    return tokens.json()


def _bearer(tokens: dict[str, str]) -> dict[str, str]:
    return {"Authorization": f"Bearer {tokens['access_token']}"}


async def test_a_code_signs_a_device_in_once(
    invited: httpx2.AsyncClient, sessions: Sessions, keyring: Keyring
) -> None:
    user_id, code = await beta.invite_new(sessions, keyring)
    page_url = await _page_url(invited)
    assert page_url.startswith(f"{PUBLIC_URL}/v1/auth/invite?")
    page = await invited.get(urlsplit(page_url).path + "?" + urlsplit(page_url).query)
    assert page.status_code == 200
    assert "Enter your invitation code" in page.text
    assert "frame-ancestors 'none'" in page.headers["content-security-policy"]

    granted = await _grant(invited, code)
    location = urlsplit(granted.headers["location"])
    assert f"{location.scheme}:{location.path}" == MOBILE
    query = parse_qs(location.query)
    assert query["state"] == [STATE]
    body = {"platform": "android", "code": query["code"][0], "code_verifier": VERIFIER}
    tokens = await invited.post("/v1/auth/native/token", json=body)
    assert tokens.status_code == 200
    me = await invited.get("/v1/me", headers=_bearer(tokens.json()))
    assert me.json() == {"adult_confirmed": False}

    again = await invited.post("/v1/auth/native/token", json=body)
    assert again.status_code == 401
    used = await _grant(invited, code)
    assert used.status_code == 400
    assert "not right" in used.text
    assert len(await sign_ins.of_user(sessions, user_id)) == 1


async def test_a_grant_needs_the_verifier_its_challenge_came_from(
    invited: httpx2.AsyncClient, sessions: Sessions, keyring: Keyring
) -> None:
    _, code = await beta.invite_new(sessions, keyring)
    granted = await _grant(invited, code)
    grant = parse_qs(urlsplit(granted.headers["location"]).query)["code"][0]
    wrong = {"platform": "android", "code": grant, "code_verifier": "w" * 43}
    assert (await invited.post("/v1/auth/native/token", json=wrong)).status_code == 401


async def test_a_code_typed_loosely_still_works(
    invited: httpx2.AsyncClient, sessions: Sessions, keyring: Keyring
) -> None:
    _, code = await beta.invite_new(sessions, keyring)
    typed = " " + code.replace("-", " ").lower().replace("0", "o").replace("1", "l") + " "
    assert sign_ins.normalise_code(typed) == code
    tokens = await _sign_in(invited, typed)
    assert (await invited.get("/v1/me", headers=_bearer(tokens))).status_code == 200
    assert sign_ins.normalise_code("ABCD") is None
    assert sign_ins.normalise_code("UUUU-UUUU-UUUU") is None


async def test_refresh_rotates_and_the_old_tokens_stop(
    invited: httpx2.AsyncClient, sessions: Sessions, keyring: Keyring
) -> None:
    _, code = await beta.invite_new(sessions, keyring)
    first = await _sign_in(invited, code)
    renewed = await invited.post(
        "/v1/auth/native/refresh", json={"refresh_token": first["refresh_token"]}
    )
    assert renewed.status_code == 200
    second = renewed.json()
    assert (await invited.get("/v1/me", headers=_bearer(second))).status_code == 200
    assert (await invited.get("/v1/me", headers=_bearer(first))).status_code == 401
    replay = await invited.post(
        "/v1/auth/native/refresh", json={"refresh_token": first["refresh_token"]}
    )
    assert replay.status_code == 401


async def test_signing_out_and_revoking_end_a_device(
    invited: httpx2.AsyncClient, sessions: Sessions, keyring: Keyring
) -> None:
    user_id, code = await beta.invite_new(sessions, keyring)
    one = await _sign_in(invited, code)
    await invited.post("/v1/auth/logout", headers=_bearer(one))
    assert (await invited.get("/v1/me", headers=_bearer(one))).status_code == 401

    two = await _sign_in(invited, await beta.invite_existing(sessions, user_id))
    assert await beta.revoke_all(sessions, user_id) == 1
    assert (await invited.get("/v1/me", headers=_bearer(two))).status_code == 401
    refreshed = await invited.post(
        "/v1/auth/native/refresh", json={"refresh_token": two["refresh_token"]}
    )
    assert refreshed.status_code == 401


async def test_an_existing_account_gets_a_code_for_another_device(
    invited: httpx2.AsyncClient, sessions: Sessions, keyring: Keyring
) -> None:
    user_id, code = await beta.invite_new(sessions, keyring)
    phone = await _sign_in(invited, code)
    await invited.post("/v1/me/adult-confirmation", headers=_bearer(phone), json=CONSENT)
    laptop = await _sign_in(invited, await beta.invite_existing(sessions, user_id))
    me = await invited.get("/v1/me", headers=_bearer(laptop))
    assert me.json() == {"adult_confirmed": True}
    with pytest.raises(beta.NoSuchAccountError):
        await beta.invite_existing(sessions, sign_ins.uuid7())


async def test_an_expired_code_is_refused(
    invited: httpx2.AsyncClient, sessions: Sessions, keyring: Keyring
) -> None:
    user_id, code = await beta.invite_new(sessions, keyring)
    async with user_session(sessions, user_id) as session:
        await session.execute(
            update(SignIn)
            .where(SignIn.user_id == user_id)
            .values(code_expires_at=func.now() - text("interval '1 minute'"))
        )
    assert (await _grant(invited, code)).status_code == 400


async def test_the_page_answers_only_in_invite_mode_and_for_our_apps(
    api: Api, invited: httpx2.AsyncClient
) -> None:
    query = {"redirect_uri": MOBILE, "code_challenge": "c" * 43, "state": STATE}
    assert (await api.client.get("/v1/auth/invite", params=query)).status_code == 404
    elsewhere = query | {"redirect_uri": "https://evil.example/callback"}
    assert (await invited.get("/v1/auth/invite", params=elsewhere)).status_code == 400
    assert (
        await invited.post("/v1/auth/invite", data=elsewhere | {"code": "x"})
    ).status_code == 400
    too_big = await invited.post("/v1/auth/invite", content=b"code=" + b"A" * 4096)
    assert too_big.status_code == 413


def test_dev_sign_in_is_refused_when_public() -> None:
    with pytest.raises(ValidationError, match="PA_SAKHA_PUBLIC"):
        Settings(_env_file=None, environment="local", auth_mode="dev", public=True)  # pyright: ignore[reportCallIssue]


async def test_a_public_api_shows_strangers_no_docs_or_schema(invited: httpx2.AsyncClient) -> None:
    for path in ("/docs", "/redoc", "/openapi.json"):
        assert (await invited.get(path)).status_code == 404
    assert (await invited.get("/health")).status_code == 200
