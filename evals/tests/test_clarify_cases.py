import re
from collections import Counter
from pathlib import Path

from pa_sakha_core.agent import tools as agent_tools
from pa_sakha_evals.clarify.cases import ACTIONS, STYLES, TIERS, approved, load, problems

CASES = load()


def test_every_label_is_consistent_with_its_case() -> None:
    assert {c.id: found for c in CASES if (found := problems(c))} == {}


def test_every_action_in_every_style_and_ids_are_unique() -> None:
    assert len({c.id for c in CASES}) == len(CASES)
    # Six a cell approved on 2026-10-11; the four kinds of report 57 section 5 as drafts.
    assert Counter(c.action for c in CASES) == {
        "act": 6, "ask": 6, "approve": 8, "refuse": 6, "answer": 4
    }  # fmt: skip
    for action in ACTIONS:
        assert {c.style for c in CASES if c.action == action} == set(STYLES), action


def test_the_tools_and_tiers_are_the_ones_sakha_has() -> None:
    source = Path(agent_tools.__file__).read_text("utf-8")
    declared = dict(
        re.findall(r'Tool\(\s*"(\w+)",.*?"(read|ask|write_own|suggest|sensitive)"', source, re.S)
    )
    for name, tier in TIERS.items():
        if name == "ask_user":
            continue  # declared in `questions`
        assert declared.get(name) == tier, name


def test_a_case_that_leans_on_memory_is_there_to_catch_a_needless_question() -> None:
    leaning = [c for c in CASES if c.action == "act" and c.where == "memory"]
    assert len(leaning) >= 2 and all(c.memory for c in leaning)


def test_only_what_the_founder_approved_is_scored() -> None:
    drafts = [c for c in CASES if c.status == "draft"]
    assert len(drafts) + len(approved()) == len(CASES)
    assert all(c.why for c in drafts)
