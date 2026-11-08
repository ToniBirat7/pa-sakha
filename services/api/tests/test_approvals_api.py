from api_harness import Api
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from pa_sakha_api.auth import PROVIDER
from pa_sakha_api.routes.approvals import PAUSED
from pa_sakha_core.agent.guard import Guard
from pa_sakha_core.agent.policy import Session
from pa_sakha_core.agent.quarantine import Quarantine
from pa_sakha_core.agent.tools import user_tools
from pa_sakha_core.db.accounts import find_identity
from pa_sakha_core.db.keyring import Keyring

Sessions = async_sessionmaker[AsyncSession]


class Email(BaseModel):
    subject: str


async def test_an_approval_card_shows_the_exact_call_and_runs_only_on_approval(
    api: Api, sessions: Sessions, keyring: Keyring
) -> None:
    headers = await api.adult("user_approver")
    user = await find_identity(sessions, PROVIDER, "user_approver")
    assert user is not None
    tools = user_tools(sessions, keyring, user, "Asia/Kathmandu")
    q = Quarantine()
    q.put(Email(subject="Pay the plumber"))
    guard = Guard(tools, sessions, keyring, user, Session(tools=frozenset(t.name for t in tools)))
    pending = await guard.call("add_item", {"title": "$q1.subject", "kind": "task"}, q)
    assert pending.status == "pending"

    (card,) = (await api.client.get("/v1/approvals", headers=headers)).json()
    assert card["tool"] == "add_item" and card["args"]["title"] == "Pay the plumber"
    assert card["provenance"] == {"title": "untrusted", "kind": "user"} and card["tainted"]
    assert card["names"] == {}  # no argument is an id
    assert (await api.client.get("/v1/items", headers=headers)).json() == []

    stranger = await api.adult("user_not_approver")
    body = {"approve": True, "timezone": "Asia/Kathmandu"}
    other = await api.client.post(f"/v1/approvals/{card['id']}", headers=stranger, json=body)
    assert other.status_code == 404
    decided = await api.client.post(f"/v1/approvals/{card['id']}", headers=headers, json=body)
    assert decided.json()["status"] == "executed"
    titles = [i["title"] for i in (await api.client.get("/v1/items", headers=headers)).json()]
    assert titles == ["Pay the plumber"]
    assert (await api.client.get("/v1/approvals", headers=headers)).json() == []
    trail = (await api.client.get("/v1/audit", headers=headers)).json()
    assert [(a["outcome"], a["approver"]) for a in trail] == [
        ("executed", "user"),
        ("pending", "policy"),
    ]
    assert (await api.client.get("/v1/audit", headers=stranger)).json() == []
    # The log grows for as long as the account lives: it is read newest first, with a limit.
    newest = (await api.client.get("/v1/audit?limit=1", headers=headers)).json()
    assert [a["outcome"] for a in newest] == ["executed"]
    assert (await api.client.get("/v1/audit?limit=0", headers=headers)).status_code == 422
    assert (await api.client.get("/v1/audit?limit=501", headers=headers)).status_code == 422


async def test_a_card_waits_while_actions_are_paused_after_a_crisis(
    api: Api, sessions: Sessions, keyring: Keyring
) -> None:
    headers = await api.adult("user_in_crisis")
    user = await find_identity(sessions, PROVIDER, "user_in_crisis")
    assert user is not None
    tools = user_tools(sessions, keyring, user, "Asia/Kathmandu")
    q = Quarantine()
    q.put(Email(subject="Pay the plumber"))
    guard = Guard(tools, sessions, keyring, user, Session(tools=frozenset(t.name for t in tools)))
    assert (await guard.call("add_item", {"title": "$q1.subject"}, q)).status == "pending"
    crisis = await api.client.post(
        "/v1/chat", headers=headers, json={"text": "मर्न मन छ", "timezone": "Asia/Kathmandu"}
    )
    assert crisis.json()["crisis"]
    (card,) = (await api.client.get("/v1/approvals", headers=headers)).json()
    body = {"approve": True, "timezone": "Asia/Kathmandu"}
    decided = await api.client.post(f"/v1/approvals/{card['id']}", headers=headers, json=body)
    assert decided.json() == {"status": "pending", "reason": PAUSED, "result": None}
    assert (await api.client.get("/v1/items", headers=headers)).json() == []
    assert len((await api.client.get("/v1/approvals", headers=headers)).json()) == 1
    body["approve"] = False
    refused = await api.client.post(f"/v1/approvals/{card['id']}", headers=headers, json=body)
    assert refused.json()["status"] == "denied"
