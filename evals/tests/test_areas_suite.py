from collections import Counter

from pydantic_ai.messages import ModelMessage, ModelResponse, ToolCallPart
from pydantic_ai.models.function import AgentInfo, FunctionModel

from pa_sakha_core.llm.registry import load_registry
from pa_sakha_core.memory.areas import Filing
from pa_sakha_core.memory.gate import AREAS
from pa_sakha_evals.areas import BATCH, CASES, batches, oracle, right
from pa_sakha_evals.gate import compare, measure


def test_every_area_has_the_same_number_of_facts_in_each_language() -> None:
    assert len({c.id for c in CASES}) == len(CASES) == 216
    per = Counter((c.style, c.area) for c in CASES)
    assert set(per.values()) == {8} and {area for _, area in per} == set(AREAS)
    assert len({(c.style, c.predicate, c.value) for c in CASES}) == 216  # no fact twice
    dealt = batches()
    assert [len(b) for b in dealt] == [BATCH] * 12
    assert all(len({c.style for c in b}) == 1 and len({c.area for c in b}) > 5 for b in dealt)
    assert dealt == batches()  # the same batches every run


def test_the_floors_of_the_scorer() -> None:
    for batch in batches():
        assert all(right(batch, oracle(batch)))
        assert not any(right(batch, Filing()))  # a fact the model skipped is not filed


async def test_the_gate_runs_the_suite_and_reports_each_language() -> None:
    def files_everything_as_work(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        del messages
        listed = [{"n": n, "about": "x", "area": "work"} for n in range(1, BATCH + 1)]
        return ModelResponse(
            parts=[ToolCallPart(info.output_tools[0].name, {"facts": listed})],
            model_name="gpt-6-luna",
        )

    model = FunctionModel(files_everything_as_work, model_name="gpt-6-luna")
    now = await measure(lambda tier: model, load_registry(), suites=["areas"], trials=1)
    assert len(now.outcomes) == 216 and set(now.meta.cases["areas"]) == {c.id for c in CASES}
    assert all(o.models == ["gpt-6-luna"] for o in now.outcomes)  # who filed each batch
    lines = compare(None, now).lines
    assert [line.split()[:2] for line in lines if line.startswith("areas.")] == [
        ["areas.accuracy", "0.111"],
        ["areas.en", "0.111"],
        ["areas.ne_mix", "0.111"],
        ["areas.ne_deva", "0.111"],
    ]
