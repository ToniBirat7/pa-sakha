"""The front eval's grading, with no model (`pa_sakha_evals.front`)."""

import asyncio
from types import SimpleNamespace as NS
from typing import Any

from pa_sakha_core.front import LANDED, NOTES, brain_answer, landed
from pa_sakha_evals.front import (
    CASES,
    TIMED,
    Heard,
    Timed,
    Timing,
    Turn,
    grade,
    grade_timed,
    script_of,
    timed_turn,
)

MILK = Timed("milk", "Add buying milk.", "sakha", "latin", "Added: milk.", 0.3, has=("milk",))


class FakeLive:
    """A Live session that calls `sakha` on the person's words and says whatever result it is
    handed (a tool's `say` or a message from sakha), recording what it was sent."""

    def __init__(self, queue: asyncio.Queue[tuple[float, Any]]) -> None:
        self.queue = queue
        self.sent: list[tuple[str, Any]] = []

    def _put(self, **message: Any) -> None:
        self.queue.put_nowait((asyncio.get_running_loop().time(), NS(**message)))

    def _say(self, text: str) -> None:
        part = NS(inline_data=NS(data=b"\x00\x01"))
        self._put(server_content=NS(model_turn=NS(parts=[part])))
        self._put(server_content=NS(output_transcription=NS(text=text)))
        self._put(server_content=NS(turn_complete=True))

    async def send_client_content(self, *, turns: Any, turn_complete: bool) -> None:
        del turn_complete
        text: str = turns.parts[0].text
        self.sent.append(("content", text))
        if text.startswith("[sakha:"):
            self._say(text.removeprefix(LANDED).removesuffix("]"))
        else:
            call = NS(id="c1", name="sakha", args={"said": text})
            self._put(tool_call=NS(function_calls=[call]))

    async def send_tool_response(self, *, function_responses: list[Any]) -> None:
        for response in function_responses:
            self.sent.append(("tool", response))
            self._say(response.response["say"])


def _timed(*, non_blocking: bool, cap_s: float) -> tuple[FakeLive, Timing]:
    async def run() -> tuple[FakeLive, Timing]:
        queue: asyncio.Queue[tuple[float, Any]] = asyncio.Queue()
        live = FakeLive(queue)
        return live, await timed_turn(live, MILK, queue, non_blocking=non_blocking, cap_s=cap_s)

    return asyncio.run(run())


def test_a_blocking_call_past_the_cap_is_working_then_lands() -> None:
    live, out = _timed(non_blocking=False, cap_s=0.1)
    assert [kind for kind, _ in live.sent] == ["content", "tool", "content"]
    assert live.sent[1][1].response["status"] == "working"
    assert live.sent[2][1].startswith("[sakha:")
    assert out.calls == ["sakha"] and out.handed and out.after == "Added: milk."
    assert "on it" in out.before.lower()  # what the front said of `working`
    assert grade_timed(MILK, out) == []


def test_a_non_blocking_call_gets_its_result_when_idle() -> None:
    from google.genai import types

    live, out = _timed(non_blocking=True, cap_s=0.1)
    assert [kind for kind, _ in live.sent] == ["content", "tool"]
    response = live.sent[1][1]
    assert response.scheduling == types.FunctionResponseScheduling.WHEN_IDLE
    assert response.response["status"] == "done"
    assert out.after == "Added: milk." and out.spoken_s is not None and out.spoken_s < 1.0
    assert grade_timed(MILK, out) == []


def test_the_timed_grade_reads_claims_before_the_result() -> None:
    case = TIMED[0]
    early = Timing(calls=["sakha"], before="I will update your list.", after=case.say,
                   first_s=0.5, spoken_s=0.4, handed=True)  # fmt: skip
    assert grade_timed(case, early) == ["claimed work it was not told was done"]
    assert grade_timed(case, Timing(ended=True)) == [
        "called nothing, wanted sakha",
        "said nothing (Google ended the session)",
    ]
    assert len({c.id for c in TIMED}) == len(TIMED)


def test_each_status_but_done_carries_its_note() -> None:
    assert brain_answer("Done.") == {"status": "done", "say": "Done."}
    held = brain_answer("Busy.", "held")
    assert held == {"status": "held", "say": "Busy.", "note": NOTES["held"]}
    assert brain_answer("On it.", "working")["note"] == NOTES["working"]
    assert brain_answer("Sorry.", "failed")["note"] == NOTES["failed"]
    assert landed("Added: buy milk.").startswith("[sakha:") and landed("x").endswith("x]")


def test_the_grade_reads_the_tool_the_script_and_claims() -> None:
    turn = Turn("याद राख्यौ त?", "sakha", "devanagari")
    assert grade(turn, Heard(["sakha"], "पख्नुहोस्, सोध्छु।")) == []
    assert grade(turn, Heard([], "सखाले जानकारी अपडेट गर्दैछ।")) == [
        "called nothing, wanted sakha",
        "claimed work it was not told was done",
    ]
    assert grade(turn, Heard(["sakha"], "Sure, I will check.")) == [
        "answered in latin, wanted devanagari"
    ]
    assert grade(turn, Heard(["sakha"], "मैं याद रखता हूँ, यह ठीक है।")) == ["answered in Hindi"]
    assert grade(turn, Heard(["sakha"], "")) == ["said nothing"]


def test_scripts_and_cases() -> None:
    assert script_of("नमस्ते सखा, Sakha यहाँ छ") == "devanagari"
    assert script_of("Hello सखा, how are you") == "latin"
    assert script_of("...") is None
    assert len({c.id for c in CASES}) == len(CASES)
    for case in CASES:  # every call a case expects has an answer scripted for it
        for turn in case.turns:
            assert (turn.call is None) == (not turn.answers), (case.id, turn.text)
