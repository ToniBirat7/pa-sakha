"""The app's own reader on the suite's pages (B6, report 26): what of a page is in the text
the reader writes out.

The app's reader (`pa_sakha_core.reading`) is asked for no fields: it writes the page out,
and that text is what is kept. So this measures the kept text and not an answer to a
question: a gold field counts as found when a line of the text, or the end of a line after
its label, is that value by the suite's own comparison (`score.right`). It says the value is
on the kept page, not that anything would attach it to the right label.
Each page is sent as its cleaned copy, the bytes the app would send.
"""

import time
from dataclasses import dataclass
from itertools import pairwise

from pydantic_ai import Agent, BinaryContent
from pydantic_ai.models import Model

from pa_sakha_core.picture import CLEANED, clean
from pa_sakha_core.reading import ASK, INSTRUCTIONS, NOTHING
from pa_sakha_core.safety import visible
from pa_sakha_core.sums import mismatch
from pa_sakha_evals.documents.cases import DocCase
from pa_sakha_evals.documents.draw import image
from pa_sakha_evals.documents.score import Gold, right

DIGITS = ("amount", "date", "time", "id")
COUNTED: tuple[str, ...] = ("gold", "found", "digits", "digits_found")


def _same(gold: Gold, piece: str) -> bool:
    try:
        return bool(piece) and right(gold, piece)
    except ValueError:
        return False


def found(gold: Gold, text: str) -> bool:
    """Whether the value is written in the text: as a line, as the end of a line (a label
    and its value share a line, with or without a colon), or as two lines that follow each
    other (a long name wraps)."""
    lines = [line.split() for line in text.splitlines() if line.strip()]
    wrapped = [one + two for one, two in pairwise(lines)]
    return any(
        _same(gold, " ".join(words[start:]).lstrip(":").strip())
        for words in lines + wrapped
        for start in range(len(words))
    )


@dataclass(frozen=True)
class Written:
    case: DocCase
    text: str
    seconds: float
    error: str | None = None

    def counts(self) -> dict[str, float]:
        """Fields the page shows, and how many of them are in the text; digit fields apart."""
        out: dict[str, float] = dict.fromkeys(COUNTED, 0.0)
        for _, gold in self.case.gold:
            if not gold.value:
                continue
            here = found(gold, self.text)
            out["gold"] += 1
            out["found"] += here
            if gold.type in DIGITS:
                out["digits"] += 1
                out["digits_found"] += here
        return out


async def write_out(model: Model, case: DocCase) -> Written:
    """One page written out by one model, asked exactly as the app asks."""
    data, _ = image(case)
    started = time.perf_counter()
    try:
        run = await Agent(model, output_type=str, instructions=INSTRUCTIONS).run(
            [ASK, BinaryContent(data=clean(data), media_type=CLEANED)]
        )
    except Exception as exc:  # an endpoint that fails is a result, not a crash of the suite
        return Written(case, "", time.perf_counter() - started, type(exc).__name__)
    text, _ = visible(run.output)
    text = "" if text.strip() == NOTHING else text.strip()
    return Written(case, text, time.perf_counter() - started)


def alarms(read: list[tuple[DocCase, str]]) -> str:
    """Of the bills a reader wrote out, how many the sum check raised an alarm on, and of
    those how many the reader had misread an amount on (a true alarm); the rest are false."""
    raised = [(case, text) for case, text in read if mismatch(text) is not None]
    true = [case for case, text in raised if not all(found(g, text) for g in case.fields.values())]
    return (
        f"{len(raised)} alarms on {len(read)} bills: {len(true)} where an amount was misread, "
        f"{len(raised) - len(true)} false"
    )
