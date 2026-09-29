from datetime import UTC, datetime
from uuid import UUID

from api_harness import Api
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from pa_sakha_api.auth import PROVIDER
from pa_sakha_core.db.accounts import find_identity
from pa_sakha_core.db.events import append_event
from pa_sakha_core.db.keyring import Keyring
from pa_sakha_core.db.session import user_session
from pa_sakha_core.life import add_life_item
from pa_sakha_core.memory.gate import Candidate, FactContent, Sensitivity
from pa_sakha_core.memory.retrieve import retrieve
from pa_sakha_core.memory.store import remember

Sessions = async_sessionmaker[AsyncSession]
NOW = datetime(2026, 10, 1, 3, 15, tzinfo=UTC)
SAID = "I moved to Pokhara. My sister Sita likes mangoes. Ama has a knee problem."


async def _seed(
    api: Api, sessions: Sessions, keyring: Keyring, subject: str
) -> tuple[dict[str, str], UUID, UUID]:
    headers = await api.adult(subject)
    user = await find_identity(sessions, PROVIDER, subject)
    assert user is not None
    facts: list[tuple[str, str, str, str, Sensitivity, float]] = [
        ("me", "lives in", "Pokhara", "general", "low", 0.95),
        ("Sita", "likes", "mangoes", "family", "low", 0.95),
        ("Ama", "health", "knee problem", "health", "high", 0.95),
    ]
    async with user_session(sessions, user) as session:
        event = await append_event(
            session, keyring, user, source="app", trust="user_direct", text=SAID
        )
        for subject_, predicate, value, domain, sensitivity, confidence in facts:
            content = FactContent(
                subject=subject_,
                predicate=predicate,
                value=value,
                domain=domain,
                sensitivity=sensitivity,
            )
            candidate = Candidate(
                kind="biographical",
                content=content,
                trust="inferred",
                confidence=confidence,
                evidence_event_ids=(event,),
            )
            await remember(session, keyring, user, candidate, actor="extractor")
    return headers, user, event


async def test_the_user_sees_confirms_corrects_and_explains(
    api: Api, sessions: Sessions, keyring: Keyring
) -> None:
    headers, _, event = await _seed(api, sessions, keyring, "user_knows")
    body = (await api.client.get("/v1/memory", headers=headers)).json()
    assert [g["domain"] for g in body["groups"]] == ["family", "general"]
    (pending,) = body["to_confirm"]
    assert (pending["subject"], pending["value"]) == ("Ama", "knee problem")

    confirmed = await api.client.post(f"/v1/memory/facts/{pending['id']}/confirm", headers=headers)
    assert confirmed.status_code == 204
    body = (await api.client.get("/v1/memory", headers=headers)).json()
    assert body["to_confirm"] == [] and "health" in [g["domain"] for g in body["groups"]]

    home = next(f for g in body["groups"] for f in g["facts"] if f["predicate"] == "lives in")
    assert home["subject"] == "you"
    fixed = await api.client.patch(
        f"/v1/memory/facts/{home['id']}", headers=headers, json={"value": "Lalitpur"}
    )
    assert fixed.status_code == 200, fixed.text
    assert (fixed.json()["value"], fixed.json()["trust"]) == ("Lalitpur", "user_direct")
    values = [
        f["value"]
        for g in (await api.client.get("/v1/memory", headers=headers)).json()["groups"]
        for f in g["facts"]
    ]
    assert "Lalitpur" in values and "Pokhara" not in values

    likes = next(f for g in body["groups"] for f in g["facts"] if f["predicate"] == "likes")
    explained = (
        await api.client.get(f"/v1/memory/facts/{likes['id']}/why", headers=headers)
    ).json()
    assert explained["sources"][0]["text"] == SAID
    assert explained["sources"][0]["event_id"] == str(event)
    assert [c["change"] for c in explained["history"]] == ["add"]


async def test_deleting_a_fact_removes_it_from_retrieval(
    api: Api, sessions: Sessions, keyring: Keyring
) -> None:
    headers, user, _ = await _seed(api, sessions, keyring, "user_forgets")
    body = (await api.client.get("/v1/memory", headers=headers)).json()
    likes = next(f for g in body["groups"] for f in g["facts"] if f["predicate"] == "likes")
    async with user_session(sessions, user) as session:
        assert await retrieve(session, keyring, user, "What does Sita like?", mark_used=False)
    gone = await api.client.delete(f"/v1/memory/facts/{likes['id']}", headers=headers)
    assert gone.status_code == 204
    async with user_session(sessions, user) as session:
        assert await retrieve(session, keyring, user, "What does Sita like?", mark_used=False) == []
    why = await api.client.get(f"/v1/memory/facts/{likes['id']}/why", headers=headers)
    assert why.status_code == 404
    again = await api.client.delete(f"/v1/memory/facts/{likes['id']}", headers=headers)
    assert again.status_code == 404


async def test_deleting_a_dump_and_exporting(
    api: Api, sessions: Sessions, keyring: Keyring
) -> None:
    headers, _, event = await _seed(api, sessions, keyring, "user_exports")
    exported = (await api.client.get("/v1/export", headers=headers)).json()
    assert [e["text"] for e in exported["events"]] == [SAID]
    assert len(exported["facts"]) == 3
    markdown = await api.client.get("/v1/export?format=markdown", headers=headers)
    assert markdown.headers["content-type"].startswith("text/markdown")
    assert SAID in markdown.text

    stranger = await api.adult("user_stranger_rights")
    assert (await api.client.delete(f"/v1/dumps/{event}", headers=stranger)).status_code == 404
    assert (await api.client.get("/v1/export", headers=stranger)).json()["events"] == []

    deleted = await api.client.delete(f"/v1/dumps/{event}", headers=headers)
    assert deleted.json() == {"items": 0, "facts": 3, "facts_kept": 0, "people": 2}
    after = (await api.client.get("/v1/export", headers=headers)).json()
    assert after["events"] == [] and after["facts"] == [] and after["entities"] == []
    assert (await api.client.get("/v1/memory", headers=headers)).json() == {
        "groups": [],
        "to_confirm": [],
    }


async def test_compiled_pages_are_served_and_exported(
    api: Api, sessions: Sessions, keyring: Keyring
) -> None:
    headers, _, _ = await _seed(api, sessions, keyring, "user_pages")
    response = await api.client.get("/v1/memory/pages", headers=headers)
    assert response.status_code == 200, response.text
    pages = {p["path"]: p for p in response.json()}
    assert list(pages) == ["core.md", "recent.md", "people/sita.md", "index.md", "log.md"]
    assert pages["core.md"]["markdown"] == "# About you\n\n## Who you are\n- lives in: Pokhara\n"
    assert pages["people/sita.md"]["markdown"] == "# Sita\n\n- likes: mangoes\n"
    assert "knee" not in response.text  # highly sensitive, and pending: never in a page
    exported = (await api.client.get("/v1/export", headers=headers)).json()
    assert [p["path"] for p in exported["pages"]] == list(pages)
    markdown = (await api.client.get("/v1/export?format=markdown", headers=headers)).text
    assert "### people/sita.md\n\n### Sita\n\n- likes: mangoes" in markdown
    stranger = await api.adult("user_no_pages")
    assert [
        p["path"] for p in (await api.client.get("/v1/memory/pages", headers=stranger)).json()
    ] == ["log.md"]


async def test_goal_pages_are_served_and_exported(
    api: Api, sessions: Sessions, keyring: Keyring
) -> None:
    """The web app's memory view lists every page, so the life pages reach it (ADR 0024)."""
    headers = await api.adult("user_goals")
    user = await find_identity(sessions, PROVIDER, "user_goals")
    assert user is not None
    async with user_session(sessions, user) as session:
        goal = await add_life_item(session, keyring, user, "goal", "Finish the thesis",
                                   why="To graduate", now=NOW)  # fmt: skip
        await add_life_item(session, keyring, user, "project", "Chapter 3", parent_id=goal, now=NOW)
    served = await api.client.get("/v1/memory/pages", headers=headers)
    pages = {p["path"]: p for p in served.json()}
    assert list(pages) == ["vision.md", "recent.md", "goals/finish-the-thesis.md", "log.md"]
    assert "## Goals\n- Finish the thesis" in pages["vision.md"]["markdown"]
    assert "## Projects\n- Chapter 3" in pages["goals/finish-the-thesis.md"]["markdown"]
    exported = (await api.client.get("/v1/export", headers=headers)).json()
    assert [p["path"] for p in exported["pages"]] == list(pages)
