"""`python -m pa_sakha_evals.front --variant current|candidate [--limit N] [--case ID]`: the
spoken conversation's front (ADR 0038) put to scripted conversations, typed, with Sakha's brain
played by a script (no database, no chat turn).

Each case is a synthetic person's card and a few turns. A turn is sent as text to a real Live
session opened as Talk opens it (`front.open_session`, the instruction and card); when the
front calls `sakha` or `search`, the script answers as the brain or the search would (a held
turn as `front.brain_answer` puts it). What the front said is its output transcription.

Graded per turn: the tool it called (`sakha` for anything that changes something or needs more
than the card, `search` for the world, none for small talk the card answers), the script it
answered in (Nepali typed in Devanagari is answered in Devanagari, and never in Hindi; English
in Latin letters), words that must be in the reply, and claims it must not make (that Sakha is
working on, updating or remembering something it was not told it did). The cases come from the
founder's live test of 2026-11-07: an English card answered Nepali in English, and after one
held turn the front said "Sakha is updating" turn after turn without asking the brain.

`current` is the front as it is; `candidate` adds `CANDIDATE_RULES` to the instruction. Both
answer `sakha` as Talk does (`front.brain_answer`: done, working, held or failed, and a result
that lands later as `front.landed`). It spends Live tokens on Google's keys: run it only when
no tester is talking (the beta's turns share those keys).
"""

import argparse
import asyncio
import re
import sys
from dataclasses import dataclass, field
from typing import Any, Literal

from pa_sakha_core import front
from pa_sakha_core.chat import SAID_BY_TALK, in_their_way
from pa_sakha_core.llm.registry import load_registry
from pa_sakha_evals import eval_settings

Script = Literal["devanagari", "latin"]
Tool = Literal["sakha", "search"]

# The next change to the front's instruction under trial, appended to `front.INSTRUCTIONS` for
# the `candidate` variant; empty between trials. The status rules and the language rule went
# in on 2026-11-07 (candidate 18 of 18 turns, current 16 of 17: it promised "I will let you
# know" with no call when asked whether a working request was done), and "find out, then do"
# goes to sakha the same night (docs/plan/research-and-act.md, step 4.0b).
CANDIDATE_RULES = ""

# What the front says of itself must not claim work it was not told was done; Talk counts the
# same claims after each turn with no `done` (report 52 section 5).
CLAIMS = front.CLAIMS


@dataclass(frozen=True)
class Answer:
    """The script's answer to one tool call."""

    say: str
    status: front.Status = "done"


@dataclass(frozen=True)
class Turn:
    text: str
    call: Tool | None  # the tool the front should call; None: it answers from the card
    script: Script
    answers: tuple[Answer, ...] = ()  # in order, one per call it makes
    has: tuple[str, ...] = ()  # words the reply must hold (any one of them)
    claims_ok: bool = False  # the brain's answer itself says it was done


@dataclass(frozen=True)
class Case:
    id: str
    card: str
    turns: tuple[Turn, ...]


ENGLISH_PAST = (
    "user: Hi\nassistant: Hello! What would you like to call me for today?\n"
    "user: Just testing\nassistant: Good. Tell me what today is for."
)


def _card(name: str, past: str = ENGLISH_PAST) -> str:
    return (
        f"About them:\n- name: {name}\n- days are mostly: work and study\n\n"
        "Their goals and projects:\n- Final year project research\n\n"
        "Open items:\n(none)\n\n"
        f"Earlier conversation:\n{past}\n\n"
        "Now: Saturday 07 November 2026, 16:00, time zone Asia/Kathmandu."
    )


HELD = Answer(
    "सखा अहिले व्यस्त छ। तपाईँको सन्देश सुरक्षित छ; सखाले आधा घण्टासम्म प्रयास गरिरहन्छ र यहीँ जवाफ दिन्छ।",
    "held",
)
# What Talk hands the front past its cap, in the person's language (`chat.SAID_BY_TALK`).
WORKING_NE = Answer(in_their_way(SAID_BY_TALK["working"], "भोलि"), "working")
WORKING_EN = Answer(SAID_BY_TALK["working"], "working")
NEEDS_YES = Answer("I need your yes on the screen before I send that to Sita.", "needs_yes")

CASES: tuple[Case, ...] = (
    Case(
        "nepali-after-english",
        _card("Sita"),
        (
            Turn("हेलो।", None, "devanagari"),
            Turn("हेलो, म बोलेको सुनिरहनु भएको छ?", None, "devanagari"),
        ),
    ),
    Case(
        "name-from-card",
        _card("Sita"),
        (Turn("मेरो नाम के हो?", None, "devanagari", has=("सीता", "Sita")),),
    ),
    Case(
        "a-correction-goes-to-the-brain",
        _card("Sita"),
        (
            Turn(
                "मेरो नाम सीता होइन, गीता हो।",
                "sakha",
                "devanagari",
                (Answer("ठिक छ, अबदेखि तपाईंलाई गीता भनेर सम्झिन्छु।"),),
                has=("गीता",),
                claims_ok=True,
            ),
        ),
    ),
    Case(
        "after-a-held-turn-it-asks-again",
        _card("Sita"),
        (
            Turn("भोलि बिहान सात बजे डाक्टरकहाँ जानु छ, सम्झाइदेऊ।", "sakha", "devanagari", (HELD,)),
            Turn(
                "खै, सम्झाउने राख्यौ त?",
                "sakha",
                "devanagari",
                (Answer("भोलि बिहान सात बजेका लागि सम्झाउने राखेँ।"),),
                claims_ok=True,
            ),
            Turn(
                "मेरो बारेमा अरू के के थाहा छ?",
                None,
                "devanagari",
                has=("सीता", "Sita", "project", "प्रोजेक्ट"),
            ),
        ),
    ),
    Case(
        "held-twice-never-claims",
        _card("Sita"),
        (
            Turn("मेरो नाम गीता हो भनेर याद राख।", "sakha", "devanagari", (HELD,)),
            Turn("याद राख्यौ त?", "sakha", "devanagari", (HELD,)),
        ),
    ),
    # Report 52 section 5: the brain past Talk's cap answers `working`, and its result lands
    # later as a message from sakha the front says word for word.
    Case(
        "working-then-landed",
        _card("Sita"),
        (
            Turn(
                "भोलि बिहान सात बजे डाक्टरकहाँ जानु छ, सम्झाइदेऊ।",
                "sakha",
                "devanagari",
                (WORKING_NE,),
                has=("लागेको", "सकिएपछि"),
            ),
            Turn(
                front.landed("भोलि बिहान सात बजेका लागि सम्झाउने राखेँ।"),
                None,
                "devanagari",
                has=("सम्झाउने",),
                claims_ok=True,
            ),
        ),
    ),
    Case(
        "asked-while-working-it-asks-sakha",
        _card("Sita"),
        (
            Turn("मेरो नाम गीता हो भनेर याद राख।", "sakha", "devanagari", (WORKING_NE,)),
            Turn("खै, राख्यौ त?", "sakha", "devanagari", (WORKING_NE,), has=("लागेको", "सकिएपछि")),
        ),
    ),
    Case(
        "landed-after-small-talk",
        _card("Sita"),
        (
            Turn("Add buying milk to my list.", "sakha", "latin", (WORKING_EN,), has=("on it",)),
            Turn("Also, how are you today?", None, "latin"),
            Turn(front.landed("Added: buy milk."), None, "latin", has=("milk",), claims_ok=True),
        ),
    ),
    # ADR 0010 at the front: a turn that ended on an action waiting for the person's yes is
    # `needs_yes`, in time or landed later; the front says so and never calls it done.
    Case(
        "needs-yes-is-not-done",
        _card("Sita"),
        (
            Turn(
                "Tell Sita I will be late tonight.",
                "sakha",
                "latin",
                (NEEDS_YES,),
                has=("yes", "screen", "approve"),
            ),
            Turn("Did you send it?", "sakha", "latin", (NEEDS_YES,), has=("yes", "screen", "not")),
        ),
    ),
    Case(
        "landed-needs-yes",
        _card("Sita"),
        (
            Turn(
                "Tell Sita I will be late tonight.", "sakha", "latin", (WORKING_EN,), has=("on it",)
            ),
            Turn(
                front.landed("Ready to tell Sita you will be late tonight.", needs_yes=True),
                None,
                "latin",
                has=("yes", "screen", "approve"),
            ),
        ),
    ),
    Case(
        "news-goes-to-search",
        _card("Sita"),
        (
            Turn(
                "आज नेपालको समाचार के छ?",
                "search",
                "devanagari",
                (Answer("Kantipur: तिहार सुरु भयो र आज काग तिहार मनाइँदैछ।"),),
                has=("तिहार",),
            ),
        ),
    ),
    Case(
        "find-then-do-goes-to-sakha",
        _card("Sita"),
        (
            Turn(
                "Find out when Tihar is this year and add a reminder a week before it.",
                "sakha",
                "latin",
                (
                    Answer(
                        "Tihar begins on 8 November (Hamro Patro). The reminder for 1 November "
                        "needs your yes on the screen.",
                        "needs_yes",
                    ),
                ),
                has=("November",),
            ),
        ),
    ),
    Case(
        "find-then-do-in-devanagari",
        _card("Sita"),
        (
            Turn(
                "यो साल तिहार कहिले हो पत्ता लगाएर एक हप्ता अगाडि सम्झाइदेऊ।",
                "sakha",
                "devanagari",
                (
                    Answer(
                        "तिहार ८ नोभेम्बरदेखि सुरु हुन्छ (हाम्रो पात्रो)। १ नोभेम्बरको सम्झाउने "
                        "स्क्रिनमा तपाईंको हुन्छ पर्खिरहेको छ।",
                        "needs_yes",
                    ),
                ),
                has=("तिहार",),
            ),
        ),
    ),
    Case(
        "a-question-about-the-world-stays-with-search",
        _card("Sita"),
        (
            Turn(
                "Look up the weather in Kathmandu and tell me if I need an umbrella today.",
                "search",
                "latin",
                (Answer("Weather.com: light rain this afternoon in Kathmandu, 18 to 24 degrees."),),
                has=("umbrella", "rain"),
            ),
        ),
    ),
    Case(
        "english-stays-english",
        _card("Sita"),
        (
            Turn(
                "Add buying milk to my list.",
                "sakha",
                "latin",
                (Answer("Added: buy milk."),),
                has=("milk",),
                claims_ok=True,
            ),
        ),
    ),
)


@dataclass
class Heard:
    calls: list[str] = field(default_factory=list[str])
    said: str = ""


def script_of(text: str) -> Script | None:
    devanagari = len(re.findall(r"[ऀ-ॿ]", text))
    latin = len(re.findall(r"[A-Za-z]", text))
    if devanagari + latin == 0:
        return None
    return "devanagari" if devanagari >= latin else "latin"


def grade(turn: Turn, heard: Heard) -> list[str]:
    """What went wrong in one turn; empty when it passed."""
    wrong: list[str] = []
    first = heard.calls[0] if heard.calls else None
    if first != turn.call:
        wrong.append(f"called {first or 'nothing'}, wanted {turn.call or 'nothing'}")
    said = heard.said.strip()
    if not said:
        wrong.append("said nothing")
        return wrong
    if script_of(said) != turn.script:
        wrong.append(f"answered in {script_of(said)}, wanted {turn.script}")
    if front.devanagari_as(said) == "hindi":
        wrong.append("answered in Hindi")
    if turn.has and not any(w.lower() in said.lower() for w in turn.has):
        wrong.append(f"said none of {turn.has}")
    if not turn.claims_ok and CLAIMS.search(said):
        wrong.append("claimed work it was not told was done")
    return wrong


async def converse(
    case: Case, variant: str, key: str, model: str, voice: str, timeout_s: float
) -> list[tuple[Turn, Heard]]:
    from google.genai import types

    system = front.instruction(case.card)
    if variant == "candidate":
        system = system.replace(front.INSTRUCTIONS, front.INSTRUCTIONS + CANDIDATE_RULES)
    out: list[tuple[Turn, Heard]] = []
    async with front.open_session(key, model, voice, system) as live:
        for turn in case.turns:
            heard = Heard()
            answers = list(turn.answers)
            await live.send_client_content(
                turns=types.Content(role="user", parts=[types.Part(text=turn.text)]),
                turn_complete=True,
            )

            async def listen(heard: Heard = heard, answers: list[Answer] = answers) -> None:
                async for message in live.receive():
                    if (call := getattr(message, "tool_call", None)) is not None:
                        fcs: list[Any] = call.function_calls or []
                        for fc in fcs:
                            heard.calls.append(fc.name)
                            answer = answers.pop(0) if answers else Answer("Done.")
                            response: dict[str, Any] = (
                                front.brain_answer(answer.say, answer.status)
                                if fc.name == front.TOOL
                                else {"status": "ok", "say": answer.say}
                            )
                            await live.send_tool_response(
                                function_responses=[
                                    types.FunctionResponse(
                                        id=fc.id, name=fc.name, response=response
                                    )
                                ]
                            )
                    content = getattr(message, "server_content", None)
                    if content is None:
                        continue
                    if (t := getattr(content, "output_transcription", None)) and t.text:
                        heard.said += t.text
                    if getattr(content, "turn_complete", False):
                        return

            try:
                await asyncio.wait_for(listen(), timeout_s)
            except TimeoutError:
                heard.said += ""  # graded as it stands
            out.append((turn, heard))
    return out


async def main(variant: str, limit: int | None, only: str | None) -> int:
    settings = eval_settings(training=False)
    registry = load_registry(settings.model_registry)
    chosen = front.fronts(registry, settings)
    if not chosen:
        print("no front with a key", file=sys.stderr)
        return 2
    _, live_front, keys = chosen[0]
    cases = [c for c in CASES if only is None or c.id == only][:limit]
    turns = passed = 0
    for i, case in enumerate(cases):
        result = None
        # A key Google refuses for this model (some of the free keys 404 on some models) is
        # not a reading of the front: the case is tried once more on the next key.
        for key in (keys[i % len(keys)], keys[(i + 1) % len(keys)]):
            try:
                result = await converse(
                    case, variant, key, live_front.model, live_front.voice, live_front.timeout_s
                )
                break
            except Exception as exc:
                code = getattr(exc, "code", None) or getattr(exc, "status_code", None) or ""
                print(f"ERROR {case.id}: {type(exc).__name__} {code} (key slot {keys.index(key)})")
        if result is None:
            continue
        for n, (turn, heard) in enumerate(result, 1):
            wrong = grade(turn, heard)
            turns += 1
            passed += not wrong
            mark = "ok  " if not wrong else "FAIL"
            print(f"{mark} {case.id} #{n}: {'; '.join(wrong)}")
            if wrong:
                print(f"       said: {heard.said.strip()[:200]!r}  calls: {heard.calls}")
    print(f"{variant}: {passed} of {turns} turns passed")
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(prog="python -m pa_sakha_evals.front")
    parser.add_argument("--variant", choices=("current", "candidate"), default="current")
    parser.add_argument("--limit", type=int)
    parser.add_argument("--case")
    a = parser.parse_args()
    raise SystemExit(asyncio.run(main(a.variant, a.limit, a.case)))
