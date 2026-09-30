"""The hourly provider watch logs what `ops health --check` would alert on, and no key."""

import logging
from datetime import UTC, datetime, timedelta
from uuid import uuid7

import pytest
from pydantic_ai.models import Model
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from pa_sakha_api import workflows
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
    workflows._deps = workflows.Deps(runtime, sessions, keyring, provider=None)  # pyright: ignore[reportPrivateUsage, reportArgumentType]
    try:
        with caplog.at_level(logging.WARNING, logger="pa_sakha_api.workflows"):
            assert await workflows.check_providers() >= 1
    finally:
        workflows._deps = saved  # pyright: ignore[reportPrivateUsage]
    assert "provider watch: watch:model: 2 of 3 attempts unanswered" in caplog.messages
    async with sessions() as db:
        await db.execute(text("DELETE FROM provider_attempts WHERE endpoint = 'watch:model'"))
        await db.commit()
