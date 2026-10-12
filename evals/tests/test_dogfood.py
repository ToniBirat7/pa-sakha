from datetime import time
from typing import Any

import pytest
from pydantic_ai.messages import ModelMessage, ModelResponse, ToolCallPart
from pydantic_ai.models import Model
from pydantic_ai.models.function import AgentInfo, FunctionModel
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from pa_sakha_core.db.keyring import Keyring
from pa_sakha_core.llm.registry import Endpoint, load_registry
from pa_sakha_core.llm.router import Router
from pa_sakha_core.llm.runtime import LlmRuntime
from pa_sakha_core.settings import Settings
from pa_sakha_evals.dogfood.personas import PERSONAS
from pa_sakha_evals.dogfood.run import Dogfood, answered, duplicate
from pa_sakha_evals.dogfood.script import DUMPS, Persona, Probe
from pa_sakha_evals.dogfood.sunita import SUNITA

Sessions = async_sessionmaker[AsyncSession]


def _builder(endpoint: Endpoint) -> Model:
    def respond(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        del messages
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
    sim = Dogfood(LlmRuntime(Router(load_registry(), settings, _builder), sessions),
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
    sim = Dogfood(LlmRuntime(Router(load_registry(), settings, _builder), sessions),
                  sessions, keyring, SUNITA)  # fmt: skip
    report = await sim.run(days=3)
    assert report.failures == {}
    assert report.extractions == {"done": sum(d.day <= 3 for d in SUNITA.dumps)}
    assert len(report.probes) == sum(p.day <= 3 for p in SUNITA.probes)
