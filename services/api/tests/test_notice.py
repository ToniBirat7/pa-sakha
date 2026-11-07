"""The notice of who reads what, accepted with the 18+ confirmation before anything is
collected (ADR 0039, Nepal's Privacy Act 2075 s.23)."""

import re
from pathlib import Path

from api_harness import CONSENT, Api
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from pa_sakha_api.auth import PROVIDER
from pa_sakha_core.db.accounts import NOTICE_VERSION, confirm_adult, find_identity
from pa_sakha_core.db.models import User
from pa_sakha_core.db.session import user_session

PRIVACY_TS = Path(__file__).parents[3] / "packages" / "ts-core" / "src" / "privacy.ts"


async def _signed_in(api: Api, subject: str) -> dict[str, str]:
    tokens = await api.sign_in(subject)
    return {"Authorization": f"Bearer {tokens['access_token']}"}


async def test_the_gate_needs_the_notice_the_server_has(api: Api) -> None:
    headers = await _signed_in(api, "user_notice")
    confirm = "/v1/me/adult-confirmation"
    assert (await api.client.post(confirm, headers=headers)).status_code == 422
    stale = await api.client.post(confirm, headers=headers, json={"notice_version": 999})
    assert stale.status_code == 409
    assert stale.json()["detail"] == "notice_changed"
    assert (await api.client.get("/v1/me", headers=headers)).json() == {"adult_confirmed": False}
    assert (await api.client.get("/v1/items", headers=headers)).status_code == 403

    assert (await api.client.post(confirm, headers=headers, json=CONSENT)).status_code == 204
    assert (await api.client.get("/v1/me", headers=headers)).json() == {"adult_confirmed": True}
    assert (await api.client.get("/v1/items", headers=headers)).status_code == 200


async def test_an_adult_who_never_saw_the_notice_is_asked_first(
    api: Api, sessions: async_sessionmaker[AsyncSession]
) -> None:
    headers = await _signed_in(api, "user_before_notice")
    user_id = await find_identity(sessions, PROVIDER, "user_before_notice")
    assert user_id is not None
    await confirm_adult(sessions, user_id)  # as accounts confirmed before migration 0067
    assert (await api.client.get("/v1/me", headers=headers)).json() == {"adult_confirmed": False}
    assert (await api.client.get("/v1/items", headers=headers)).status_code == 403

    await api.client.post("/v1/me/adult-confirmation", headers=headers, json=CONSENT)
    async with user_session(sessions, user_id) as session:
        user = await session.get_one(User, user_id)
        assert user.notice_version == NOTICE_VERSION
        assert user.notice_accepted_at is not None


def test_the_apps_show_the_notice_the_server_asks_for() -> None:
    found = re.search(r"export const NOTICE_VERSION = (\d+)", PRIVACY_TS.read_text())
    assert found is not None, "ts-core's privacy.ts exports NOTICE_VERSION"
    assert int(found.group(1)) == NOTICE_VERSION
