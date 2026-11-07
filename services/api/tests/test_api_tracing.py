import json

import httpx2
from api_harness import CONSENT
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from pydantic_ai import Agent
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from workos_fake import FakeWorkos

from pa_sakha_api.app import create_app
from pa_sakha_core.db.keyring import Keyring
from pa_sakha_core.settings import Settings

CANARY = "CANARY-api-brain-dump"


async def test_request_spans_carry_routes_not_content_or_ids(
    sessions: async_sessionmaker[AsyncSession], keyring: Keyring
) -> None:
    memory = InMemorySpanExporter()
    workos = FakeWorkos()
    settings = Settings(_env_file=None, environment="test")  # pyright: ignore[reportCallIssue]
    app = create_app(
        settings,
        sessions=sessions,
        keyring=keyring,
        provider=workos,
        span_exporter=memory,
        run_workflows=False,
    )
    transport = httpx2.ASGITransport(app=app)
    try:
        async with (
            app.router.lifespan_context(app),
            httpx2.AsyncClient(transport=transport, base_url="http://test") as client,
        ):
            code = workos.issue_code("user_traced")
            body = {"platform": "android", "code": code, "code_verifier": "v" * 43}
            tokens = (await client.post("/v1/auth/native/token", json=body)).json()
            headers = {"Authorization": f"Bearer {tokens['access_token']}"}
            await client.post("/v1/me/adult-confirmation", headers=headers, json=CONSENT)
            event = {"text": CANARY, "source": "android"}
            created = await client.post("/v1/events", json=event, headers=headers)
            event_id = created.json()["id"]
            await client.get(f"/v1/events/{event_id}", headers=headers)
    finally:
        Agent.instrument_all(False)

    spans = memory.get_finished_spans()
    dumped = json.dumps([[s.name, dict(s.attributes or {})] for s in spans], default=str)
    assert CANARY not in dumped
    assert event_id not in dumped and tokens["access_token"] not in dumped
    server = [dict(s.attributes or {}) for s in spans if "http.route" in (s.attributes or {})]
    assert {a["http.route"] for a in server} >= {"/v1/events", "/v1/events/{event_id}"}
    assert all({"http.method", "http.status_code"} <= a.keys() for a in server)
    assert not any(k in a for a in server for k in ("http.target", "http.url", "net.peer.ip"))
