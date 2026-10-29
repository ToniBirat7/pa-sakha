from api_harness import Api
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from pa_sakha_api.auth import PROVIDER
from pa_sakha_core.db.accounts import find_identity
from pa_sakha_core.db.keyring import Keyring
from pa_sakha_core.db.reseal import finish, start

Sessions = async_sessionmaker[AsyncSession]


async def test_the_user_starts_checks_and_stops_debug_sharing(api: Api) -> None:
    headers = await api.adult("user_debugging")
    off = (await api.client.get("/v1/me/debug", headers=headers)).json()
    assert off == {
        "sharing_until": None,
        "captures": 0,
        "reads": [],
        "reports": [],
        "report_reads": [],
    }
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


async def test_a_key_rotation_is_listed_for_the_person_it_was_done_for(
    api: Api, sessions: Sessions, rotator: Sessions, keyring: Keyring
) -> None:
    """A-55: only the operator starts a rotation (the job's own database role), and the
    person can see that it happened: when, and whether everything is sealed again yet."""
    headers = await api.adult("user_whose_key_changed")
    other = await api.adult("user_whose_key_did_not")
    said = {"text": "Call the bank on Monday.", "timezone": "Asia/Kathmandu"}
    assert (await api.client.post("/v1/dumps", headers=headers, json=said)).status_code == 202

    async def log(who: dict[str, str]) -> list[dict[str, object]]:
        return (await api.client.get("/v1/me/security", headers=who)).json()["rotations"]

    assert await log(headers) == []
    user = await find_identity(sessions, PROVIDER, "user_whose_key_changed")
    assert user is not None and api.app is not None
    await start(rotator, keyring, user)
    [under_way] = await log(headers)
    assert under_way["finished"] is False
    await finish(rotator, keyring, api.app.state.blobs, user)
    [done] = await log(headers)
    assert done["finished"] is True and done["at"] == under_way["at"]
    assert set(done) == {"at", "finished"}  # nothing of a key, and no version number
    assert await log(other) == []
