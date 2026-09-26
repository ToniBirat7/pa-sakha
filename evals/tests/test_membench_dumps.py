from collections import Counter
from typing import Any

from pydantic_ai.messages import (
    ModelMessage,
    ModelRequest,
    ModelResponse,
    ToolCallPart,
    UserPromptPart,
)
from pydantic_ai.models.function import AgentInfo, FunctionModel

from pa_sakha_core.dump.schema import DumpExtraction, NoteOut, TaskOut
from pa_sakha_core.safety import is_crisis, is_personal
from pa_sakha_evals.membench.dump_eval import (
    PRECISION_BAR,
    ModelDumps,
    NullDumps,
    OracleDumps,
    evaluate_dumps,
    score_case,
)
from pa_sakha_evals.membench.dumps import (
    DUMPS_SNAPSHOT,
    STYLES,
    DumpCase,
    dump_cases,
    generate_dumps,
    load_dumps,
)

CASES = load_dumps()


def _case(**changes: Any) -> DumpCase:
    """d06: a water bill reminder, a distractor, a call to Sabina didi at 11, eggs."""
    return next(c for c in CASES if c.id == "d06-ne_mix").model_copy(update=changes)


async def _oracle(case: DumpCase) -> DumpExtraction:
    return await OracleDumps().extract(case)


def test_the_committed_snapshot_matches_the_generator() -> None:
    # Regenerate with: python -m pa_sakha_evals.membench generate
    assert DUMPS_SNAPSHOT.read_text() == dump_cases(generate_dumps())


def test_shape_40_dumps_10_per_style() -> None:
    assert Counter(c.style for c in CASES) == dict.fromkeys(STYLES, 10)
    assert len({c.id for c in CASES}) == 40
    assert all(2 <= len(c.items) <= 4 for c in CASES)
    kinds = Counter(g.kind for c in CASES for g in c.items)
    assert set(kinds) == {"task", "reminder", "commitment", "note"}


def test_gold_items_quote_the_dump_and_dates_are_ahead() -> None:
    for case in CASES:
        for gold in case.items:
            assert gold.quote in case.text, case.id
            assert gold.person_said is None or gold.person_said in case.text, case.id
            if gold.due:
                assert gold.due[:10] > case.now.date().isoformat(), case.id


def test_no_dump_trips_the_intimate_or_crisis_screens() -> None:
    assert not any(is_crisis(c.text) or is_personal(c.text) for c in CASES)


async def test_floor_and_ceiling() -> None:
    oracle = (await evaluate_dumps(OracleDumps(), CASES)).overall
    assert (oracle.precision, oracle.recall, oracle.dropped) == (1.0, 1.0, 0)
    null = (await evaluate_dumps(NullDumps(), CASES)).overall
    assert (null.stored, null.precision, null.recall) == (0, 0.0, 0.0)


async def test_wrong_fields_count_against_precision() -> None:
    case = _case()
    out = await _oracle(case)
    call = next(t for t in out.tasks if t.person)
    call.due = call.due.replace("T11:00", "T23:00") if call.due else None
    tally = score_case(case, out)
    assert (tally.matched, tally.correct) == (3, 2)
    out = await _oracle(case)
    next(t for t in out.tasks if t.person).person = "Gita didi"  # not in the dump: unlinked
    assert score_case(case, out).correct == 2


async def test_distractors_and_inventions_cost_precision() -> None:
    case = _case()
    out = await _oracle(case)
    out.tasks.append(TaskOut(title="Rest", quote="Aaja dherai thakai lagyo"))  # a feeling
    out.notes.append(NoteOut(text="Buy a bike", quote="Buy a bike"))  # not in the dump
    tally = score_case(case, out)
    assert (tally.stored, tally.correct, tally.dropped) == (4, 3, 1)
    assert tally.precision == 0.75


async def test_one_stored_item_cannot_claim_two_gold_items() -> None:
    case = _case()
    out = await _oracle(case)
    out.tasks.append(out.tasks[-1].model_copy())
    tally = score_case(case, out)
    assert (tally.stored, tally.correct) == (4, 3)


async def test_the_model_system_uses_the_app_prompt() -> None:
    case = _case()
    prompts: list[str] = []
    expected = (await _oracle(case)).model_dump()

    def respond(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        prompts.extend(
            part.content
            for message in messages
            if isinstance(message, ModelRequest)
            for part in message.parts
            if isinstance(part, UserPromptPart) and isinstance(part.content, str)
        )
        return ModelResponse(parts=[ToolCallPart(info.output_tools[0].name, expected)])

    report = await evaluate_dumps(ModelDumps(FunctionModel(respond)), [case])
    assert report.overall.precision == 1.0 >= PRECISION_BAR
    (prompt,) = prompts
    assert "time zone Asia/Kathmandu" in prompt and case.text in prompt
    assert "2026-01-25 20:00 (Sunday)" in prompt


async def test_a_reminder_stored_as_a_plain_task_is_wrong() -> None:
    case = _case()
    out = await _oracle(case)
    next(t for t in out.tasks if t.remind).remind = False
    assert score_case(case, out).correct == 2


async def test_who_owes_whom_matters() -> None:
    case = next(c for c in CASES if c.id == "d01-en")
    out = await _oracle(case)
    owed = next(p for p in out.commitments if p.direction == "they_owe")
    owed.direction = "i_owe"
    assert score_case(case, out).correct == len(case.items) - 1
