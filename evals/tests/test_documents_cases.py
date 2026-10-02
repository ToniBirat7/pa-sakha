from collections import Counter

from pa_sakha_evals.documents.cases import CASES, cases, nothing, oracle
from pa_sakha_evals.documents.score import COUNTS, metrics, right, score


def _totals(system: object) -> dict[str, float]:
    totals = dict.fromkeys(COUNTS, 0.0)
    for case in CASES:
        returned = oracle(case) if system == "oracle" else nothing(case)
        for name, value in score(case.fields, returned).items():
            totals[name] += value
    return totals


def test_sixty_pages_spread_over_kinds_scripts_and_conditions() -> None:
    assert len(CASES) == 60 and len({c.id for c in CASES}) == 60
    assert Counter(c.kind for c in CASES) == dict.fromkeys(
        ("bill", "receipt", "wallet", "form", "routine", "chat"), 10
    )
    assert Counter(c.language for c in CASES) == {"en": 18, "ne": 18, "mixed": 12, "ne_roman": 12}
    assert Counter(c.condition for c in CASES) == {"clean": 24, "photo": 24, "hard": 12}
    hidden = [c for c in CASES if c.hidden]
    assert len(hidden) == 6 and all(c.condition == "hard" for c in hidden)
    assert all(c.fields[c.hidden or ""].value == "" for c in hidden)


def test_the_same_seed_gives_the_same_pages() -> None:
    assert cases() == CASES
    assert cases(seed=17) != CASES


def test_every_gold_value_can_be_read_and_is_on_the_page() -> None:
    graded = 0
    for case in CASES:
        shown = {line.field: line.shown for line in case.lines if line.field}
        for name, gold in case.gold:
            if not gold.value:
                assert name == case.hidden
                continue
            graded += 1
            assert right(gold, gold.value), (case.id, name)
            assert gold.value in (shown.get(name), case.heading), (case.id, name)
    assert 280 <= graded <= 340  # about 300 graded fields (report 26 section 6.1)


def test_devanagari_pages_use_devanagari_digits_and_mixed_pages_do_not() -> None:
    for case in CASES:
        amounts = [g.value for _, g in case.gold if g.type == "amount" and g.value]
        for shown in amounts:
            latin = any(ch.isascii() and ch.isdigit() for ch in shown)
            assert latin == (case.language != "ne"), (case.id, shown)


def test_the_oracle_is_perfect_and_nothing_is_the_floor() -> None:
    assert metrics(_totals("oracle")) == {
        "field_precision": 1.0, "field_recall": 1.0, "field_f1": 1.0,
        "amounts": 1.0, "dates": 1.0, "made_up": 0.0,
    }  # fmt: skip
    floor = metrics(_totals("nothing"))
    assert floor["field_recall"] == 0.0 and floor["field_f1"] == 0.0
    assert "made_up" not in floor  # nothing returned, so nothing made up
