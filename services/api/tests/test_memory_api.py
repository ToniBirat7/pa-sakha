from datetime import UTC, date, datetime
from uuid import UUID, uuid7

from api_harness import Api
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from pa_sakha_api.auth import PROVIDER
from pa_sakha_api.routes.memory import NOT_KEPT
from pa_sakha_core.db.accounts import find_identity
from pa_sakha_core.db.events import append_event
from pa_sakha_core.db.keyring import Keyring
from pa_sakha_core.db.models import Episode, Trust
from pa_sakha_core.db.session import user_session
from pa_sakha_core.dump.extract import EpisodeContent
from pa_sakha_core.life import add_life_item
from pa_sakha_core.memory.gate import Area, Candidate, FactContent, Sensitivity
from pa_sakha_core.memory.retrieve import retrieve
from pa_sakha_core.memory.store import Sealer, remember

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


async def test_memory_list_caps_each_domain_and_pages_only_its_facts(
    api: Api, sessions: Sessions, keyring: Keyring
) -> None:
    headers = await api.adult("user_memory_pages")
    user = await find_identity(sessions, PROVIDER, "user_memory_pages")
    assert user is not None
    async with user_session(sessions, user) as session:
        for n in range(52):
            candidate = Candidate(
                kind="biographical",
                content=FactContent(
                    subject="me", predicate=f"likes {n}", value=f"value {n}", domain="general"
                ),
                trust="user_direct",
                confidence=0.95,
            )
            await remember(session, keyring, user, candidate, actor="user")
        await remember(
            session,
            keyring,
            user,
            Candidate(
                kind="biographical",
                content=FactContent(
                    subject="me", predicate="works at", value="Office", domain="work"
                ),
                trust="user_direct",
                confidence=0.95,
            ),
            actor="user",
        )
        await remember(
            session,
            keyring,
            user,
            Candidate(
                kind="biographical",
                content=FactContent(
                    subject="me", predicate="may prefer", value="tea", domain="general"
                ),
                trust="inferred",
                confidence=0.5,
            ),
            actor="extractor",
        )

    default = (await api.client.get("/v1/memory", headers=headers)).json()
    assert [(g["domain"], g["total"]) for g in default["groups"]] == [("general", 52), ("work", 1)]
    assert len(default["groups"][0]["facts"]) == 50
    assert len(default["to_confirm"]) == 1
    capped = (await api.client.get("/v1/memory?per_domain=2", headers=headers)).json()
    general, work = capped["groups"]
    assert (general["total"], len(general["facts"])) == (52, 2)
    assert (work["total"], len(work["facts"])) == (1, 1)
    assert [f["value"] for f in general["facts"]] == ["value 51", "value 50"]
    assert capped["to_confirm"] == default["to_confirm"]

    async def page(offset: int, limit: int) -> list[dict[str, object]]:
        response = await api.client.get(
            "/v1/memory/facts",
            headers=headers,
            params={"domain": "general", "offset": offset, "limit": limit},
        )
        assert response.status_code == 200, response.text
        return response.json()

    assert [f["value"] for f in await page(0, 2)] == ["value 51", "value 50"]
    assert [f["value"] for f in await page(2, 2)] == ["value 49", "value 48"]
    assert [f["value"] for f in await page(51, 2)] == ["value 0"]
    assert await page(52, 2) == []
    assert (
        await api.client.get("/v1/memory/facts", headers=headers, params={"domain": "unknown"})
    ).json() == []
    stranger = await api.adult("user_memory_pages_stranger")
    assert (
        await api.client.get("/v1/memory/facts", headers=stranger, params={"domain": "general"})
    ).json() == []
    for path in (
        "/v1/memory?per_domain=0",
        "/v1/memory?per_domain=501",
        "/v1/memory/facts?domain=general&offset=-1",
        "/v1/memory/facts?domain=general&limit=0",
        "/v1/memory/facts?domain=general&limit=501",
        "/v1/memory/facts",
    ):
        assert (await api.client.get(path, headers=headers)).status_code == 422


async def test_a_value_against_what_sakha_holds_waits_beside_it(
    api: Api, sessions: Sessions, keyring: Keyring
) -> None:
    """A-62: a weaker value against a told one is put to the person with the one it would
    replace; keeping the old forgets the new, keeping the new replaces the old."""
    headers = await api.adult("user_in_two_minds")
    user = await find_identity(sessions, PROVIDER, "user_in_two_minds")
    assert user is not None

    async def told(value: str, trust: Trust) -> None:
        content = FactContent(subject="me", predicate="lives in", value=value)
        candidate = Candidate(
            kind="biographical",
            content=content,
            trust=trust,
            confidence=0.95,
        )
        async with user_session(sessions, user) as session:
            await remember(session, keyring, user, candidate, actor="extractor")

    async def lives_in() -> list[str]:
        body = (await api.client.get("/v1/memory", headers=headers)).json()
        return [f["value"] for g in body["groups"] for f in g["facts"]]

    await told("Pokhara", "user_direct")
    for value in ("Butwal", "Dharan"):
        await told(value, "inferred")
    body = (await api.client.get("/v1/memory", headers=headers)).json()
    assert [(f["value"], f["status"], f["replaces"]) for f in body["to_confirm"]] == [
        ("Dharan", "conflict", "Pokhara"),
        ("Butwal", "conflict", "Pokhara"),
    ]
    assert await lives_in() == ["Pokhara"]
    inbox = (await api.client.get("/v1/inbox", headers=headers)).json()
    assert len(inbox["to_confirm"]) == 2
    dharan, butwal = (f["id"] for f in body["to_confirm"])

    kept_old = await api.client.delete(f"/v1/memory/facts/{dharan}", headers=headers)
    assert kept_old.status_code == 204 and await lives_in() == ["Pokhara"]
    kept_new = await api.client.post(f"/v1/memory/facts/{butwal}/confirm", headers=headers)
    assert kept_new.status_code == 204 and await lives_in() == ["Butwal"]
    assert (await api.client.get("/v1/inbox", headers=headers)).json()["to_confirm"] == []


async def test_the_user_sees_confirms_corrects_and_explains(
    api: Api, sessions: Sessions, keyring: Keyring
) -> None:
    headers, _, event = await _seed(api, sessions, keyring, "user_knows")
    body = (await api.client.get("/v1/memory", headers=headers)).json()
    assert [g["domain"] for g in body["groups"]] == ["family", "general"]
    (pending,) = body["to_confirm"]
    assert (pending["subject"], pending["value"]) == ("Ama", "knee problem")

    # A health fact is never confirmed with one tap: the second step sends `deliberate` (A-61).
    url = f"/v1/memory/facts/{pending['id']}/confirm"
    assert (await api.client.post(url, headers=headers)).status_code == 422
    confirmed = await api.client.post(url, headers=headers, json={"deliberate": True})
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
    # A value memory does not keep is refused as such, not as a fact that is not there.
    lalitpur = fixed.json()["id"]
    chatter = await api.client.patch(
        f"/v1/memory/facts/{lalitpur}", headers=headers, json={"value": "home as the topic"}
    )
    assert chatter.status_code == 422, chatter.text
    assert chatter.json()["detail"] == NOT_KEPT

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
    assert pages["core.md"]["line_ids"] == [None, None, None, pages["core.md"]["cites"][0]]
    assert pages["people/sita.md"]["markdown"] == "# Sita\n\n- likes: mangoes\n"
    assert pages["people/sita.md"]["line_ids"] == [None, None, pages["people/sita.md"]["cites"][0]]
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


async def test_the_coverage_map_says_what_is_seen_told_and_not_seen(
    api: Api, sessions: Sessions, keyring: Keyring
) -> None:
    headers = await api.adult("user_covered")
    empty = (await api.client.get("/v1/memory/coverage", headers=headers)).json()
    by_area = {line["area"]: line for line in empty}
    assert {line["state"] for line in empty} == {"not_seen"}  # nothing told, nothing assumed
    assert by_area["Calendar"]["says"] == "Not connected. I know only the dates you tell me."
    assert by_area["About you"]["says"] == "You have told me nothing else about yourself yet."
    assert "never read your screen" in by_area["Other apps and notifications"]["says"]
    for area in ("Messages and calls", "Social media", "Money", "Location", "Work", "Health"):
        assert by_area[area]["state"] == "not_seen"
    assert by_area["Money"]["says"].startswith("I do not see your bank, wallet or card.")

    user = await find_identity(sessions, PROVIDER, "user_covered")
    assert user is not None
    async with user_session(sessions, user) as db:
        told_so_far: tuple[tuple[str, str, str, Area, Sensitivity, float], ...] = (
            ("me", "works at", "Nepa Wholesale", "work", "low", 1.0),
            ("me", "takes", "thyroid medicine", "health", "high", 1.0),
            ("me", "owes the bank", "a loan of 4 lakh", "money", "high", 1.0),
            ("me", "name", "Asha", "other", "low", 1.0),
            ("me", "fasts on", "Ekadashi", "community", "low", 1.0),
            ("me", "looks after", "Buwa on weekends", "relationships", "low", 1.0),
            ("Sita", "is", "my sister", "home", "low", 1.0),
            ("me", "may prefer", "mornings", "other", "low", 0.5),
        )
        for subject, predicate, value, area, sensitivity, confidence in told_so_far:
            content = FactContent(
                subject=subject,
                predicate=predicate,
                value=value,
                domain=area,
                sensitivity=sensitivity,
            )
            direct = confidence == 1.0
            await remember(
                db, keyring, user,
                Candidate(kind="biographical", content=content,
                          trust="user_direct" if direct else "inferred", confidence=confidence),
                actor="user" if direct else "system",
            )  # fmt: skip
        await add_life_item(db, keyring, user, "goal", "Finish the thesis", now=datetime.now(UTC))
    told = {
        line["area"]: line
        for line in (await api.client.get("/v1/memory/coverage", headers=headers)).json()
    }
    assert told["People"]["says"] == "1 person you told me about."
    assert told["Goals and projects"]["says"] == "1 goal."
    assert told["Work"]["state"] == "told" and told["Work"]["says"] == "1 thing you told me."
    assert told["Health"]["says"] == (
        "1 thing you told me, which I keep out of anything written for someone else."
    )
    assert told["Money"]["says"].endswith("I do not see your bank, wallet or card.")
    assert told["Family and relationships"]["says"] == "1 thing you told me."
    assert told["Faith, festivals and community"]["says"] == (
        "1 thing you told me, which I keep out of anything written for someone else."
    )
    # Someone else's home is not the person's own: nothing is assumed about theirs.
    assert told["Home"]["state"] == told["Learning"]["state"] == "not_seen"
    about = told["About you"]
    assert about["state"] == "told" and about["as_of"]
    assert about["says"] == (
        "1 other thing you told me about yourself; 1 thing I read from what you said and have "
        "not confirmed with you."
    )
    assert not any(w in str(told) for w in ("thyroid", "lakh", "Ekadashi"))  # counted, never named
    stranger = await api.adult("user_not_covered")
    theirs = (await api.client.get("/v1/memory/coverage", headers=stranger)).json()
    assert {line["state"] for line in theirs} == {"not_seen"}


TOLD = "Went to Bandipur with Sita didi, felt really happy. Paid the rent. So tired."


async def _told(
    sessions: Sessions, keyring: Keyring, user: UUID, days: list[tuple[str, str]]
) -> UUID:
    """One capture and an episode for each (day, quote) of it, as the sort would store them."""
    async with user_session(sessions, user) as session:
        event = await append_event(
            session, keyring, user, source="app", trust="user_direct", text=TOLD
        )
        sealer = Sealer(session, keyring, user)
        for day, quote in days:
            row = uuid7()
            kept = EpisodeContent(quote=quote, people=["Sita didi"], feeling="really happy")
            session.add(
                Episode(
                    id=row,
                    user_id=user,
                    source_event_id=event,
                    day=date.fromisoformat(day),
                    content=await sealer.seal("episodes", row, kept),
                )
            )
    return event


async def test_the_user_sees_corrects_and_deletes_what_was_kept_from_their_days(
    api: Api, sessions: Sessions, keyring: Keyring
) -> None:
    headers = await api.adult("user_with_days")
    user = await find_identity(sessions, PROVIDER, "user_with_days")
    assert user is not None
    event = await _told(
        sessions,
        keyring,
        user,
        [("2026-10-01", "Paid the rent."), ("2026-10-12", "Went to Bandipur with Sita didi")],
    )
    listed = (await api.client.get("/v1/memory/episodes", headers=headers)).json()
    assert [(e["day"], e["quote"]) for e in listed] == [
        ("2026-10-12", "Went to Bandipur with Sita didi"),
        ("2026-10-01", "Paid the rent."),
    ]
    trip, rent = listed
    assert (trip["people"], trip["feeling"], trip["sensitivity"]) == (
        ["Sita didi"],
        "really happy",
        "low",
    )
    assert trip["source_event_id"] == str(event)
    span = {"since": "2026-10-02", "until": "2026-10-12"}
    within = await api.client.get("/v1/memory/episodes", headers=headers, params=span)
    assert [e["id"] for e in within.json()] == [trip["id"]]

    # The day, the names and the feeling are theirs to correct; their own words stay as said.
    address = f"/v1/memory/episodes/{trip['id']}"
    change = {"day": "2026-10-11", "people": ["Sita didi", "Hari"], "feeling": None}
    fixed = (await api.client.patch(address, headers=headers, json=change)).json()
    assert (fixed["day"], fixed["people"], fixed["feeling"], fixed["quote"]) == (
        "2026-10-11",
        ["Sita didi", "Hari"],
        None,
        trip["quote"],
    )
    # What is left out is left alone, and a feeling about health makes it private.
    felt = {"feeling": "worried about my blood pressure"}
    private = (await api.client.patch(address, headers=headers, json=felt)).json()
    assert (private["day"], private["people"], private["sensitivity"]) == (
        "2026-10-11",
        ["Sita didi", "Hari"],
        "high",
    )
    # A day still ahead is a plan, and other words are not theirs to put in its mouth.
    ahead = await api.client.patch(address, headers=headers, json={"day": "2999-01-01"})
    reworded = await api.client.patch(address, headers=headers, json={"quote": "Went to Goa"})
    assert (ahead.status_code, reworded.status_code) == (422, 422)

    exported = (await api.client.get("/v1/export", headers=headers)).json()
    assert [e["quote"] for e in exported["episodes"]] == [rent["quote"], trip["quote"]]
    readable = await api.client.get("/v1/export", headers=headers, params={"format": "markdown"})
    assert "- 2026-10-01: Paid the rent." in readable.text

    gone = await api.client.delete(f"/v1/memory/episodes/{rent['id']}", headers=headers)
    again = await api.client.delete(f"/v1/memory/episodes/{rent['id']}", headers=headers)
    assert (gone.status_code, again.status_code) == (204, 404)
    left = (await api.client.get("/v1/memory/episodes", headers=headers)).json()
    assert [e["id"] for e in left] == [trip["id"]]
    # The capture is still theirs: only what was kept from it is gone.
    assert (await api.client.get(f"/v1/dumps/{event}", headers=headers)).status_code == 200


async def test_the_days_come_a_page_at_a_time_with_none_skipped_or_repeated(
    api: Api, sessions: Sessions, keyring: Keyring
) -> None:
    headers = await api.adult("user_with_many_days")
    user = await find_identity(sessions, PROVIDER, "user_with_many_days")
    assert user is not None
    days = ["2026-10-03"] * 3 + ["2026-10-02"] * 2 + ["2026-10-01"] * 2
    await _told(sessions, keyring, user, [(day, f"day {n}") for n, day in enumerate(days)])
    whole = (await api.client.get("/v1/memory/episodes", headers=headers)).json()
    pages: list[list[dict[str, str]]] = []
    params: dict[str, str | int] = {"limit": 2}
    for _ in range(len(days)):  # a cursor that did not move would page for ever
        page = (await api.client.get("/v1/memory/episodes", headers=headers, params=params)).json()
        pages.append(page)
        if len(page) < 2:
            break
        params = {"limit": 2, "before_day": page[-1]["day"], "before_id": page[-1]["id"]}
    assert [len(page) for page in pages] == [2, 2, 2, 1]
    assert [e["id"] for page in pages for e in page] == [e["id"] for e in whole]
    assert len(whole) == 7

    half = {"before_day": "2026-10-02"}
    alone = await api.client.get("/v1/memory/episodes", headers=headers, params=half)
    assert alone.status_code == 422
    stranger = await api.adult("user_without_days")
    after = {"before_day": whole[0]["day"], "before_id": whole[0]["id"]}
    theirs = await api.client.get("/v1/memory/episodes", headers=stranger, params=after)
    assert theirs.json() == []


async def test_knowledge_is_searched_as_a_chat_turn_finds_it(
    api: Api, sessions: Sessions, keyring: Keyring
) -> None:
    # Hardening backlog U5: the phone's drawer had a search box that searched nothing.
    headers, _, _ = await _seed(api, sessions, keyring, "user_searching")

    async def search(q: str) -> list[str]:
        response = await api.client.get("/v1/memory/search", headers=headers, params={"q": q})
        assert response.status_code == 200, response.text
        return [f["value"] for f in response.json()]

    assert (await search("Sita"))[0] == "mangoes"
    assert (await search("सीता"))[0] == "mangoes"  # another way of writing her name
    assert "knee problem" in await search("knee")  # the person's own screen shows it
    assert await search("trekking") == []
    refused = await api.client.get("/v1/memory/search", headers=headers, params={"q": ""})
    assert refused.status_code == 422
