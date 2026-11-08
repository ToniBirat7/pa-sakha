"""The KPI report (#48) and the reporting role and spend roll-up (#71), in a database of their
own, since the report counts every user."""

import asyncio
import os
from collections.abc import AsyncIterator
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any
from uuid import UUID, uuid7
from zoneinfo import ZoneInfo

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, make_url, select, text
from sqlalchemy.exc import ProgrammingError
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from pa_sakha_core.db.accounts import create_account, delete_account
from pa_sakha_core.db.keyring import Keyring
from pa_sakha_core.db.models import UsageDailyGlobal
from pa_sakha_core.db.session import create_app_engine, create_sessionmaker, user_session
from pa_sakha_core.kpi import REPORTING_ROLE, report
from pa_sakha_core.rituals import mark_engaged
from pa_sakha_core.settings import Settings

ADMIN = os.environ.get(
    "PA_SAKHA_TEST_ADMIN_URL", "postgresql+psycopg://pasakha:pasakha@127.0.0.1:5434/postgres"
)
DATABASE = f"pasakha_kpi_test_{os.getpid()}"
INI = Path(__file__).parents[1] / "alembic.ini"
NOW = datetime(2026, 9, 28, 12, 0, tzinfo=UTC)
SIGNUP = NOW - timedelta(days=10)


class Db:
    owner: AsyncEngine
    reporting: AsyncEngine
    sessions: async_sessionmaker[AsyncSession]


@pytest.fixture(scope="module")
async def db() -> AsyncIterator[Db]:
    admin = create_engine(ADMIN, isolation_level="AUTOCOMMIT")
    with admin.connect() as connection:
        connection.execute(text(f"DROP DATABASE IF EXISTS {DATABASE} WITH (FORCE)"))
        connection.execute(text(f"CREATE DATABASE {DATABASE}"))
    admin.dispose()
    url = make_url(ADMIN).set(database=DATABASE).render_as_string(hide_password=False)
    config = Config(str(INI))
    config.set_main_option("sqlalchemy.url", url)
    command.upgrade(config, "head")
    out = Db()
    out.owner = create_async_engine(url)
    out.reporting = create_async_engine(url, connect_args={"options": f"-c role={REPORTING_ROLE}"})
    app = create_app_engine(Settings(database_url=url, environment="test"))
    out.sessions = create_sessionmaker(app)
    yield out
    for engine in (out.owner, out.reporting, app):
        await engine.dispose()
    admin = create_engine(ADMIN, isolation_level="AUTOCOMMIT")
    with admin.connect() as connection:
        connection.execute(text(f"DROP DATABASE IF EXISTS {DATABASE} WITH (FORCE)"))
    admin.dispose()


async def _insert(db: Db, table: str, **values: Any) -> None:
    columns = ", ".join(values)
    params = ", ".join(f":{k}" for k in values)
    async with db.owner.begin() as connection:
        await connection.execute(text(f"INSERT INTO {table} ({columns}) VALUES ({params})"), values)


async def _user(db: Db, keyring: Keyring, zone: str | None, created: datetime) -> UUID:
    user = await create_account(db.sessions, keyring)
    async with db.owner.begin() as connection:
        await connection.execute(
            text("UPDATE users SET created_at = :c WHERE id = :u"), {"c": created, "u": user}
        )
    if zone:
        await _insert(db, "user_settings", user_id=user, timezone=zone)
    return user


async def _ritual(
    db: Db, user: UUID, kind: str, day: date, created: datetime, done: datetime | None
) -> None:
    await _insert(
        db, "rituals", id=uuid7(), user_id=user, kind=kind, local_day=day, created_at=created,
        completed_at=done, content=b"sealed",
    )  # fmt: skip


async def test_the_report_answers_the_launch_gate(db: Db, keyring: Keyring) -> None:
    asha = await _user(db, keyring, "Asia/Kathmandu", SIGNUP)
    await _user(db, keyring, "Europe/London", SIGNUP)  # signed up, never activated
    day0 = SIGNUP.date()
    await _ritual(
        db, asha, "morning", day0, SIGNUP + timedelta(hours=1), SIGNUP + timedelta(hours=2)
    )
    for n in (0, 1):  # two evening check-ins in the first 3 days: activated
        at = SIGNUP + timedelta(days=n, hours=10)
        await _ritual(db, asha, "evening", day0 + timedelta(days=n), at, at + timedelta(minutes=5))
    week = date(2026, 9, 21)  # a Monday: three completed rituals that week
    for n in range(3):
        at = datetime.combine(week + timedelta(days=n), datetime.min.time(), UTC) + timedelta(
            hours=9
        )
        await _ritual(db, asha, "morning", week + timedelta(days=n), at, at)
    for n, day in enumerate((1, 7)):  # active on day 1 and day 7 after signup
        await _insert(
            db, "messages", id=uuid7(), user_id=asha, role="user", kind="chat",
            created_at=SIGNUP + timedelta(days=day, minutes=n), content=b"sealed",
        )  # fmt: skip
    for outcome in ("sent", "sent", "muted", "snoozed"):
        await _insert(
            db, "nudges", id=uuid7(), user_id=asha, kind="evening", local_day=NOW.date(),
            sent_at=NOW - timedelta(days=1), outcome=outcome,
        )  # fmt: skip
    await _insert(
        db, "model_calls", id=uuid7(), user_id=asha, at=NOW - timedelta(days=2), tier="fast",
        endpoint="luna", model="gpt-6-luna", input_tokens=1000, cache_read_tokens=0,
        cache_write_tokens=0, output_tokens=100, cost_usd=Decimal("0.0010"), registry_version=3,
        fallback=False, zdr=False,
    )  # fmt: skip

    out = await report(db.reporting, weeks=8, now=NOW)
    # The signup week counts too: its morning plan and two evening check-ins make three.
    assert out.weekly_ritual_users == [("2026-09-14", 1), ("2026-09-21", 1)]
    nepal = next(r for r in out.retention if r.cohort == "nepal")
    world = next(r for r in out.retention if r.cohort == "global")
    assert (nepal.signups, nepal.activated, nepal.d1, nepal.d7, nepal.d30) == (1, 1, 1.0, 1.0, None)
    assert (world.signups, world.activated, world.d1) == (1, 0, None)
    (evening,) = out.nudges
    assert (evening.sent, evening.muted, evening.snoozed) == (4, 0.25, 0.25)
    assert out.monthly_active == 1 and out.cogs_per_active_user_usd == Decimal("0.0010")
    # A trailing 7 days from noon on the 28th: the 22nd and 23rd count, the 21st at 09:00 does not.
    assert out.rituals_per_ritual_user_week == 2.0
    assert "Weekly Ritual Users" in out.lines()


async def test_the_reporting_role_never_reads_content(db: Db) -> None:
    for table in ("rituals", "messages", "events", "facts", "items", "reply_reports", "team_notes"):
        async with db.reporting.connect() as connection:
            with pytest.raises(ProgrammingError, match="permission denied"):
                await connection.execute(text(f"SELECT content FROM {table} LIMIT 1"))
    async with db.reporting.connect() as connection:
        with pytest.raises(ProgrammingError, match="permission denied"):
            await connection.execute(text("DELETE FROM usage_daily_global"))


async def test_reply_report_reasons_are_metadata_only_counts(db: Db, keyring: Keyring) -> None:
    user = await _user(db, keyring, None, NOW)
    for reason in ("wrong", "wrong", "unsafe"):
        message_id = uuid7()
        await _insert(
            db,
            "messages",
            id=message_id,
            user_id=user,
            role="assistant",
            kind="chat",
            content=b"sealed reply",
        )
        await _insert(
            db,
            "reply_reports",
            id=uuid7(),
            user_id=user,
            message_id=message_id,
            reason=reason,
            content=b"sealed note",
        )
    out = await report(db.reporting, now=NOW)
    assert out.reply_reports == [("unsafe", 1), ("wrong", 2)]
    rendered = "\n".join(out.lines())
    assert "unsafe: 1" in rendered and "wrong: 2" in rendered
    assert str(user) not in rendered and "sealed note" not in rendered
    async with db.reporting.connect() as connection:
        with pytest.raises(ProgrammingError, match="permission denied"):
            await connection.execute(text("SELECT user_id FROM reply_reports LIMIT 1"))


async def test_deleting_an_account_keeps_its_spend_without_the_user(
    db: Db, keyring: Keyring
) -> None:
    user = await _user(db, keyring, "Asia/Kathmandu", NOW)
    for cost in ("0.002", "0.003"):
        await _insert(
            db, "model_calls", id=uuid7(), user_id=user, at=datetime(2026, 9, 1, 8, tzinfo=UTC),
            tier="agent", endpoint="sonnet5", model="claude-sonnet-5", input_tokens=500,
            cache_read_tokens=0, cache_write_tokens=0, output_tokens=50,
            cost_usd=Decimal(cost), registry_version=3, fallback=False, zdr=True,
        )  # fmt: skip
    await delete_account(db.sessions, keyring, user)
    async with db.owner.connect() as connection:
        rows = list(await connection.execute(select(UsageDailyGlobal)))
        left = await connection.scalar(
            text("SELECT count(*) FROM model_calls WHERE user_id = :u"), {"u": user}
        )
    assert [(r.day, r.tier, r.calls, r.output_tokens, r.cost_usd) for r in rows] == [
        (date(2026, 9, 1), "agent", 2, 100, Decimal("0.00500000"))
    ]
    assert left == 0


async def test_old_ledger_rows_retire_into_the_aggregate(db: Db, keyring: Keyring) -> None:
    user = await _user(db, keyring, None, NOW)
    old = datetime.now(UTC) - timedelta(days=400)
    await _insert(
        db, "model_calls", id=uuid7(), user_id=user, at=old, tier="batch", endpoint="gemini_flash",
        model="gemini-3.8-flash", input_tokens=10, cache_read_tokens=0, cache_write_tokens=0,
        output_tokens=1, cost_usd=Decimal("0.0001"), registry_version=3, fallback=False,
        zdr=False,
    )  # fmt: skip
    async with db.sessions() as session:
        retired = await session.scalar(text("SELECT retire_old_ledger()"))
        await session.commit()
    assert retired == 1
    async with db.owner.connect() as connection:
        kept = await connection.scalar(
            text("SELECT calls FROM usage_daily_global WHERE tier = 'batch'")
        )
    assert kept == 1


async def test_a_reply_after_an_evening_check_in_completes_it(db: Db, keyring: Keyring) -> None:
    user = await _user(db, keyring, "Asia/Kathmandu", NOW - timedelta(days=1))
    sent = NOW - timedelta(hours=1)
    local_today = NOW.astimezone(ZoneInfo("Asia/Kathmandu")).date()
    await _ritual(db, user, "evening", local_today, sent, None)

    async def completed() -> datetime | None:
        async with db.owner.connect() as connection:
            return await connection.scalar(
                text("SELECT completed_at FROM rituals WHERE user_id = :u"), {"u": user}
            )

    async with user_session(db.sessions, user) as session:
        await mark_engaged(session, user, sent - timedelta(minutes=5))  # before it arrived
    assert await completed() is None
    async with user_session(db.sessions, user) as session:
        await mark_engaged(session, user, NOW)
    assert await completed() == NOW


async def test_ops_health_counts_failures_and_daily_cap_headroom(db: Db) -> None:
    from pa_sakha_core.llm.registry import load_registry
    from pa_sakha_core.ops import alerts, health, lines

    free = load_registry(Path(__file__).parents[1] / "src/pa_sakha_core/llm/models.free.toml")
    at = NOW - timedelta(hours=1)
    rows = [
        (0, 200, 170_000, None),
        (0, 429, 0, "GenerateRequestsPerDayPerProjectPerModel-FreeTier"),
        (1, 200, 10_000, None),
        (1, 503, 0, None),
    ]
    for slot, status, tokens, quota in rows:
        await _insert(db, "provider_attempts", id=uuid7(), at=at, endpoint="groq:qwen/qwen3.8-27b",
                      slot=slot, status=status, latency_ms=900, input_tokens=tokens,
                      output_tokens=0, quota=quota)  # fmt: skip
    await _insert(db, "provider_attempts", id=uuid7(), at=NOW - timedelta(days=2),
                  endpoint="groq:qwen/qwen3.8-27b", slot=0, status=200, latency_ms=1,
                  input_tokens=99_000, output_tokens=0)  # fmt: skip
    async with db.reporting.connect() as connection:
        endpoints, slots = await health(connection, free, 24, NOW)
    (qwen,) = endpoints
    assert (qwen.attempts, qwen.answered, qwen.limited, qwen.failed) == (4, 2, 1, 1)
    assert (qwen.per_day, qwen.per_minute) == (1, 0)  # a spent day, not a busy minute
    assert qwen.failing  # half the attempts went unanswered
    assert [(s.slot, s.tokens, s.level) for s in slots] == [
        (0, 170_000, "warning"),
        (1, 10_000, "ok"),
    ]
    report = "\n".join(lines(endpoints, slots, 24))
    assert "slot 0: 1 requests, 170,000 tokens, 85% of cap (warning)" in report
    assert "1 rate limited (day 1, minute 0)" in report
    assert alerts(endpoints, slots) == [
        "groq:qwen/qwen3.8-27b: 2 of 4 attempts unanswered",
        "groq:qwen/qwen3.8-27b: 1 refusals named a daily quota",
        "groq:qwen/qwen3.8-27b slot 0: 85% of its daily cap",
    ]
    async with db.reporting.connect() as connection:
        with pytest.raises(ProgrammingError):  # the reporting role only reads
            await connection.execute(text("DELETE FROM provider_attempts"))


async def test_ops_prompts_names_the_hash_a_deploy_brought_in(db: Db, keyring: Keyring) -> None:
    """After a bad deploy the operator needs the new prompt hash to send its facts back
    (ADR 0030), read as the reporting role from metadata alone."""
    from pa_sakha_core.ops import prompt_lines, prompts

    async def call(user: UUID, at: datetime, prompt: str | None, version: int = 4) -> None:
        await _insert(
            db, "model_calls", id=uuid7(), user_id=user, at=at, tier="plan_probe",
            endpoint="flash", model="gemini-flash", input_tokens=10, cache_read_tokens=0,
            cache_write_tokens=0, output_tokens=5, cost_usd=Decimal("0.0001"),
            registry_version=version, fallback=False, zdr=False, prompt=prompt,
        )  # fmt: skip

    one = await _user(db, keyring, None, NOW - timedelta(days=30))
    two = await _user(db, keyring, None, NOW - timedelta(days=30))
    await call(one, NOW - timedelta(days=20), "oldhash")  # in use long before the window
    await call(one, NOW - timedelta(hours=30), "oldhash")
    await call(one, NOW - timedelta(hours=3), "newhash", version=5)
    await call(two, NOW - timedelta(hours=2), "newhash", version=5)
    await call(two, NOW - timedelta(days=9), "gonehash")  # not used in the window
    async with db.reporting.connect() as connection:
        uses = [u for u in await prompts(connection, 48, NOW) if u.tier == "plan_probe"]
    assert [(u.prompt, u.registry_version, u.calls, u.people) for u in uses] == [
        ("newhash", 5, 2, 2),
        ("oldhash", 4, 1, 1),
    ]
    assert uses[1].first_seen == NOW - timedelta(days=20)
    shown = "\n".join(prompt_lines(uses, 48))
    assert "plan_probe registry 5 prompt newhash: first seen 2026-09-28 09:00 UTC, 2 calls" in shown


async def test_three_service_levels_counted_without_a_user_in_sight(
    db: Db, keyring: Keyring, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Report 19 row 20: a turn answered in its turn, a capture sorted in five minutes, a
    ritual made in fifteen; counts only, from a function the reporting role may call."""
    from pa_sakha_core import ops

    later = datetime(2026, 12, 1, 12, tzinfo=UTC)
    at = datetime(2026, 12, 1, 3, tzinfo=UTC)
    # The module's other people have rituals on too: what this test adds is read as a change.
    async with db.reporting.connect() as connection:
        before = {f.name: (f.met, f.total) for f in await ops.levels(connection, 24, later)}
    user = await _user(db, keyring, "Asia/Kathmandu", at - timedelta(days=30))
    await _user(db, keyring, "Asia/Kathmandu", at - timedelta(days=30))  # no ritual made
    joined = await _user(db, keyring, "Asia/Kathmandu", at - timedelta(days=30))
    async with db.owner.begin() as connection:  # onboarded after both slots: neither counts
        await connection.execute(
            text("UPDATE user_settings SET onboarded_at = :t WHERE user_id = :u"),
            {"t": datetime(2026, 12, 1, 5, tzinfo=UTC), "u": joined},
        )

    async def said(
        role: str, when: datetime, kind: str = "chat", answers: UUID | None = None
    ) -> UUID:
        message = uuid7()
        await _insert(db, "messages", id=message, user_id=user, role=role, kind=kind,
                      created_at=when, content=b"sealed", turn_id=answers)  # fmt: skip
        return message

    await said("user", at)  # answered
    await said("assistant", at)
    await said("user", at + timedelta(hours=1))  # "I will answer later"
    await said("assistant", at + timedelta(hours=1), "held")
    await said("user", at + timedelta(hours=2))  # nothing came before the next message
    await said("user", at + timedelta(hours=3))  # answered
    await said("assistant", at + timedelta(hours=3))
    await said("user", at + timedelta(hours=4))  # answered by Talk's front itself
    await said("assistant", at + timedelta(hours=4), "chat:live")
    # Written again before the first reply landed: each reply names its message, so both
    # are answered, though the first's next message is the person's own.
    first = await said("user", at + timedelta(hours=5))
    second = await said("user", at + timedelta(hours=5, minutes=1))
    await said("assistant", at + timedelta(hours=5, minutes=2), answers=first)
    await said("assistant", at + timedelta(hours=5, minutes=3), answers=second)
    # Held, then answered late: not in its turn, though a reply names it.
    waited = await said("user", at + timedelta(hours=6))
    await said("assistant", at + timedelta(hours=6), "held", answers=waited)
    await said("assistant", at + timedelta(hours=7), "chat:late", answers=waited)

    async def captured(source: str, sorted_after: timedelta | None, status: str = "done") -> None:
        event = uuid7()
        await _insert(db, "events", id=event, user_id=user, occurred_at=at, source=source,
                      trust="user_direct", content=b"sealed")  # fmt: skip
        if sorted_after is not None:
            await _insert(db, "extractions", event_id=event, user_id=user, status=status,
                          finished_at=at + sorted_after)  # fmt: skip

    await captured("desktop", timedelta(minutes=1))
    await captured("app", timedelta(minutes=20))
    await captured("android", timedelta(minutes=1), "held")  # every model busy: not sorted
    await captured("pilot:user", None)  # stored, never owed a sorting: not counted
    await captured("chat", None)  # a chat message is read later on purpose: not counted
    await captured("talk", timedelta(minutes=12))  # a stretch of Talk too, dated by its start

    # Due in the window, for each person: the evening of the 30th (21:00 in Kathmandu is
    # 15:15 UTC) and the morning of the 1st (07:30 is 01:45 UTC). The first person's morning
    # came on time and the evening 45 minutes late; the second person got neither.
    morning = datetime(2026, 12, 1, 1, 50, tzinfo=UTC)
    await _ritual(db, user, "morning", date(2026, 12, 1), morning, None)
    await _ritual(db, user, "evening", date(2026, 11, 30), datetime(2026, 11, 30, 16, tzinfo=UTC),
                  None)  # fmt: skip

    async with db.reporting.connect() as connection:
        found = await ops.levels(connection, 24, later)
    added = [(f.name, f.met - before[f.name][0], f.total - before[f.name][1]) for f in found]
    assert added == [("turn", 5, 8), ("capture", 1, 3), ("ritual", 1, 4)]
    async with db.sessions() as app:  # the API's hourly watch runs as the app role
        assert await ops.levels(app, 24, later) == found
    mine = [ops.Level(name, met, total) for name, met, total in added]
    assert not any(f.below for f in mine)  # too few cases to judge
    monkeypatch.setattr(ops, "JUDGED_FROM", 2)
    assert [f.name for f in mine if f.below] == ["turn", "capture", "ritual"]
    shown = "\n".join(ops.level_lines(mine, 24))
    assert "turn: 5 of 8 chat messages answered in their own turn (62.5%, target 99%)" in shown
    assert "ritual: 1 of 4 rituals due made within fifteen minutes of their hour" in shown
    async with db.reporting.connect() as connection:
        with pytest.raises(ProgrammingError, match="permission denied"):
            await connection.execute(text("SELECT status FROM extractions LIMIT 1"))


async def test_voice_timings_read_as_p50_and_p95_per_stage(db: Db) -> None:
    """Report 43 step 1: what the reporting role sees of spoken turns, with no one in it."""
    from pa_sakha_core import ops
    from pa_sakha_core.db.models import VoiceTiming

    async with db.sessions() as session:
        session.add_all(
            VoiceTiming(id=uuid7(), platform="android", heard_ms=ms, sounded_ms=ms * 2)
            for ms in (1000, 2000, 3000, 4000, 5000)
        )
        session.add(VoiceTiming(id=uuid7(), platform="android", transport="socket", heard_ms=900))
        await session.commit()
    async with db.reporting.connect() as connection:
        found = {(s.platform, s.stage): s for s in await ops.voice(connection, 24)}
    heard = found[("android, clip", "heard_ms")]
    assert (heard.turns, heard.p50_ms, heard.p95_ms) == (5, 3000, 4800)
    assert found[("android, clip", "sounded_ms")].p50_ms == 6000
    assert ("android, clip", "written_ms") not in found
    # The live socket's turns are read apart, to be compared with the clip's.
    assert found[("android, socket", "heard_ms")].p50_ms == 900
    shown = "\n".join(ops.voice_lines(list(found.values()), 24))
    assert "words back: p50 3000 ms, p95 4800 ms (5 turns)" in shown


async def test_the_beta_roster_reads_devices_and_use_but_no_hash(db: Db, keyring: Keyring) -> None:
    """`beta people` (ADR 0039): one invited and signed-in person who accepted the notice and
    wrote this week, beside one invited who never signed in."""
    from pa_sakha_core import beta
    from pa_sakha_core.db import sign_ins
    from pa_sakha_core.db.accounts import NOTICE_VERSION, confirm_adult

    sita, code = await beta.invite_new(db.sessions, keyring)
    grant = await sign_ins.grant(db.sessions, code, sign_ins.challenge_of("v" * 43))
    assert grant is not None
    assert await sign_ins.redeem(db.sessions, grant, "v" * 43) is not None
    await confirm_adult(db.sessions, sita, notice_version=NOTICE_VERSION)
    await _insert(
        db, "messages", id=uuid7(), user_id=sita, role="user", kind="chat",
        created_at=datetime.now(UTC), content=b"sealed",
    )  # fmt: skip
    ram, _ = await beta.invite_new(db.sessions, keyring)

    roster = {p.user_id: p for p in await beta.people(db.reporting)}
    assert (roster[sita].devices, roster[sita].accepted, roster[sita].messages_7d) == (1, True, 1)
    assert roster[sita].last_message is not None
    assert (roster[ram].devices, roster[ram].accepted, roster[ram].last_message) == (0, False, None)
    for column in ("code_hash", "grant_hash", "access_hash", "refresh_hash", "subject"):
        async with db.reporting.connect() as connection:
            with pytest.raises(ProgrammingError, match="permission denied"):
                await connection.execute(text(f"SELECT {column} FROM sign_ins LIMIT 1"))


async def test_a_note_that_cannot_be_opened_stays_unread_alone(db: Db, keyring: Keyring) -> None:
    from pa_sakha_core import feedback

    broken, fine = await _user(db, keyring, None, NOW), await _user(db, keyring, None, NOW)
    for user in (broken, fine):
        async with user_session(db.sessions, user) as session:
            await feedback.send(session, keyring, user, "the evening card was late", NOW)
    async with db.owner.begin() as connection:
        await connection.execute(
            text("UPDATE team_notes SET content = 'not sealed' WHERE user_id = :u"), {"u": broken}
        )
    opened = await feedback.unread(db.reporting, db.sessions, keyring)
    assert fine in {n.user_id for n in opened} and broken not in {n.user_id for n in opened}
    async with db.owner.connect() as connection:
        waiting = await connection.scalar(
            text("SELECT count(*) FROM team_notes WHERE user_id = :u AND read_at IS NULL"),
            {"u": broken},
        )
    assert waiting == 1


async def test_notes_sent_at_once_still_stop_at_the_days_cap(db: Db, keyring: Keyring) -> None:
    from pa_sakha_core import feedback

    user = await _user(db, keyring, None, NOW)

    async def one() -> bool:
        try:
            async with user_session(db.sessions, user) as session:
                await feedback.send(session, keyring, user, "again", NOW)
        except feedback.TooManyNotesError:
            return False
        return True

    sent = await asyncio.gather(*(one() for _ in range(feedback.PER_DAY + 4)))
    assert sum(sent) == feedback.PER_DAY


async def test_notes_for_the_team_open_once_and_only_by_hand(db: Db, keyring: Keyring) -> None:
    """`beta feedback` (ADR 0039): a note is opened with its person's key and marked read, so
    the next run shows only what is new; the reporting role never sees its words."""
    from pa_sakha_core import feedback

    user = await _user(db, keyring, None, NOW)
    async with user_session(db.sessions, user) as session:
        await feedback.send(session, keyring, user, "  The morning plan came twice  ", NOW)
    async with db.reporting.connect() as connection:
        with pytest.raises(ProgrammingError, match="permission denied"):
            await connection.execute(text("SELECT content FROM team_notes LIMIT 1"))

    notes = [
        n for n in await feedback.unread(db.reporting, db.sessions, keyring) if n.user_id == user
    ]
    assert [n.text for n in notes] == ["The morning plan came twice"]
    again = await feedback.unread(db.reporting, db.sessions, keyring)
    assert all(n.user_id != user for n in again)

    async with user_session(db.sessions, user) as session:
        for _ in range(feedback.PER_DAY - 1):
            await feedback.send(session, keyring, user, "more", NOW)
        with pytest.raises(feedback.TooManyNotesError):
            await feedback.send(session, keyring, user, "one too many", NOW)
        with pytest.raises(ValueError, match="needs words"):
            await feedback.send(session, keyring, user, "   ", NOW + timedelta(days=2))

    message_id, report_id = uuid7(), uuid7()
    await _insert(
        db, "messages", id=message_id, user_id=user, role="assistant", kind="chat",
        content=b"sealed reply",
    )  # fmt: skip
    await _insert(
        db, "reply_reports", id=report_id, user_id=user, message_id=message_id, reason="wrong",
        content=b"sealed note",
    )  # fmt: skip
    assert report_id in {r.id for r in await feedback.reports(db.reporting)}


async def test_a_restore_drill_opens_everything_and_finds_a_broken_row(
    db: Db, keyring: Keyring, tmp_path: Path
) -> None:
    """`tools/stack.sh drill` (after-a-restore.md): every sealed row opens with the key
    version its header names, and one that does not stops the drill."""
    from pa_sakha_core.chat import MessageContent
    from pa_sakha_core.crypto import DecryptionError
    from pa_sakha_core.db.drill import open_everything
    from pa_sakha_core.documents import LocalBlobStore
    from pa_sakha_core.memory.store import Sealer

    user = await _user(db, keyring, None, NOW)
    message_id = uuid7()
    async with user_session(db.sessions, user) as session:
        sealed = await Sealer(session, keyring, user).seal(
            "messages", message_id, MessageContent(text="hello")
        )
    await _insert(
        db, "messages", id=message_id, user_id=user, role="user", kind="chat", content=sealed
    )
    blobs = LocalBlobStore(tmp_path)
    opened = await open_everything([user], db.sessions, keyring, blobs)
    assert (opened.people, opened.rows, opened.files) == (1, {"messages": 1}, 0)

    await _insert(
        db, "messages", id=uuid7(), user_id=user, role="user", kind="chat", content=sealed
    )  # the same bytes under another row's id: bound to the first row, so it does not open
    with pytest.raises(DecryptionError):
        await open_everything([user], db.sessions, keyring, blobs)
