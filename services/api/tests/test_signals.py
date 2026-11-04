"""Signals for the improvement loops on request spans (replan step 3.1, ADR 0020): a reported
reply's reason, a refused card, the share of a spoken reply heard, each a category, flag or
number, never the words."""

import json
from datetime import UTC, datetime
from uuid import UUID, uuid7

import httpx2
from api_harness import Api
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from pydantic import BaseModel
from pydantic_ai import Agent
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from workos_fake import FakeWorkos

from pa_sakha_api.app import create_app
from pa_sakha_api.auth import PROVIDER
from pa_sakha_core.agent.guard import Guard
from pa_sakha_core.agent.policy import Session
from pa_sakha_core.agent.quarantine import Quarantine
from pa_sakha_core.agent.tools import user_tools
from pa_sakha_core.chat import MessageContent, said_share
from pa_sakha_core.db.accounts import find_identity
from pa_sakha_core.db.keyring import Keyring
from pa_sakha_core.db.models import Message
from pa_sakha_core.db.session import user_session
from pa_sakha_core.memory.store import Sealer
from pa_sakha_core.settings import Settings

Sessions = async_sessionmaker[AsyncSession]
CANARY = "CANARY-signal-words"
REPLY = f"Sita's birthday is on 6 December, {CANARY}, and she likes cake."
HEARD = "Sita's birthday is on"
AT = datetime(2026, 11, 5, 4, tzinfo=UTC)


class Email(BaseModel):
    subject: str


async def _message(
    sessions: Sessions, keyring: Keyring, user: UUID, role: str, text: str,
    client_id: UUID | None = None,
) -> UUID:  # fmt: skip
    message_id = uuid7()
    async with user_session(sessions, user) as db:
        sealed = await Sealer(db, keyring, user).seal(
            "messages", message_id, MessageContent(text=text)
        )
        db.add(
            Message(id=message_id, user_id=user, role=role, created_at=AT, content=sealed,
                    client_id=client_id)
        )  # fmt: skip
    return message_id


async def test_signals_reach_the_request_spans_and_no_words_do(
    sessions: Sessions, keyring: Keyring
) -> None:
    memory = InMemorySpanExporter()
    workos = FakeWorkos()
    settings = Settings(_env_file=None, environment="test")  # pyright: ignore[reportCallIssue]
    app = create_app(
        settings, sessions=sessions, keyring=keyring, provider=workos, span_exporter=memory,
        run_workflows=False,
    )  # fmt: skip
    try:
        async with (
            app.router.lifespan_context(app),
            httpx2.AsyncClient(transport=httpx2.ASGITransport(app=app), base_url="http://t") as c,
        ):
            headers = await Api(c, workos, app).adult("user_signals")
            user = await find_identity(sessions, PROVIDER, "user_signals")
            assert user is not None
            said = uuid7()
            await _message(sessions, keyring, user, "user", "When is Sita's birthday?", said)
            reply = await _message(sessions, keyring, user, "assistant", REPLY)
            heard = await c.post(f"/v1/chat/{said}/heard", headers=headers, json={"said": HEARD})
            assert heard.status_code == 204
            body = {"reason": "wrong", "note": CANARY}
            reported = await c.post(f"/v1/chat/{reply}/report", headers=headers, json=body)
            assert reported.status_code == 201

            tools = user_tools(sessions, keyring, user, "Asia/Kathmandu")
            q = Quarantine()
            q.put(Email(subject=CANARY))
            session = Session(tools=frozenset(t.name for t in tools))
            guard = Guard(tools, sessions, keyring, user, session)
            await guard.call("add_item", {"title": "$q1.subject", "kind": "task"}, q)
            (card,) = (await c.get("/v1/approvals", headers=headers)).json()
            refusal = {"approve": False, "timezone": "Asia/Kathmandu"}
            refused = await c.post(f"/v1/approvals/{card['id']}", headers=headers, json=refusal)
            assert refused.status_code == 200
    finally:
        Agent.instrument_all(False)

    spans = memory.get_finished_spans()
    dumped = json.dumps([[s.name, dict(s.attributes or {})] for s in spans], default=str)
    assert CANARY not in dumped and "Sita" not in dumped
    by_route = {
        str(a["http.route"]): a
        for s in spans
        if "http.route" in (a := dict(s.attributes or {})) and a.get("http.method") == "POST"
    }
    share = by_route["/v1/chat/{said_id}/heard"]["pa_sakha.heard_share"]
    assert isinstance(share, float) and 0 < share < 1
    assert share == round(said_share(REPLY, HEARD), 2)
    assert by_route["/v1/chat/{message_id}/report"]["pa_sakha.report_reason"] == "wrong"
    assert by_route["/v1/approvals/{approval_id}"]["pa_sakha.approval_refused"] is True
