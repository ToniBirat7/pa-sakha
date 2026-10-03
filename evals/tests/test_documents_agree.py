from pydantic_ai.messages import ModelMessage, ModelResponse, TextPart
from pydantic_ai.models.function import AgentInfo, FunctionModel

from pa_sakha_evals.documents.agree import DIGITS, Readings, agreement
from pa_sakha_evals.documents.cases import CASES, oracle
from pa_sakha_evals.documents.read import GIVE_UP_AFTER, NOT_ASKED, read_all

RIGHT: Readings = {case.id: oracle(case) for case in CASES}
DIGIT_FIELDS = sum(1 for c in CASES for _, g in c.gold if g.type in DIGITS)
SHOWN = sum(1 for c in CASES for _, g in c.gold if g.type in DIGITS and g.value)


def test_two_readers_that_are_right_agree_on_everything_shown() -> None:
    both = agreement(CASES, RIGHT, RIGHT)
    assert (both.pages, both.fields) == (60, DIGIT_FIELDS)
    assert both.alone == both.accepted == SHOWN and both.alone_wrong == both.accepted_wrong == 0
    assert both.to_person == 0


def test_a_number_only_one_reader_gets_wrong_goes_to_the_person() -> None:
    case = next(c for c in CASES if c.language == "ne")
    name = next(n for n, g in case.gold if g.type == "amount" and g.value)
    wrong = {**RIGHT, case.id: {**RIGHT[case.id], name: "Rs 1"}}
    alone = agreement((case,), wrong, RIGHT)
    assert (alone.alone_wrong, alone.accepted_wrong, alone.to_person) == (1, 0, 1)
    # Both wrong in the same way: accepted, and nothing marks it.
    together = agreement((case,), wrong, wrong)
    assert (together.accepted_wrong, together.to_person) == (1, 0)
    # A silent second reader settles nothing, and a page only one answered is not counted.
    silent = agreement((case,), RIGHT, {case.id: {}})
    assert silent.accepted == 0 and silent.to_person == silent.alone
    assert agreement((case,), RIGHT, {}).pages == 0


def test_a_hidden_field_both_fill_in_is_accepted_and_wrong() -> None:
    case = next(c for c in CASES if c.hidden and c.fields[c.hidden].type in DIGITS)
    made_up = {case.id: {**oracle(case), case.hidden or "": "2083-01-01"}}
    found = agreement((case,), made_up, made_up)
    assert found.accepted_wrong == 1 and found.alone_wrong == 1


async def test_reading_stops_asking_an_endpoint_that_stopped_answering() -> None:
    asked = 0

    def respond(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        nonlocal asked
        asked += 1
        if asked > 2:
            raise RuntimeError("no tokens left today")
        return ModelResponse([TextPart("amount: 1")])

    reads = await read_all(FunctionModel(respond), limit=12)
    assert asked == 2 + GIVE_UP_AFTER and len(reads) == 12
    assert [r.error for r in reads[:3]] == [None, None, "RuntimeError"]
    assert [r.error for r in reads[-5:]] == [NOT_ASKED] * 5
    only = frozenset({CASES[0].id, CASES[7].id})
    asked = 0
    assert [r.case.id for r in await read_all(FunctionModel(respond), only=only)] == sorted(only)
