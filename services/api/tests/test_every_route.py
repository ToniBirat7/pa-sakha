"""Every route, read from the app itself, so one added without its sign-in check fails here
(report 29, T7 and T8)."""

import re
from collections.abc import AsyncIterator
from datetime import UTC, date, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4, uuid7

from api_harness import Api
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from pa_sakha_api.auth import PROVIDER
from pa_sakha_core.agent.guard import Guard
from pa_sakha_core.agent.policy import Session
from pa_sakha_core.agent.quarantine import Quarantine
from pa_sakha_core.agent.tools import user_tools
from pa_sakha_core.chat import MessageContent
from pa_sakha_core.db.accounts import find_identity
from pa_sakha_core.db.events import append_event
from pa_sakha_core.db.keyring import Keyring
from pa_sakha_core.db.models import DailyRitual, Episode, Item, Message, Nudge, Question
from pa_sakha_core.db.session import user_session
from pa_sakha_core.debug import report_reply
from pa_sakha_core.documents import store_document
from pa_sakha_core.dump.extract import EpisodeContent, ItemContent
from pa_sakha_core.memory.gate import Candidate, FactContent
from pa_sakha_core.memory.store import Sealer, remember
from pa_sakha_core.questions import QuestionContent
from pa_sakha_core.rituals import RitualContent

Sessions = async_sessionmaker[AsyncSession]


class _ToolArg(BaseModel):
    subject: str


# Reached before anyone has signed in, each for its own reason.
PUBLIC = {
    ("GET", "/health"),
    ("GET", "/ready"),
    ("GET", "/v1/auth/web/login"),
    ("GET", "/v1/auth/web/callback"),
    ("POST", "/v1/auth/native/authorize"),
    ("POST", "/v1/auth/native/token"),
    ("POST", "/v1/auth/native/refresh"),
    ("GET", "/v1/auth/invite"),  # the invitation page (ADR 0039)
    ("POST", "/v1/auth/invite"),
    ("GET", "/v1/legal/{name}"),  # the terms and policies, for anyone (ADR 0039)
    ("POST", "/v1/auth/logout"),  # signing out with no session is not an error
    ("POST", "/v1/webhooks/workos"),  # signed by WorkOS, checked in the route
    ("POST", "/v1/webhooks/google-calendar"),  # carries a channel token, checked in the route
    ("GET", "/v1/connectors/google/callback"),  # Google sends the browser back here
}
STRANGER = {"authorization": "Bearer not-a-token"}
BY_ID = re.compile(r"\{([a-z_]+_id)\}")


def _routes(api: Api) -> list[tuple[str, str]]:
    assert api.app is not None
    paths = api.app.openapi()["paths"]
    return sorted(
        (method.upper(), path)
        for path, methods in paths.items()
        for method in methods
        if method in ("get", "post", "put", "patch", "delete")
    )


def _address(path: str) -> str:
    return re.sub(r"\{[^}]+\}", str(uuid4()), path)


async def test_the_public_routes_are_the_ones_listed(api: Api) -> None:
    routes = set(_routes(api))
    assert len(routes) > 50
    assert routes >= PUBLIC, PUBLIC - routes  # a route that is gone leaves the list


async def test_every_other_route_refuses_someone_who_is_not_signed_in(api: Api) -> None:
    opened: list[str] = []
    for method, path in _routes(api):
        if (method, path) in PUBLIC:
            continue
        for headers in ({}, STRANGER):
            response = await api.client.request(method, _address(path), headers=headers)
            if response.status_code != 401:
                opened.append(f"{method} {path}: {response.status_code}")
    assert not opened, "\n".join(opened)


async def _seed_alice_data(
    api: Api, sessions: Sessions, keyring: Keyring, alice: UUID
) -> dict[str, UUID]:
    assert api.app is not None
    async with user_session(sessions, alice) as session:
        event = await append_event(
            session, keyring, alice, source="app", trust="user_direct", text="Alice secret event"
        )
        item_id = uuid7()
        item_content = await Sealer(session, keyring, alice).seal(
            "items", item_id, ItemContent(title="Alice secret task", quote="Alice secret task")
        )
        session.add(
            Item(
                id=item_id,
                user_id=alice,
                kind="task",
                status="open",
                content=item_content,
            )
        )

        msg_id = uuid7()
        msg_content = await Sealer(session, keyring, alice).seal(
            "messages", msg_id, MessageContent(text="Alice secret message")
        )
        session.add(
            Message(
                id=msg_id,
                user_id=alice,
                role="assistant",
                kind="chat",
                content=msg_content,
            )
        )

        rep_msg_id = uuid7()
        rep_content = await Sealer(session, keyring, alice).seal(
            "messages", rep_msg_id, MessageContent(text="Alice message to report")
        )
        session.add(
            Message(
                id=rep_msg_id,
                user_id=alice,
                role="assistant",
                kind="chat",
                content=rep_content,
            )
        )
        await report_reply(session, keyring, alice, rep_msg_id, "wrong", "Alice secret report note")

        doc = await store_document(
            session,
            keyring,
            api.app.state.blobs,
            alice,
            name="alice_secret.txt",
            mime="text/plain",
            data=b"Alice secret document content",
            mine=True,
        )

        ep_id = uuid7()
        ep_content = await Sealer(session, keyring, alice).seal(
            "episodes", ep_id, EpisodeContent(quote="Alice secret episode quote", feeling="happy")
        )
        session.add(
            Episode(
                id=ep_id,
                user_id=alice,
                day=date(2026, 10, 1),
                source_event_id=event,
                prompt="prompt",
                registry_version=1,
                content=ep_content,
            )
        )

        fact_cand = Candidate(
            kind="biographical",
            content=FactContent(
                subject="me", predicate="secret_fact", value="Alice secret fact value"
            ),
            trust="inferred",
            confidence=0.9,
            evidence_event_ids=(event,),
        )
        rem = await remember(session, keyring, alice, fact_cand, actor="extractor")
        fact_id = rem.fact_id
        assert fact_id is not None

        nudge_id = uuid7()
        session.add(
            Nudge(
                id=nudge_id,
                user_id=alice,
                kind="reminder",
                local_day=date(2026, 10, 1),
                sent_at=datetime.now(UTC),
            )
        )

        ritual_id = uuid7()
        rit_content = await Sealer(session, keyring, alice).seal(
            "rituals",
            ritual_id,
            RitualContent(text="Alice secret ritual text", priorities=[]),
        )
        session.add(
            DailyRitual(
                id=ritual_id,
                user_id=alice,
                kind="morning",
                local_day=date(2026, 10, 1),
                status="sent",
                content=rit_content,
            )
        )

        q_id = uuid7()
        q_content = await Sealer(session, keyring, alice).seal(
            "questions",
            q_id,
            QuestionContent(
                header="Alice Secret Header",
                question="Alice secret question?",
                options=["Option A", "Option B"],
                multi=False,
            ),
        )
        session.add(
            Question(
                id=q_id,
                user_id=alice,
                status="open",
                tainted=False,
                expires_at=datetime.now(UTC) + timedelta(days=1),
                content=q_content,
            )
        )

    tools = user_tools(sessions, keyring, alice, "Asia/Kathmandu")
    q = Quarantine()
    q.put(_ToolArg(subject="Alice secret task"))
    guard = Guard(tools, sessions, keyring, alice, Session(tools=frozenset(t.name for t in tools)))
    pending = await guard.call("add_item", {"title": "$q1.subject", "kind": "task"}, q)
    assert pending.approval_id is not None

    return {
        "event_id": event,
        "item_id": item_id,
        "message_id": msg_id,
        "said_id": msg_id,
        "reported_message_id": rep_msg_id,
        "document_id": doc.attachment_id,
        "episode_id": ep_id,
        "fact_id": fact_id,
        "nudge_id": nudge_id,
        "ritual_id": ritual_id,
        "question_id": q_id,
        "approval_id": pending.approval_id,
    }


VALID_BODIES: dict[tuple[str, str], dict[str, Any]] = {
    ("POST", "/v1/approvals/{approval_id}"): {"approve": True, "timezone": "Asia/Kathmandu"},
    ("POST", "/v1/chat/{message_id}/report"): {"reason": "wrong", "note": "test"},
    ("POST", "/v1/chat/{said_id}/heard"): {"said": "Alice message"},
    ("POST", "/v1/items/{item_id}/snooze"): {"until": "2030-01-01T00:00:00Z"},
    ("PATCH", "/v1/memory/episodes/{episode_id}"): {"feeling": "happy"},
    ("PATCH", "/v1/memory/facts/{fact_id}"): {"value": "Pokhara"},
    ("POST", "/v1/memory/facts/{fact_id}/confirm"): {"deliberate": True},
    ("POST", "/v1/nudges/{nudge_id}"): {"outcome": "acted"},
}


async def test_every_route_refuses_another_persons_ids_and_oversized_bodies(
    api: Api, sessions: Sessions, keyring: Keyring
) -> None:
    bob_headers = await api.adult("bob_sweep_caller")
    await api.adult("alice_sweep_owner")
    alice = await find_identity(sessions, PROVIDER, "alice_sweep_owner")
    assert alice is not None
    alice_ids = await _seed_alice_data(api, sessions, keyring, alice)

    covered: list[str] = []
    faults: list[str] = []

    for method, path in _routes(api):
        route_name = f"{method} {path}"
        covered.append(route_name)

        # 1. Unauthenticated refusal (401)
        if (method, path) not in PUBLIC:
            for no_auth_headers in ({}, STRANGER):
                resp = await api.client.request(method, _address(path), headers=no_auth_headers)
                if resp.status_code != 401:
                    faults.append(f"{route_name} no session gave {resp.status_code}, expected 401")

        # 2. Refusal of another person's IDs (404, never 200 or 403 with her data)
        param_match = BY_ID.search(path)
        if param_match:
            param_name = param_match.group(1)
            alice_id = (
                alice_ids["reported_message_id"]
                if path == "/v1/chat/{message_id}/report" and method == "DELETE"
                else alice_ids[param_name]
            )
            for row_id in (str(alice_id), str(uuid4())):
                addr = BY_ID.sub(row_id, path)
                json_body = VALID_BODIES.get((method, path), {})
                resp = await api.client.request(method, addr, headers=bob_headers, json=json_body)
                if resp.status_code != 404:
                    faults.append(
                        f"{route_name} on foreign id gave {resp.status_code}: {resp.text}"
                    )
                if "Alice secret" in resp.text:
                    faults.append(f"{route_name} leaked Alice's secret data!")

        # 3. Oversized body is refused before reading (413)
        oversized_headers = {**bob_headers, "content-length": str(15 * 1024 * 1024)}
        resp_over = await api.client.request(method, _address(path), headers=oversized_headers)
        if resp_over.status_code != 413:
            faults.append(
                f"{route_name} oversized content-length gave {resp_over.status_code}, expected 413"
            )

    # 4. Streamed chunks exceeding limit are refused with 413 even without Content-Length
    async def _oversized_stream() -> AsyncIterator[bytes]:
        yield b"x" * (600 * 1024)
        yield b"y" * (600 * 1024)

    resp_stream = await api.client.post(
        "/v1/dumps",
        headers={k: v for k, v in bob_headers.items() if k.lower() != "content-length"},
        content=_oversized_stream(),
    )
    if resp_stream.status_code != 413:
        faults.append(f"POST /v1/dumps streaming body gave {resp_stream.status_code}, expected 413")

    # 5. A voice route that takes JSON has the JSON limit, not the recording's
    for json_route in ("/v1/voice/speech", "/v1/voice/timings"):
        two_mb = {**bob_headers, "content-length": str(2 * 1024 * 1024)}
        resp_json = await api.client.post(json_route, headers=two_mb)
        if resp_json.status_code != 413:
            faults.append(f"POST {json_route} 2 MB body gave {resp_json.status_code}, expected 413")

    # Also test body-carried IDs (inbox/later, questions/answers)
    for kind, card_id in (
        ("question", alice_ids["question_id"]),
        ("approval", alice_ids["approval_id"]),
        ("fact", alice_ids["fact_id"]),
    ):
        resp_later = await api.client.post(
            "/v1/inbox/later",
            headers=bob_headers,
            json={"kind": kind, "id": str(card_id)},
        )
        if resp_later.status_code != 404:
            faults.append(f"POST /v1/inbox/later for {kind} gave {resp_later.status_code}")

    resp_answer = await api.client.post(
        "/v1/questions/answers",
        headers=bob_headers,
        json={
            "answers": [{"id": str(alice_ids["question_id"]), "chosen": ["Option A"]}],
            "timezone": "Asia/Kathmandu",
        },
    )
    if "Alice secret" in resp_answer.text or resp_answer.json() != {"turn": None}:
        faults.append(f"POST /v1/questions/answers leaked Alice's data: {resp_answer.text}")

    assert not faults, "\n".join(faults)
    # The test dynamically covered every single route exposed in OpenAPI.
    assert len(covered) == len(_routes(api))
    assert len(covered) >= 55
