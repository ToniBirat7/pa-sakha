"""The hourly provider watch logs what `ops health --check` would alert on, and no key."""

import asyncio
import logging
from datetime import UTC, datetime, timedelta
from uuid import uuid7

import pytest
from pydantic_ai.models import Model
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from pa_sakha_api import workflows
from pa_sakha_api.app import create_app
from pa_sakha_core.alerting import Alerts
from pa_sakha_core.db.keyring import Keyring
from pa_sakha_core.llm.registry import Endpoint, load_registry
from pa_sakha_core.llm.router import Router
from pa_sakha_core.llm.runtime import LlmRuntime
from pa_sakha_core.settings import Settings

Sessions = async_sessionmaker[AsyncSession]


def _no_model(endpoint: Endpoint) -> Model:
    raise AssertionError("the watch calls no model")


async def test_the_watch_logs_failing_endpoints(
    sessions: Sessions, keyring: Keyring, caplog: pytest.LogCaptureFixture
) -> None:
    settings = Settings(_env_file=None, environment="test")  # pyright: ignore[reportCallIssue]
    runtime = LlmRuntime(Router(load_registry(), settings, _no_model), sessions)
    at = datetime.now(UTC) - timedelta(minutes=5)
    async with sessions() as db:
        for status in (200, 503, 503):
            await db.execute(
                text("INSERT INTO provider_attempts (id, at, endpoint, slot, status, latency_ms,"
                     " input_tokens, output_tokens) VALUES (:id, :at, 'watch:model', 0, :status,"
                     " 10, 0, 0)"),
                {"id": uuid7(), "at": at, "status": status},
            )  # fmt: skip
        await db.commit()
    saved = workflows._deps  # pyright: ignore[reportPrivateUsage]
    told: list[tuple[str, bool]] = []

    class Phone:
        async def send(self, message: str, *, urgent: bool) -> None:
            told.append((message, urgent))

    workflows._deps = workflows.Deps(  # pyright: ignore[reportPrivateUsage]
        runtime,
        sessions,
        keyring,
        provider=None,  # pyright: ignore[reportArgumentType]
        alerts=Alerts(Phone()),
    )
    try:
        with caplog.at_level(logging.WARNING, logger="pa_sakha_api.workflows"):
            assert await workflows.check_providers() >= 1
            assert await workflows.check_providers() >= 1  # the next hour finds it again
    finally:
        workflows._deps = saved  # pyright: ignore[reportPrivateUsage]
    assert "provider watch: watch:model: 2 of 3 attempts unanswered" in caplog.messages
    # It reaches a person once, as one message, and not again while it goes on.
    assert len(told) == 1 and told[0][0].startswith("provider watch:\n")
    assert "watch:model: 2 of 3 attempts unanswered" in told[0][0]
    async with sessions() as db:
        await db.execute(text("DELETE FROM provider_attempts WHERE endpoint = 'watch:model'"))
        await db.commit()


async def test_a_request_that_crashed_reaches_a_person_without_what_crashed_it(
    sessions: Sessions, keyring: Keyring
) -> None:
    """The server's own logger records an unhandled error in a route, with the exception
    beside it: the alert carries the fixed line and never the exception's words."""
    told: list[tuple[str, bool]] = []

    class Phone:
        async def send(self, message: str, *, urgent: bool) -> None:
            told.append((message, urgent))

    settings = Settings(_env_file=None, environment="test")  # pyright: ignore[reportCallIssue]
    app = create_app(
        settings, sessions=sessions, keyring=keyring, run_workflows=False, alerts=Alerts(Phone())
    )
    async with app.router.lifespan_context(app):
        crash = ValueError("Aama's medicine is on the shelf")
        logging.getLogger("uvicorn.error").error("Exception in ASGI application\n", exc_info=crash)
        await asyncio.sleep(0)
        await asyncio.sleep(0)
    assert told == [("uvicorn.error: Exception in ASGI application\n", True)]
