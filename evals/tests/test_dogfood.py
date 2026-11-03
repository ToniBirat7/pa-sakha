import json
from datetime import time
from pathlib import Path
from typing import Any, cast
from uuid import uuid7

import pytest
from pydantic_ai.exceptions import ModelHTTPError
from pydantic_ai.messages import ModelMessage, ModelResponse, ToolCallPart
from pydantic_ai.models import Model
from pydantic_ai.models.function import AgentInfo, FunctionModel
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from pa_sakha_core.db.keyring import Keyring
from pa_sakha_core.dump.extract import Result
from pa_sakha_core.llm.keys import ATTEMPTS, Attempt
from pa_sakha_core.llm.registry import Endpoint, load_registry
from pa_sakha_core.llm.router import Router
from pa_sakha_core.settings import Settings
from pa_sakha_evals.dogfood.personas import PERSONAS
from pa_sakha_evals.dogfood.run import (
    Dogfood,
    RecordingRuntime,
    Report,
    answered,
    duplicate,
    reason_language,
)
from pa_sakha_evals.dogfood.script import DUMPS, Persona, Probe
from pa_sakha_evals.dogfood.sunita import SUNITA

Sessions = async_sessionmaker[AsyncSession]


def _builder(endpoint: Endpoint) -> Model:
    def respond(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        del messages
        if (attempts := ATTEMPTS.get()) is not None:
            attempts.append(Attempt(endpoint.model, 0, 200, 1))
        out = info.output_tools[0].name
        args: dict[str, Any]
        if info.function_tools:  # chat
            args = {"reply": "Call him Monday at 10am about the supervision meeting."}
        elif "priorities" in str(info.output_tools[0].parameters_json_schema):  # morning plan
            args = {"priorities": []}
        else:  # extraction: one goal card from the first dump
            args = {"goals": [{"title": "Chevening", "quote": "Chevening"}]}
        return ModelResponse([ToolCallPart(out, args)], model_name=endpoint.model)

    return FunctionModel(respond, model_name=endpoint.model)


@pytest.mark.parametrize("persona", PERSONAS.values(), ids=PERSONAS.keys())
def test_every_script_runs_forward_in_time(persona: Persona) -> None:
    days = [d.day for d in persona.dumps]
    assert days == sorted(days)
    assert all(p.expect for p in persona.probes)
    assert max(p.day for p in persona.probes) > max(days)  # the last questions come after
    assert persona.forward_domain in " ".join(d.text for d in persona.dumps)


def test_answers_need_an_expected_word_and_no_rejected_one() -> None:
    probe = Probe(1, time(8), "When?", ("4 november",), reject=("5 november",))
    assert answered(probe, "The deadline is 4 November.")
    assert not answered(probe, "It moved from 5 November to 4 November.")
    assert not answered(probe, "I don't know.")


def test_a_goal_that_repeats_one_already_held_is_a_duplicate() -> None:
    held = ["Fully funded masters admission"]
    assert duplicate("Fully funded masters", held)
    assert not duplicate("Start a YouTube channel", held)
    assert not duplicate("", held)


async def test_the_days_run_through_the_app(sessions: Sessions, keyring: Keyring) -> None:
    settings = Settings(_env_file=None, environment="test")  # pyright: ignore[reportCallIssue]
    sim = Dogfood(RecordingRuntime(Router(load_registry(), settings, _builder), sessions),
                  sessions, keyring)  # fmt: skip
    report = await sim.run(days=3)
    assert report.failures == {}
    assert report.extractions == {"done": sum(d.day <= 3 for d in DUMPS)}
    # Only dumps that say it keep the goal (the quote check); the second time is a duplicate.
    assert report.goals_approved == ["Chevening"]
    assert (
        len(report.goals_rejected) == sum(d.day <= 3 and "Chevening" in d.text for d in DUMPS) - 1
    )
    assert [p["pass"] for p in report.probes] == [True]
    assert len(report.plans) == 3  # days 1 to 3; day 0's plan comes with onboarding
    # Who answered is on the report and on each step, so a miss can be traced to a model.
    assert sum(report.models.values()) > 0
    sorted_steps = [e for e in sim.log if e["step"] == "sorted"]
    assert sorted_steps and all(e["models"] == sorted(report.models) for e in sorted_steps)
    assert all(e["endpoint"] == "luna" and e["chain_position"] == 1 for e in sorted_steps)
    assert all(e["fallback"] is False for e in sorted_steps)
    assert all(e["attempts"] == 1 and e["event_id"] for e in sorted_steps)
    assert report.sort_endpoints == {"luna": len(sorted_steps)}


def test_evals_use_their_own_groq_keys_when_named(monkeypatch: pytest.MonkeyPatch) -> None:
    from pa_sakha_evals import eval_settings

    monkeypatch.setenv("PA_SAKHA_GROQ_API_KEYS", "app-one,app-two")
    monkeypatch.setenv("PA_SAKHA_EVAL_GROQ_API_KEYS", "eval-one")
    keys = [k.get_secret_value() for k in eval_settings().groq_api_keys]
    assert keys == ["eval-one"]
    assert not eval_settings(training=False).allow_training_endpoints
    monkeypatch.setenv("PA_SAKHA_EVAL_GROQ_API_KEYS", "")
    assert len(eval_settings().groq_api_keys) == 2  # none named: evals share the app's
    monkeypatch.setenv("PA_SAKHA_GEMINI_PAID_API_KEYS", "billed-one")
    keys = [k.get_secret_value() for k in eval_settings().gemini_paid_api_keys]
    assert keys == ["billed-one"]  # the billed project joins the evals (A-71)


async def test_a_second_persona_runs_through_the_app(sessions: Sessions, keyring: Keyring) -> None:
    settings = Settings(_env_file=None, environment="test")  # pyright: ignore[reportCallIssue]
    sim = Dogfood(RecordingRuntime(Router(load_registry(), settings, _builder), sessions),
                  sessions, keyring, SUNITA)  # fmt: skip
    report = await sim.run(days=3)
    assert report.failures == {}
    assert report.extractions == {"done": sum(d.day <= 3 for d in SUNITA.dumps)}
    assert len(report.probes) == sum(p.day <= 3 for p in SUNITA.probes)


async def test_dump_records_fallback_and_attempts(
    sessions: Sessions, keyring: Keyring, tmp_path: Path
) -> None:
    settings = Settings(_env_file=None, environment="test")  # pyright: ignore[reportCallIssue]
    registry = load_registry()
    first = registry.tiers["fast"].chain[0]

    def build(endpoint: Endpoint) -> Model:
        if endpoint.model != registry.endpoints[first].model:
            return _builder(endpoint)

        def unavailable(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
            del messages, info
            attempts = ATTEMPTS.get()
            if attempts is not None:
                attempts.append(Attempt(endpoint.model, 0, 503, 1))
            raise ModelHTTPError(503, endpoint.model, "busy")

        return FunctionModel(unavailable, model_name=endpoint.model)

    sim = Dogfood(RecordingRuntime(Router(registry, settings, build), sessions),
                  sessions, keyring)  # fmt: skip
    report = await sim.run(days=0)
    out = tmp_path / "run.json"
    sim.save(out)
    record = json.loads(out.read_text())
    sorted_steps = [entry for entry in record["log"] if entry["step"] == "sorted"]
    assert sorted_steps
    assert all(entry["chain_position"] == 2 for entry in sorted_steps)
    assert all(entry["fallback"] is True for entry in sorted_steps)
    assert all(entry["attempts"] == 2 for entry in sorted_steps)
    assert all(entry["endpoint"] == "gemini_flash" for entry in sorted_steps)
    assert report.sort_endpoints == {"gemini_flash": len(sorted_steps)}
    assert record["report"]["sort_endpoints"] == report.sort_endpoints
    assert f"extractions by endpoint gemini_flash: {len(sorted_steps)}" in report.lines()


async def test_sort_metadata_is_written_without_content(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    settings = Settings(_env_file=None, environment="test")  # pyright: ignore[reportCallIssue]
    registry = load_registry()
    runtime = RecordingRuntime(Router(registry, settings, _builder), cast(Sessions, None))
    sim = Dogfood(runtime, cast(Sessions, None), cast(Keyring, None))
    sim.user_id = uuid7()
    attempt_count = 1

    async def attempts() -> int:
        return attempt_count

    async def extract(*args: object) -> Result:
        nonlocal attempt_count
        del args
        attempt_count += 2
        runtime._meter(  # pyright: ignore[reportPrivateUsage]
            "fast",
            ["luna", "gemini_flash"],
            ModelResponse(parts=[], model_name=registry.endpoints["gemini_flash"].model),
        )
        return Result("done", None, {"tasks": 1})

    async def cards() -> None:
        pass

    monkeypatch.setattr(sim, "_attempt_count", attempts)
    monkeypatch.setattr(sim, "_cards", cards)
    monkeypatch.setattr("pa_sakha_evals.dogfood.run.extract_event", extract)
    event_id = uuid7()
    await sim._sort(0, event_id)  # pyright: ignore[reportPrivateUsage]
    out = tmp_path / "run.json"
    sim.save(out)
    record = json.loads(out.read_text())
    assert record["log"] == [{"step": "sorted", "day": 0, "event_id": str(event_id),
                              "status": "done", "reason": None, "counts": {"tasks": 1},
                              "endpoint": "gemini_flash", "chain_position": 2,
                              "fallback": True, "attempts": 2}]  # fmt: skip
    assert record["report"]["sort_endpoints"] == {"gemini_flash": 1}
    assert "extractions by endpoint gemini_flash: 1" in sim.report.lines()


def _failing_chat(status: int, body: str) -> Any:
    """Chat fails with `status`; the plan's reasons are one in Spanish and one in English."""

    def build(endpoint: Endpoint) -> Model:
        def respond(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
            del messages
            if info.function_tools:  # chat
                raise ModelHTTPError(status, endpoint.model, body)
            out = info.output_tools[0].name
            args: dict[str, Any]
            if "priorities" in str(info.output_tools[0].parameters_json_schema):
                args = {"priorities": [
                    {"item_id": "r1", "title": "x", "why": "Vencido desde el 5 de octubre."},
                    {"item_id": "r2", "title": "x", "why": "due soon"},
                ]}  # fmt: skip
            else:
                args = {"goals": []}
            return ModelResponse([ToolCallPart(out, args)], model_name=endpoint.model)

        return FunctionModel(respond, model_name=endpoint.model)

    return build


@pytest.mark.parametrize(
    ("status", "body", "outcome"),
    [
        (429, "Rate limit reached on tokens per minute (TPM): Limit 8000, Requested 9512", "held"),
        (
            400,
            "Something else went wrong with this request, and it keeps going on. " * 3
            + "Requested 9512",
            "raised",
        ),
    ],
)
async def test_a_question_the_route_did_not_answer_is_not_a_memory_miss(
    sessions: Sessions, keyring: Keyring, status: int, body: str, outcome: str
) -> None:
    """Report 45, I6: Maya's held and raised questions were counted as memory failures, and a
    413's "Requested" figure was cut off."""
    settings = Settings(_env_file=None, environment="test")  # pyright: ignore[reportCallIssue]
    build = _failing_chat(status, body)
    sim = Dogfood(RecordingRuntime(Router(load_registry(), settings, build), sessions),
                  sessions, keyring)  # fmt: skip
    report = await sim.run(days=3)
    (probe,) = report.probes
    assert probe["outcome"] == outcome and not probe["pass"]
    if outcome == "raised":
        assert "Requested 9512" in probe["error"]
    lines = report.lines()
    assert (
        f"questions answered right: 0 of 1 (0 answered, {int(outcome == 'held')} held, "
        in (lines[3])
    )


def test_a_plan_s_reasons_are_read_as_the_model_wrote_them(sessions: Sessions) -> None:
    """The plan leaves out a reason in a language nobody wrote in (report 45, I5), so the
    report reads the model's own words to count them."""
    settings = Settings(_env_file=None, environment="test")  # pyright: ignore[reportCallIssue]
    runtime = RecordingRuntime(Router(load_registry(), settings, _builder), sessions)
    picked = [
        {"item_id": "r1", "title": "x", "why": "Vencido desde el 5 de octubre."},
        {"item_id": "r2", "title": "x", "why": "due soon"},
    ]
    response = ModelResponse(
        [ToolCallPart("final_result", {"priorities": picked})], model_name="gpt-6-luna"
    )
    runtime._meter("fast", ["luna"], response)  # pyright: ignore[reportPrivateUsage]
    assert runtime.reasons == ["Vencido desde el 5 de octubre.", "due soon"]
    report = Report(reasons={"2026-10-02": [reason_language(r) for r in runtime.reasons]})
    assert (
        "plan reasons by language as the model wrote them: English 1, other 1; other (left out "
        "of the plan) on 2026-10-02"
    ) in report.lines()
