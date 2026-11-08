"""The workflow that reads kept pictures, and the sweep behind it (B6, report 26)."""

import io
from importlib.resources import files
from pathlib import Path
from uuid import UUID

import pytest
from PIL import Image
from pydantic_ai.messages import ModelMessage, ModelResponse, TextPart
from pydantic_ai.models import Model
from pydantic_ai.models.function import AgentInfo, FunctionModel
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from pa_sakha_api import workflows
from pa_sakha_core.db.accounts import create_account
from pa_sakha_core.db.keyring import Keyring
from pa_sakha_core.db.session import user_session
from pa_sakha_core.documents import LocalBlobStore, document_text, store_document
from pa_sakha_core.llm.registry import Endpoint, Registry, load_registry
from pa_sakha_core.llm.router import Router
from pa_sakha_core.llm.runtime import LlmRuntime
from pa_sakha_core.settings import Settings
from pa_sakha_core.tasks import list_tasks

Sessions = async_sessionmaker[AsyncSession]
FREE = load_registry(Path(str(files("pa_sakha_core.llm").joinpath("models.free.toml"))))


def _photo() -> bytes:
    out = io.BytesIO()
    Image.new("RGB", (200, 120), (245, 245, 240)).save(out, "JPEG")
    return out.getvalue()


async def _kept(sessions: Sessions, keyring: Keyring, blobs: LocalBlobStore) -> tuple[UUID, UUID]:
    user = await create_account(sessions, keyring)
    async with user_session(sessions, user) as db:
        stored = await store_document(
            db, keyring, blobs, user, name="slip.jpg", mime="image/jpeg", data=_photo(), mine=False
        )
    return user, stored.attachment_id


async def test_a_picture_left_unread_is_found_by_the_sweep_and_read(
    sessions: Sessions, keyring: Keyring, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    blobs = LocalBlobStore(tmp_path)
    user, picture = await _kept(sessions, keyring, blobs)
    asked: list[str] = []
    answers = iter(["broken", "Paid: Rs 1,200\nTo: Himal Store"])

    def build(endpoint: Endpoint) -> Model:
        def answer(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
            asked.append(endpoint.model)
            says = next(answers)
            if says == "broken":
                raise RuntimeError("the provider fell over")
            return ModelResponse(parts=[TextPart(says)], model_name=endpoint.model)

        return FunctionModel(answer, model_name=endpoint.model)

    def deps(registry: Registry, store: LocalBlobStore | None = blobs) -> workflows.Deps:
        settings = Settings(_env_file=None, environment="test")  # pyright: ignore[reportCallIssue]
        runtime = LlmRuntime(Router(registry, settings, build), sessions)
        return workflows.Deps(runtime, sessions, keyring, provider=None, blobs=store)  # pyright: ignore[reportArgumentType]

    mine = (str(user), str(picture))
    # No route that keeps nothing, or no store: nothing is found and no model is asked.
    for waiting in (deps(load_registry()), deps(FREE, None)):
        monkeypatch.setattr(workflows, "_deps", waiting)
        assert await workflows.find_pictures() == []
        assert await workflows.read_kept_picture(*mine) == "waiting"
    assert asked == []

    monkeypatch.setattr(workflows, "_deps", deps(FREE))
    assert mine in await workflows.find_pictures()
    # A reading that fails says only what kind of failure it was, and the picture waits.
    monkeypatch.setattr(workflows, "_the_uploads_try", lambda: True)
    with pytest.raises(workflows.StepError, match=r"^RuntimeError$"):
        await workflows.read_kept_picture(*mine)
    assert mine in await workflows.find_pictures()
    monkeypatch.setattr(workflows, "_the_uploads_try", lambda: False)  # the hourly sweep's
    assert await workflows.read_kept_picture(*mine) == "extracted"
    assert mine not in await workflows.find_pictures()
    assert asked == ["qwen/qwen3.8-27b"] * 2
    async with user_session(sessions, user) as db:
        assert await document_text(db, keyring, user, picture) == "Paid: Rs 1,200\nTo: Himal Store"
        # The upload's try shows; the sweep's tries open no row each.
        assert [t.status for t in await list_tasks(db, keyring, user)] == ["failed"]
    # Read already: another try opens nothing and asks no model.
    monkeypatch.setattr(workflows, "_the_uploads_try", lambda: True)
    assert await workflows.read_kept_picture(*mine) == "skipped"
    async with user_session(sessions, user) as db:
        assert len(await list_tasks(db, keyring, user)) == 1
    assert len(asked) == 2
