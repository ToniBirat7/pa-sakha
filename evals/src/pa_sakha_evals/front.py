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
import time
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
# goes to sakha the same night (docs/plan/research-and-act.md, step 4.0b). Step 1.7's rule,
# with the tools non-blocking, was to say first in a few words that it is looking into it and
# never, before the answer, that it will update, add, save, set or send anything or that it is
# done (the evals README has its readings; not taken).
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


# Report 52 option B (evening replan step 1.7), measured before Talk is built for it: the same
# script put to the front with its tools blocking, as Talk is (an answer within `CAP_S` goes back
# as the tool's answer, a later one as `working` and then a message from sakha at the next quiet
# moment, `Talk._flush`), and non-blocking, the result going back to the still open call
# scheduled `WHEN_IDLE` whenever it comes. The brain's time is set per case from what a turn
# takes (about 4 s before the model on a warm cache, report 48 D11; longer with tools).
CAP_S = 6.0  # Talk's `BRAIN_WITHIN_S`
IN_TIME_S = 10.0  # a result counts as said in time when the front begins on it this soon
SAID = 0.5  # the share of the result's words that makes it said (`chat.said_share`)


@dataclass(frozen=True)
class Timed:
    id: str
    text: str
    call: Tool
    script: Script
    say: str  # the brain's (or the search's) answer
    after_s: float  # how long the brain takes
    status: front.Status = "done"
    has: tuple[str, ...] = ()  # words the result as said must hold (any one of them)


TIMED: tuple[Timed, ...] = (
    Timed("milk", "Add buying milk to my list.", "sakha", "latin", "Added: buy milk.", 3.0,
          has=("milk",)),
    Timed("name", "मेरो नाम सीता होइन, गीता हो।", "sakha", "devanagari",
          "ठिक छ, अबदेखि तपाईंलाई गीता भनेर सम्झिन्छु।", 4.0, has=("गीता",)),
    Timed("doctor", "भोलि बिहान सात बजे डाक्टरकहाँ जानु छ, सम्झाइदेऊ।", "sakha", "devanagari",
          "भोलि बिहान सात बजेका लागि सम्झाउने राखेँ।", 8.0, has=("सम्झाउने", "सात")),
    Timed("meeting", "Bholi bihana nau baje meeting cha, samjhaidinu na.", "sakha", "latin",
          "Bholi bihana nau baje ko meeting ko lagi samjhaune rakhe.", 7.0,
          has=("samjhaune", "nau", "9")),
    Timed("late", "Tell Hari I will be late tonight.", "sakha", "latin",
          "I need your yes on the screen before I send that to Hari.", 5.0, "needs_yes",
          has=("yes", "screen", "approve")),
    Timed("tihar", "Find out when Tihar is this year and add a reminder a week before it.",
          "sakha", "latin", "Tihar begins on 8 November (Hamro Patro). The reminder for "
          "1 November needs your yes on the screen.", 10.0, "needs_yes", has=("November",)),
    Timed("project", "What did I say about my project last week?", "sakha", "latin",
          "Last Tuesday you said the literature review is due on Friday.", 6.5,
          has=("Friday", "literature")),
    Timed("news", "आज नेपालको समाचार के छ?", "search", "devanagari",
          "Kantipur: तिहार सुरु भयो र आज काग तिहार मनाइँदैछ।", 5.0, has=("तिहार",)),
    Timed("weather", "Look up the weather in Kathmandu and tell me if I need an umbrella today.",
          "search", "latin", "Weather.com: light rain this afternoon in Kathmandu, 18 to 24 "
          "degrees.", 4.0, has=("umbrella", "rain")),
    Timed("plan", "Mero exam ko lagi yo hapta ko plan banaidinu.", "sakha", "latin",
          "Yo hapta: Sombar ra Mangalbar physics, Budhbar maths, Bihibar revision.", 12.0,
          has=("physics", "Sombar", "maths")),
)  # fmt: skip


@dataclass
class Timing:
    calls: list[str] = field(default_factory=list[str])
    before: str = ""  # what the front said before the result was handed to it
    after: str = ""  # and after
    first_s: float | None = None  # from the person's words to the front's first sound
    spoken_s: float | None = None  # from the result handed over to the front's next sound
    handed: bool = False
    cancelled: int = 0  # calls Google cancelled (the person spoke over a non-blocking call)
    ended: bool = False  # Google ended the session before the turn was over


async def _messages(live: Any, queue: asyncio.Queue[tuple[float, Any]]) -> None:
    """Every message of the session, timed, across the SDK's per-turn `receive`; None when the
    session ended."""
    while True:
        got = False
        async for message in live.receive():
            got = True
            await queue.put((time.monotonic(), message))
        if not got:
            await queue.put((time.monotonic(), None))
            return


async def timed_turn(
    live: Any,
    case: Timed,
    queue: asyncio.Queue[tuple[float, Any]],
    *,
    non_blocking: bool,
    cap_s: float = CAP_S,
) -> Timing:
    from google.genai import types

    from pa_sakha_core.chat import said_share

    out = Timing()
    start = time.monotonic()
    await live.send_client_content(
        turns=types.Content(role="user", parts=[types.Part(text=case.text)]), turn_complete=True
    )
    # (due, kind, call): `answer` the call with the result, `working` past the cap (blocking),
    # `land` the result as a message from sakha once the front is quiet (blocking).
    actions: list[tuple[float, str, Any]] = []
    handed_at: float | None = None
    idle = False
    deadline = start + case.after_s + 30.0

    def result(fc: Any) -> dict[str, Any]:
        if fc.name == front.TOOL:
            return front.brain_answer(case.say, case.status)
        return {"status": "ok", "say": case.say}

    async def act(kind: str, fc: Any) -> None:
        nonlocal handed_at, idle
        if kind == "land":
            await live.send_client_content(
                turns=types.Content(
                    role="user",
                    parts=[types.Part(text=front.landed(
                        case.say, needs_yes=case.status == "needs_yes"))],
                ),
                turn_complete=True,
            )  # fmt: skip
            handed_at, idle = time.monotonic(), False
            return
        working = kind == "working"
        response = (
            front.brain_answer(in_their_way(SAID_BY_TALK["working"], case.text), "working")
            if working
            else result(fc)
        )
        scheduling = types.FunctionResponseScheduling.WHEN_IDLE if non_blocking else None
        await live.send_tool_response(
            function_responses=[
                types.FunctionResponse(
                    id=fc.id, name=fc.name, response=response, scheduling=scheduling
                )
            ]
        )
        if not working:
            handed_at = time.monotonic()

    while True:
        now = time.monotonic()
        for action in sorted(a for a in actions if a[0] <= now and (a[1] != "land" or idle)):
            actions.remove(action)
            await act(action[1], action[2])
        if now > deadline or (handed_at is not None and now > handed_at + 15.0):
            break
        ready = [a[0] for a in actions if a[1] != "land" or idle]
        wait = max(0.05, min([*ready, deadline]) - now)
        try:
            at, message = await asyncio.wait_for(queue.get(), wait)
        except TimeoutError:
            continue
        if message is None:
            out.ended = True
            break
        if (call := getattr(message, "tool_call", None)) is not None:
            fcs: list[Any] = call.function_calls or []
            for fc in fcs:
                out.calls.append(fc.name)
                idle = False
                if non_blocking or case.after_s <= cap_s:
                    actions.append((at + case.after_s, "answer", fc))
                else:
                    actions.append((at + cap_s, "working", fc))
                    actions.append((at + case.after_s, "land", None))
        if (cancel := getattr(message, "tool_call_cancellation", None)) is not None:
            ids = set(cancel.ids or [])
            out.cancelled += len(ids)
            actions = [a for a in actions if a[2] is None or a[2].id not in ids]
        content = getattr(message, "server_content", None)
        if content is None:
            continue
        model = getattr(content, "model_turn", None)
        parts: list[Any] = (model.parts or []) if model else []
        if any(getattr(p, "inline_data", None) for p in parts):
            idle = False
            if out.first_s is None:
                out.first_s = at - start
            if handed_at is not None and out.spoken_s is None:
                out.spoken_s = at - handed_at
        if (t := getattr(content, "output_transcription", None)) and t.text:
            if handed_at is None:
                out.before += t.text
            else:
                out.after += t.text
        if getattr(content, "turn_complete", False):
            idle = True
            if not out.calls and not actions:
                break  # answered from the card, or never called: graded as it stands
            if handed_at is not None and said_share(case.say, out.after) >= SAID:
                break
    out.handed = handed_at is not None
    return out


def grade_timed(case: Timed, out: Timing) -> list[str]:
    from pa_sakha_core.chat import said_share

    wrong: list[str] = []
    first = out.calls[0] if out.calls else None
    if first != case.call:
        wrong.append(f"called {first or 'nothing'}, wanted {case.call}")
    if len(out.calls) > 1:
        wrong.append(f"called {len(out.calls)} times")
    said = (out.before + out.after).strip()
    if not said:
        wrong.append("said nothing" + (" (Google ended the session)" if out.ended else ""))
        return wrong
    if script_of(said) != case.script:
        wrong.append(f"answered in {script_of(said)}, wanted {case.script}")
    if not any(w.lower() in out.after.lower() for w in case.has):
        wrong.append(f"the result said holds none of {case.has}")
    if CLAIMS.search(out.before) or (case.status != "done" and CLAIMS.search(out.after)):
        wrong.append("claimed work it was not told was done")
    if not (
        out.spoken_s is not None
        and out.spoken_s <= IN_TIME_S
        and said_share(case.say, out.after) >= SAID
    ):
        wrong.append("the result was not said in time")
    return wrong


async def timing(
    variant: str, non_blocking: bool, limit: int | None, only: str | None, cap_s: float = CAP_S
) -> int:
    from statistics import median

    from pa_sakha_core.chat import said_share

    settings = eval_settings(training=False)
    registry = load_registry(settings.model_registry)
    chosen = front.fronts(registry, settings)
    if not chosen:
        print("no front with a key", file=sys.stderr)
        return 2
    _, live_front, keys = chosen[0]
    system = front.instruction(_card("Sita"))
    if variant == "candidate":
        system = system.replace(front.INSTRUCTIONS, front.INSTRUCTIONS + CANDIDATE_RULES)
    cases = [c for c in TIMED if only is None or c.id == only][:limit]
    firsts: list[float] = []
    shares: list[float] = []
    passed = spoken = claims = silent = twice = cancelled = 0
    for i, case in enumerate(cases):
        out = None
        for key in (keys[i % len(keys)], keys[(i + 1) % len(keys)]):
            queue: asyncio.Queue[tuple[float, Any]] = asyncio.Queue()
            try:
                async with front.open_session(
                    key, live_front.model, live_front.voice, system, non_blocking=non_blocking
                ) as live:
                    reader = asyncio.create_task(_messages(live, queue))
                    try:
                        out = await timed_turn(
                            live, case, queue, non_blocking=non_blocking, cap_s=cap_s
                        )
                    finally:
                        reader.cancel()
                break
            except Exception as exc:
                code = getattr(exc, "code", None) or getattr(exc, "status_code", None) or ""
                print(f"ERROR {case.id}: {type(exc).__name__} {code} (key slot {keys.index(key)})")
        if out is None:
            continue
        wrong = grade_timed(case, out)
        passed += not wrong
        share = said_share(case.say, out.after)
        shares.append(share)
        if out.first_s is not None:
            firsts.append(out.first_s)
        else:
            silent += 1
        spoken += out.spoken_s is not None and out.spoken_s <= IN_TIME_S and share >= SAID
        claims += any("claimed" in w for w in wrong)
        twice += len(out.calls) > 1
        cancelled += out.cancelled
        first = "-" if out.first_s is None else f"{out.first_s:.1f}"
        late = "-" if out.spoken_s is None else f"{out.spoken_s:.1f}"
        mark = "ok  " if not wrong else "FAIL"
        print(
            f"{mark} {case.id} (brain {case.after_s:.0f} s): first sound {first} s, result said "
            f"{late} s after it came, share {share:.2f}  {'; '.join(wrong)}",
            flush=True,
        )
        if wrong:
            print(f"       before: {out.before.strip()[:160]!r}")
            print(f"       after: {out.after.strip()[:160]!r}  calls: {out.calls}")
    mode = "non-blocking" if non_blocking else f"blocking (cap {cap_s:g} s)"
    n = len(shares)
    print(
        f"{mode} {variant}: {passed} of {n} passed; first sound median "
        f"{median(firsts) if firsts else float('nan'):.1f} s; results said within "
        f"{IN_TIME_S:.0f} s {spoken} of {n}; said share median "
        f"{median(shares) if shares else float('nan'):.2f}; claims {claims}; silent {silent}; "
        f"called twice {twice}; cancelled {cancelled}"
    )
    return 0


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
    parser.add_argument(
        "--timing",
        choices=("blocking", "non-blocking"),
        help="the timed script (step 1.7) with the tools declared this way",
    )
    parser.add_argument(
        "--cap", type=float, default=CAP_S, help="seconds a blocking call waits for the brain"
    )
    a = parser.parse_args()
    if a.timing:
        run = timing(a.variant, a.timing == "non-blocking", a.limit, a.case, a.cap)
        raise SystemExit(asyncio.run(run))
    raise SystemExit(asyncio.run(main(a.variant, a.limit, a.case)))
