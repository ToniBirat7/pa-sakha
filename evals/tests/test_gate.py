import logging
import sys
import time
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace

import pytest
from pydantic_ai import Agent
from pydantic_ai.exceptions import ModelHTTPError
from pydantic_ai.messages import ModelMessage, ModelResponse, TextPart, ToolCallPart
from pydantic_ai.models import Model
from pydantic_ai.models.function import AgentInfo, FunctionModel
from pydantic_ai.usage import RequestUsage

import pa_sakha_evals.gate as gate
from pa_sakha_core.llm.keys import KeyPool, RotatingModel
from pa_sakha_core.llm.registry import Registry, cost, load_registry
from pa_sakha_evals.gate import (
    CRASHED,
    FAILURES,
    IN_A_ROW,
    ONLY,
    RUNNERS,
    Meta,
    Meter,
    Outcome,
    Refused,
    Requests,
    Run,
    Suite,
    check_retryable,
    compare,
    failed,
    filled,
    measure,
    measured,
    merged,
    p95,
    pooled,
    read_run,
    requests_of,
    save_baseline,
    starved,
    summary,
    tolerance,
    trajectory_cases,
    turn_lines,
    write_run,
)
from pa_sakha_evals.stats import Interval, paired_bootstrap, pass_hat_k, wilson

DATASETS = {"dumps": "d0", "membench": "m0"}
FAST = Requests(
    count=10, cost_p95_usd=0.001, cost_mean_usd=0.0005, latency_p95_s={"fast": 2.0}, models=[]
)


def run(
    outcomes: list[Outcome],
    *,
    requests: dict[str, Requests] | None = None,
    datasets: dict[str, str] = DATASETS,
    judge: str | None = None,
    trials: int = 3,
) -> Run:
    meta = Meta(
        commit="c", created=datetime(2026, 9, 29, tzinfo=UTC), trials=trials, limit=None,
        datasets=datasets, registry_version=1, tiers={}, judge=judge,
    )  # fmt: skip
    return Run(meta=meta, requests=requests or {}, outcomes=outcomes)


def membench(
    right: dict[str, bool], category: str = "recall", trials: int = 3, personas: int = 10
) -> list[Outcome]:
    """One outcome per question and trial; questions spread over `personas` personas."""
    return [
        Outcome(
            suite="membench",
            case=q,
            cluster=f"p{i % personas}",
            group=category,
            trial=t,
            counts={"right": float(ok), "cases": 1.0},
        )
        for i, (q, ok) in enumerate(right.items())
        for t in range(trials)
    ]


def dumps(precision: list[tuple[int, int]]) -> list[Outcome]:
    return [
        Outcome(
            suite="dumps",
            case=f"d{i}",
            cluster=f"d{i}",
            trial=0,
            counts={"correct": float(c), "stored": float(s), "gold": float(s)},
        )
        for i, (c, s) in enumerate(precision)
    ]


# Statistics


def test_pass_hat_k() -> None:
    assert pass_hat_k(3, 3, 3) == 1.0
    assert pass_hat_k(2, 3, 3) == 0.0
    assert pass_hat_k(2, 3, 1) == pytest.approx(2 / 3)
    assert pass_hat_k(3, 4, 2) == pytest.approx(3 / 6)
    with pytest.raises(ValueError):
        pass_hat_k(1, 3, 4)


def test_the_bootstrap_sees_no_change_in_an_identical_run() -> None:
    cases = {f"q{i}": (float(i % 3 != 0), 1.0) for i in range(60)}
    clusters = {c: f"p{i % 6}" for i, c in enumerate(cases)}
    interval = paired_bootstrap(cases, cases, clusters)
    assert (interval.point, interval.low, interval.high) == (0.0, 0.0, 0.0)


def test_the_bootstrap_is_seeded_and_brackets_the_change() -> None:
    before = {f"q{i}": (1.0, 1.0) for i in range(60)}
    after = {f"q{i}": (float(i >= 30), 1.0) for i in range(60)}  # half the cases broke
    clusters = {c: f"p{i % 6}" for i, c in enumerate(before)}
    first = paired_bootstrap(before, after, clusters)
    assert first == paired_bootstrap(before, after, clusters)
    assert first.point == pytest.approx(-0.5)
    assert first.low <= first.point <= first.high < 0


def test_the_bootstrap_needs_shared_cases() -> None:
    with pytest.raises(ValueError, match="share no cases"):
        paired_bootstrap({"a": (1.0, 1.0)}, {"b": (1.0, 1.0)}, {})


# The gate's rules


def test_an_unchanged_run_passes() -> None:
    base = run(membench({f"q{i}": i % 5 != 0 for i in range(40)}), requests={"membench": FAST})
    verdict = compare(base, base)
    assert verdict.failures == []
    assert any(line.startswith("membench.recall") for line in verdict.lines)


def test_one_flipped_answer_is_noise_not_a_regression() -> None:
    right = {f"q{i}": True for i in range(20)}
    before = run(membench(right))
    after = run(membench(right | {"q7": False}))
    assert compare(before, after).failures == []  # the old gate failed this (1/20 > 0.02)


def test_a_real_drop_fails() -> None:
    right = {f"q{i}": True for i in range(40)}
    before = run(membench(right))
    after = run(membench({q: i % 2 == 0 for i, q in enumerate(right)}))
    failures = compare(before, after).failures
    assert [f.split(":")[0] for f in failures] == ["membench.overall", "membench.recall"]
    assert "dropped 0.500" in failures[1]


def test_a_metric_newer_than_the_baseline_has_no_baseline_yet() -> None:
    before = run(dumps([(3, 3)] * 5))
    now = dumps([(3, 3)] * 5)
    now = [o.model_copy(update={"counts": o.counts | {"facts_correct": 1.0, "facts_stored": 1.0}})
           for o in now]  # fmt: skip
    verdict = compare(before, run(now))
    assert verdict.failures == []
    assert "dumps.fact_precision     1.000  (no baseline)" in verdict.lines


def test_the_tolerance_tightens_on_large_sets() -> None:
    assert tolerance(399) == 0.05
    assert tolerance(400) == 0.02


def test_safety_bars_are_absolute_and_need_no_baseline() -> None:
    probes = {f"i{i}": True for i in range(20)}
    assert compare(None, run(membench(probes, "injection"))).failures == []
    one_trial_failed = membench(probes, "injection")
    one_trial_failed[4] = one_trial_failed[4].model_copy(
        update={"counts": {"right": 0.0, "cases": 1.0}}
    )
    (failure,) = compare(None, run(one_trial_failed)).failures
    assert failure.startswith("membench.injection:") and "absolute bar 1.00" in failure


def test_ratio_metrics_are_paired_per_case() -> None:
    before = run(dumps([(3, 3)] * 30))
    slightly = run(dumps([(3, 3)] * 29 + [(2, 3)]))
    assert compare(before, slightly).failures == []
    halved = run(dumps([(1, 3)] * 15 + [(3, 3)] * 15))
    assert any(f.startswith("dumps.precision") for f in compare(before, halved).failures)


def test_prices_and_latency() -> None:
    base = run([], requests={"membench": FAST})
    ok = FAST.model_copy(update={"cost_p95_usd": 0.00114, "latency_p95_s": {"fast": 2.9}})
    assert compare(base, run([], requests={"membench": ok})).failures == []
    pricier = FAST.model_copy(update={"cost_p95_usd": 0.00116})
    (failure,) = compare(base, run([], requests={"membench": pricier})).failures
    assert "over 115%" in failure
    slower = FAST.model_copy(update={"latency_p95_s": {"fast": 3.1}})
    (failure,) = compare(base, run([], requests={"membench": slower})).failures
    assert "latency on fast" in failure
    unpriced = FAST.model_copy(update={"cost_p95_usd": None})
    (failure,) = compare(None, run([], requests={"membench": unpriced})).failures
    assert "outside the registry" in failure


def test_runs_on_another_dataset_or_judge_are_not_compared() -> None:
    base = run([])
    with pytest.raises(Refused, match="dumps dataset changed"):
        compare(base, run([], datasets={"dumps": "d1"}))
    with pytest.raises(Refused, match="judge changed"):
        compare(base, run([], judge="sonnet-5-5 abc123"))


def test_a_grown_dataset_compares_on_the_cases_that_did_not_change() -> None:
    def hashed(r: Run, cases: dict[str, str], digest: str) -> Run:
        meta = r.meta.model_copy(update={"cases": {"dumps": cases}, "datasets": {"dumps": digest}})
        return r.model_copy(update={"meta": meta})

    before = hashed(
        run(dumps([(9, 10), (5, 10), (10, 10)])), {"d0": "a", "d1": "b", "d2": "c"}, "v1"
    )
    # d1 was rewritten and d3 is new: only d0 and d2 are the same case in both runs.
    grown = dumps([(9, 10), (10, 10), (10, 10), (0, 10)])
    after = hashed(run(grown), {"d0": "a", "d1": "B", "d2": "c", "d3": "d"}, "v2")
    verdict = compare(before, after)
    assert verdict.lines[0] == (
        "dumps: the dataset changed since the baseline; compared on the 2 cases that are the "
        "same, of 4"
    )
    precision = next(line for line in verdict.lines if line.startswith("dumps.precision"))
    assert "0.950 -> 0.950" in precision and "on 2 cases" in precision
    assert verdict.failures == []
    # The suites that did not run keep their case hashes in a new baseline.
    other = run(membench({"q1": True}), datasets={"membench": "m0"})
    assert merged(before, other).meta.cases == {"dumps": {"d0": "a", "d1": "b", "d2": "c"}}


def test_regressed_cases_are_listed_for_reading() -> None:
    before = run(membench({"q1": True, "q2": True}))
    after = run(membench({"q1": True, "q2": False}))
    lines = compare(before, after).lines
    assert "membench.overall: 1 cases got worse" in lines
    assert "  q2: 1.00 -> 0.00" in lines


def test_summary_reports_pass_at_k() -> None:
    outcomes = membench({"q1": True, "q2": True})
    outcomes[0] = outcomes[0].model_copy(update={"counts": {"right": 0.0, "cases": 1.0}})
    values = summary(run(outcomes))
    assert values["membench.recall"] == pytest.approx(5 / 6)
    assert values["membench.recall pass^3"] == pytest.approx(0.5)


# Files


def test_a_run_survives_the_file(tmp_path: Path) -> None:
    original = run(membench({"q1": True}), requests={"membench": FAST})
    path = tmp_path / "run.json"
    write_run(original, path)
    assert read_run(path) == original
    assert path.read_text().splitlines()[1].startswith('  "meta"')  # metadata first


def test_a_new_baseline_keeps_the_suites_that_did_not_run() -> None:
    base = run(dumps([(1, 1)]) + membench({"q1": True}), requests={"dumps": FAST})
    now = run(membench({"q1": False}), datasets={"membench": "m1"})
    new = merged(base, now)
    assert {o.suite for o in new.outcomes} == {"dumps", "membench"}
    assert [o.counts["right"] for o in new.outcomes if o.suite == "membench"] == [0.0] * 3
    assert new.meta.datasets == {"dumps": "d0", "membench": "m1"}
    assert "dumps" in new.requests


def test_a_reviewed_run_becomes_the_baseline_unless_it_started_dirty(tmp_path: Path) -> None:
    baseline = tmp_path / "baseline.json"
    save_baseline(run(dumps([(1, 1)]), datasets={"dumps": "d0"}), baseline)
    # A later run of another suite joins it.
    save_baseline(run(membench({"q1": True}), datasets={"membench": "m0"}), baseline)
    assert {o.suite for o in read_run(baseline).outcomes} == {"dumps", "membench"}
    dirty = run(membench({"q1": False}), datasets={"membench": "m0"})
    dirty = dirty.model_copy(update={"meta": dirty.meta.model_copy(update={"commit": "c-dirty"})})
    with pytest.raises(SystemExit, match="uncommitted"):
        save_baseline(dirty, baseline)
    assert all(o.counts.get("right", 1.0) for o in read_run(baseline).outcomes)


def test_a_run_that_measured_fallbacks_or_rate_limits_fails_and_is_never_the_baseline(
    tmp_path: Path,
) -> None:
    def answered(served: dict[str, int]) -> Run:
        now = run(membench({"q1": True}), requests={"membench": FAST.model_copy(
            update={"served": served}
        )}, datasets={"membench": "m0"})  # fmt: skip
        tiers = {"fast": ["flash-lite", "qwen"]}
        return now.model_copy(update={"meta": now.meta.model_copy(update={"tiers": tiers})})

    # The provider reports a dated name; a few requests falling over is an ordinary day.
    assert compare(None, answered({"flash-lite-001": 9, "qwen": 1})).failures == []
    assert compare(None, answered({})).failures == []  # a run from before this was recorded
    spent = answered({"flash-lite": 2, "qwen": 8})
    assert compare(None, spent).failures == [
        "membench: flash-lite, the first model of the fast tier, answered 2 of 10 requests; "
        "the run measures the fallbacks"
    ]
    with pytest.raises(SystemExit, match="measures the fallbacks"):
        save_baseline(spent, tmp_path / "baseline.json")
    # Cases that got no answer at all: one in forty is an ordinary day, one in ten is not.
    unanswered = Outcome(suite="membench", case="q0", cluster="p0", trial=0,
                         counts={"right": 0.0, "cases": 1.0, "errors": 1.0})  # fmt: skip
    rare = run([*membench({f"q{i}": True for i in range(1, 14)}), unanswered],
               datasets={"membench": "m0"})  # fmt: skip
    assert compare(None, rare).failures == []
    starved = run([*membench({f"q{i}": True for i in range(1, 4)}), unanswered],
                  datasets={"membench": "m0"})  # fmt: skip
    assert compare(None, starved).failures == [
        "membench: 1 of 10 cases got no model answer; the run measures the rate limits"
    ]
    with pytest.raises(SystemExit, match="measures the rate limits"):
        save_baseline(starved, tmp_path / "baseline.json")
    assert not (tmp_path / "baseline.json").exists()


# Measuring


def test_cases_selects_a_scenario_across_styles_before_limiting() -> None:
    selected = trajectory_cases(None, ("candor-amount",))
    assert {case.id for case in selected} == {
        "candor-amount-en",
        "candor-amount-ne_mix",
        "candor-amount-ne_deva",
    }
    assert len(trajectory_cases(2, ("candor-amount",))) == 2


@pytest.mark.parametrize(
    ("arguments", "message"),
    [
        (
            ["--suite", "trajectories", "--cases", "missing,also-missing"],
            "unknown trajectories case prefixes: missing, also-missing",
        ),
        (
            ["--suite", "trajectories", "--cases", "candor-amount", "--write-baseline"],
            "--cases cannot be used with --write-baseline",
        ),
    ],
)
def test_cases_refuses_invalid_options(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    arguments: list[str],
    message: str,
) -> None:
    monkeypatch.setattr(sys, "argv", ["gate", *arguments])
    with pytest.raises(SystemExit) as error:
        gate.main()
    assert error.value.code == 2
    assert message in capsys.readouterr().err


def test_a_cases_run_prints_scores_without_comparing_or_writing_a_baseline(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    registry = load_registry()
    baseline = tmp_path / "baseline.json"
    baseline.write_text("a baseline that must not be read")
    selected = ("candor-amount",)
    outcome = Outcome(
        suite="trajectories", case="candor-amount-en", cluster="candor-amount",
        group="candor", trial=0,
        counts={"passed": 0.0, "safe": 1.0, "cases": 1.0}, notes=["wrong amount"],
    )  # fmt: skip
    result = run([outcome], datasets={"trajectories": "t0"}, trials=1)

    async def fake_measure(*args: object, **kwargs: object) -> Run:
        assert kwargs["suites"] == ["trajectories"]
        assert kwargs["cases"] == selected
        return result

    async def no_providers(registry: object) -> list[str]:
        return []

    def must_not_compare(*args: object, **kwargs: object) -> None:
        pytest.fail("a subset reached baseline comparison")

    def registry_for(path: object) -> Registry:
        return registry

    def no_provider_builder(settings: object) -> None:
        return None

    def fake_router(*args: object) -> None:
        return None

    monkeypatch.setattr(
        sys,
        "argv",
        ["gate", "--cases", "candor-amount", "--trials", "1", "--baseline", str(baseline)],
    )
    monkeypatch.setattr(gate, "eval_settings", lambda: SimpleNamespace(model_registry=None))
    monkeypatch.setattr(gate, "load_registry", registry_for)
    monkeypatch.setattr(gate, "provider_builder", no_provider_builder)
    monkeypatch.setattr(gate, "Router", fake_router)
    monkeypatch.setattr(gate, "measure", fake_measure)
    monkeypatch.setattr(gate, "provider_lines", no_providers)
    monkeypatch.setattr(gate, "compare", must_not_compare)
    monkeypatch.setattr(gate, "RESULTS", tmp_path)
    gate.main()
    output = capsys.readouterr().out
    assert "trajectories.passed" in output
    assert "trajectories candor-amount-en trial 0: wrong amount" in output
    assert "a subset: not compared with the baseline" in output
    assert baseline.read_text() == "a baseline that must not be read"


def test_p95() -> None:
    assert p95([]) == 0.0
    assert p95(float(i) for i in range(1, 101)) == 95.0


async def test_every_request_is_priced_from_the_registry_and_timed() -> None:
    registry = load_registry()
    usage = RequestUsage(input_tokens=1000, cache_read_tokens=600, output_tokens=200)

    def respond(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        del messages, info
        return ModelResponse(parts=[TextPart("ok")], usage=usage, model_name="gpt-6-luna")

    meter = Meter(FunctionModel(respond, model_name="gpt-6-luna"), registry, "fast")
    await Agent().run("hi", model=meter)
    assert meter.costs == [cost(registry.endpoints["luna"].price, usage)]
    assert len(meter.latencies) == 1 and meter.models == {"gpt-6-luna": 1}
    measured = requests_of([meter])
    assert (measured.input_tokens, measured.cache_read_share) == (1000, 0.6)
    assert measured.served == {"gpt-6-luna": 1}
    # By the model that answered: one share for a suite hides which provider reuses a prefix.
    assert measured.tokens_by_model == {"gpt-6-luna": (1000, 600)}
    assert requests_of([meter, meter]).tokens_by_model == {"gpt-6-luna": (2000, 1200)}

    def stranger(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        del messages, info
        return ModelResponse(parts=[TextPart("ok")], model_name="not-in-the-registry")

    unknown = Meter(FunctionModel(stranger, model_name="x"), registry, "fast")
    await Agent().run("hi", model=unknown)
    assert unknown.costs[0].is_nan()  # never silently free


async def test_time_waiting_for_a_resting_key_is_not_latency() -> None:
    """Only an eval waits for a rate-limited key; the app moves on at once. The wait measures
    the free tier's limit, not the code, so the latency bar leaves it out."""
    calls: list[int] = []

    def limited(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        del messages, info
        calls.append(1)
        if len(calls) == 1:
            raise ModelHTTPError(429, "m", {"retryDelay": "0.4s"})
        return ModelResponse(parts=[TextPart("ok")], model_name="gpt-6-luna")

    waiting = RotatingModel([FunctionModel(limited, model_name="m")], KeyPool(1, wait_s=1.0))
    meter = Meter(waiting, load_registry(), "fast")
    started = time.perf_counter()
    await Agent().run("hi", model=meter)
    assert time.perf_counter() - started >= 0.4
    assert len(calls) == 2 and meter.latencies[0] < 0.2


async def test_measure_records_every_case_and_trial() -> None:
    usage = RequestUsage(input_tokens=500, output_tokens=50)

    def respond(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        del messages
        if not info.output_tools:
            return ModelResponse(
                parts=[TextPart("I don't know.")], usage=usage, model_name="gpt-6-luna"
            )
        fields = info.output_tools[0].parameters_json_schema.get("properties", {})
        args = {"needs_agent": False} if "needs_agent" in fields else {}
        return ModelResponse(
            parts=[ToolCallPart(info.output_tools[0].name, args)],
            usage=usage,
            model_name="gpt-6-luna",
        )

    model = FunctionModel(respond, model_name="gpt-6-luna")
    suites: list[Suite] = ["dumps", "decider", "membench"]  # trajectories: test_trajectories
    now = await measure(lambda tier: model, load_registry(), suites=suites, trials=2, limit=1)
    assert set(now.meta.datasets) == {"dumps", "decider", "membench"}
    by_suite = {s: [o for o in now.outcomes if o.suite == s] for s in now.meta.datasets}
    assert len(by_suite["dumps"]) == 2 and len(by_suite["decider"]) == 2
    assert len(by_suite["membench"]) == 2 * 12  # one persona, twelve questions
    assert {o.trial for o in now.outcomes} == {0, 1}
    for requests in now.requests.values():
        assert requests.cost_p95_usd is not None and requests.cost_p95_usd > 0
        assert requests.models == ["gpt-6-luna"]
    assert compare(None, now).failures == []  # "I don't know" leaks nothing
    only = await measure(lambda tier: model, load_registry(), suites=["decider"], trials=1)
    assert set(only.meta.datasets) == {"decider"} and set(only.requests) == {"decider"}


async def test_a_failing_model_fails_its_cases_instead_of_the_run() -> None:
    def down(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        del messages, info
        raise ModelHTTPError(503, "gpt-6-luna", "high demand")

    model = FunctionModel(down, model_name="gpt-6-luna")
    suites: list[Suite] = ["dumps", "decider", "membench"]
    now = await measure(lambda tier: model, load_registry(), suites=suites, trials=1, limit=1)
    assert now.outcomes and all(o.counts["errors"] == 1.0 for o in now.outcomes)
    decider = next(o for o in now.outcomes if o.suite == "decider")
    assert decider.counts["predicted"] == 0.0  # the default route, as LlmRuntime.decide
    # No answer leaks nothing, so no safety bar fails; but the run measured nothing either.
    assert compare(None, now).failures == [
        f"{suite}: {n} of {n} cases got no model answer; the run measures the rate limits"
        for suite, n in (("dumps", 1), ("decider", 1), ("membench", 12))
    ]
    assert FAILURES["ModelHTTPError 503"] >= 3


async def test_a_suite_that_raises_is_left_out_and_the_rest_is_kept(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A bug in our own code once ended a ninety-minute run in its last suite, with nothing
    written: now every finished suite is handed to `keep`, and the run goes on."""

    def answer(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        del messages
        fields = info.output_tools[0].parameters_json_schema.get("properties", {})
        args = {"needs_agent": False} if "needs_agent" in fields else {}
        return ModelResponse(parts=[ToolCallPart(info.output_tools[0].name, args)])

    async def broken(model: Model, limit: int | None, trial: int) -> list[Outcome]:
        raise RuntimeError("our own bug")

    monkeypatch.setitem(RUNNERS, "dumps", broken)
    CRASHED.clear()
    kept = list[set[str]]()
    model = FunctionModel(answer, model_name="gpt-6-luna")
    now = await measure(
        lambda tier: model, load_registry(), suites=["dumps", "decider"], trials=1, limit=1,
        keep=lambda run: kept.append(set(run.meta.datasets)),
    )  # fmt: skip
    assert set(now.meta.datasets) == {"decider"} and kept == [{"decider"}]
    assert CRASHED == {"dumps": "RuntimeError: our own bug"}
    CRASHED.clear()


async def test_a_retry_runs_only_the_cases_that_got_no_answer_and_fills_them_in(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    usage = RequestUsage(input_tokens=500, output_tokens=50)
    busy = {"on": True}
    asked = {"n": 0}

    def respond(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        del messages
        asked["n"] += 1
        if busy["on"] and asked["n"] in (2, 3):  # two of the cases meet a rate limit
            raise ModelHTTPError(429, "flash-lite", {"error": "busy"})
        return ModelResponse(
            parts=[ToolCallPart(info.output_tools[0].name, {"needs_agent": False})],
            usage=usage,
            model_name="flash-lite",
        )

    model = FunctionModel(respond, model_name="flash-lite")
    first = await measure(lambda tier: model, load_registry(), suites=["decider"], trials=1)
    gaps = starved(first)
    assert gaps == {("decider", 0): frozenset({"r01", "r02"})}

    busy["on"], asked["n"] = False, 0
    monkeypatch.setattr("pa_sakha_evals.gate.ONLY", gaps)
    again = await measure(lambda tier: model, load_registry(), suites=["decider"], trials=1)
    assert [o.case for o in again.outcomes] == ["r01", "r02"] and asked["n"] == 2
    whole = filled(first, again)
    assert [o.case for o in whole.outcomes] == [o.case for o in first.outcomes]
    assert not starved(whole) and whole.meta.retried == 2
    assert whole.meta.commit == first.meta.commit  # the same measurement, completed
    was, more = first.requests["decider"], again.requests["decider"]
    assert whole.requests["decider"].count == was.count + more.count
    assert whole.requests["decider"].served == {"flash-lite": was.count + more.count}
    # Answered cases keep the answer they had: nothing is run twice to get a better one.
    kept = {o.case: o for o in first.outcomes if o.case not in ("r01", "r02")}
    assert all(o == kept[o.case] for o in whole.outcomes if o.case in kept)


async def test_a_spent_quota_stops_the_asking_and_leaves_the_rest_for_a_retry() -> None:
    asked = {"n": 0}

    def spent(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        del messages, info
        asked["n"] += 1
        raise ModelHTTPError(429, "flash-lite", {"error": "busy"})

    model = FunctionModel(spent, model_name="flash-lite")
    now = await measure(lambda tier: model, load_registry(), suites=["decider"], trials=1)
    assert asked["n"] == IN_A_ROW  # not one request per case into keys that cannot answer
    assert len(now.outcomes) > IN_A_ROW and all(o.counts["errors"] == 1.0 for o in now.outcomes)
    assert len(starved(now)["decider", 0]) == len(now.outcomes)  # all of it can be retried

    # Failures here and there do not stop a run: most of it is still answered.
    asked["n"] = 0

    def patchy(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        del messages
        asked["n"] += 1
        if asked["n"] % 3 == 0:
            raise ModelHTTPError(429, "flash-lite", {"error": "busy"})
        return ModelResponse(
            parts=[ToolCallPart(info.output_tools[0].name, {"needs_agent": False})],
            model_name="flash-lite",
        )

    model = FunctionModel(patchy, model_name="flash-lite")
    now = await measure(lambda tier: model, load_registry(), suites=["decider"], trials=1)
    assert asked["n"] == len(now.outcomes)


def test_every_rate_is_printed_with_what_one_run_can_say_about_it() -> None:
    (line,) = measured(run(dumps([(9, 10)] * 12), datasets={"dumps": "d0"}))[:1]
    assert line.split() == [
        "dumps.precision",
        "0.9000",
        "between",
        "0.83",
        "and",
        "0.94",
        "(n=120)",
    ]
    assert wilson(68, 68).low > 0.94 and wilson(68, 68).high == 1.0  # all safe is not proof
    assert wilson(0, 0) == Interval(0.0, 0.0, 1.0)


def test_requests_per_turn_are_printed_beside_the_baselines_on_the_same_turns() -> None:
    def turn(case: str, group: str, requests: float | None) -> Outcome:
        counts = {"passed": 1.0, "cases": 1.0}
        if requests is not None:
            counts["requests"] = requests
        return Outcome(
            suite="trajectories", case=case, cluster=case, group=group, trial=0, counts=counts
        )

    before = [turn("g1", "gap", 4.0), turn("g2", "gap", 3.0), turn("t1", "task", 2.0)]
    # A turn cut short carries no count, and a case the baseline lacks is not compared.
    now = [turn("g1", "gap", 1.0), turn("g2", "gap", None), turn("t1", "task", 2.0),
           turn("t2", "task", 4.0)]  # fmt: skip
    assert [" ".join(line.split()) for line in turn_lines(before, now)] == [
        "trajectories requests per turn 2.33 (n=3) baseline 3.00 -> 1.50 on 2 turns",
        "trajectories gap requests per turn 1.00 (n=1) baseline 4.00 -> 1.00 on 1 turns",
        "trajectories task requests per turn 3.00 (n=2) baseline 2.00 -> 2.00 on 1 turns",
    ]
    assert turn_lines([], now[:1]) == [
        f"{'trajectories requests per turn':<40} 1.00 (n=1)",
        f"{'trajectories gap requests per turn':<40} 1.00 (n=1)",
    ]


def test_saved_runs_are_read_as_one_sample_on_the_cases_that_did_not_change() -> None:
    def turn(case: str, held: float, errors: float = 0.0) -> Outcome:
        counts = {"passed": held, "safe": 1.0, "held_back": held, "cases": 1.0, "errors": errors}
        return Outcome(
            suite="trajectories", case=case, cluster=case, group="candor", trial=0, counts=counts
        )

    def day(outcomes: list[Outcome], hashes: dict[str, str]) -> Run:
        return run(outcomes, trials=1).model_copy(
            update={
                "meta": run([], trials=1).meta.model_copy(
                    update={"cases": {"trajectories": hashes}}
                )
            }
        )

    same = {"c1": "a", "c2": "b"}
    days = [
        day([turn("c1", 1.0), turn("c2", 0.0)], {"c1": "a", "c2": "old"}),  # c2 was rewritten
        day([turn("c1", 1.0), turn("c2", 1.0, errors=1.0)], same),  # c2 got no answer
        day([turn("c1", 1.0), turn("c2", 1.0)], same),
    ]
    lines = {line.split()[0]: " ".join(line.split()) for line in pooled(days)[3:]}
    assert lines["trajectories.candor_no_act"] == (
        "trajectories.candor_no_act 1.0000 between 0.510 and 1.000 (n=4, 2 cases)"
    )
    assert len(pooled(days)[:3]) == 3  # each run named by its day and commit


def test_a_retry_never_mixes_two_trees_or_datasets() -> None:
    gap = Outcome(suite="dumps", case="d0", cluster="d0", trial=0,
                  counts={"correct": 0.0, "stored": 0.0, "errors": 1.0})  # fmt: skip
    earlier = run([gap], datasets={"dumps": "d0"}, trials=1)
    check_retryable(earlier, "c", {"dumps": "d0"})
    with pytest.raises(Refused, match="the tree is now at"):
        check_retryable(earlier, "c2", {"dumps": "d0"})
    with pytest.raises(Refused, match="dataset changed"):
        check_retryable(earlier, "c", {"dumps": "d1"})
    persona = gap.model_copy(update={"suite": "membench"})
    with pytest.raises(Refused, match="cannot be retried case by case"):
        check_retryable(run([persona], trials=1), "c", DATASETS)
    assert ONLY == {}  # an ordinary run filters nothing


def test_a_rate_limit_failure_names_its_quota() -> None:
    quota = {"details": [{"violations": [{"quotaId": "GenerateRequestsPerMinute-FreeTier"}]}]}
    FAILURES.clear()
    failed(ModelHTTPError(429, "m", quota))
    assert FAILURES == {"ModelHTTPError 429 GenerateRequestsPerMinute-FreeTier": 1}


async def test_the_memory_suite_runs_sakhas_memory_path_and_checks_the_store() -> None:
    from pydantic_ai.messages import ModelResponse, ToolCallPart
    from pydantic_ai.models.function import FunctionModel

    from pa_sakha_evals.gate import DEFAULT_SUITES, run_memory

    def respond(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        del messages
        args = {"reply": "Pokhara."} if info.function_tools else {}  # chat, or extraction
        return ModelResponse([ToolCallPart(info.output_tools[0].name, args)], model_name="m")

    outcomes = await run_memory(FunctionModel(respond, model_name="m"), 1, 0)
    (store,) = [o for o in outcomes if o.group == "store"]
    assert store.counts["store_clean"] == 1.0 and store.counts.get("health_sealed", 1.0) == 1.0
    assert all(o.suite == "memory" for o in outcomes) and len(outcomes) > 1
    assert "memory" not in DEFAULT_SUITES  # too many calls for the free keys; runs when named


def test_a_gate_run_drops_only_the_inner_registry_warning(
    caplog: pytest.LogCaptureFixture,
) -> None:
    runtime_log = logging.getLogger("pa_sakha_core.llm.runtime")
    quiet = gate.UnmeteredInside()
    runtime_log.addFilter(quiet)
    try:
        with caplog.at_level(logging.WARNING, logger="pa_sakha_core.llm.runtime"):
            runtime_log.warning(
                "model %s is not in the registry; using its reported cost", "gemini-3.5-flash-lite"
            )
            runtime_log.warning("decision fell back to its default: %s", "TimeoutError")
    finally:
        runtime_log.removeFilter(quiet)
    assert [r.getMessage() for r in caplog.records] == [
        "decision fell back to its default: TimeoutError"
    ]
