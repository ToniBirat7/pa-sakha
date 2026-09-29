"""The typed small decisions Sakha asks the decider tier (ADR 0004, #36).

Each decision is a model of `bool`, `Literal` and bounded-number fields, so a language model
answers it as structured output and a decision model (Jev, on trial) as typed questions with
calibrated probabilities. Each has a default for when no model answers, and a labelled set in
`pa_sakha_evals.decider` that decides its threshold before any code path relies on it.
"""

from pydantic import BaseModel, Field


class TurnRoute(BaseModel):
    """Which tier should answer this message. The fast model has every tool and answers one
    action or one lookup; the agent model is for work whose later steps depend on earlier
    ones."""

    # Both free models said yes to single actions on the user's own things (a reminder, a
    # list, a date) while this read "several steps over the user's items" (report 15 section 5).
    needs_agent: bool = Field(
        description=(
            "True only if answering takes several dependent steps: reading many items and "
            "then changing or planning them, moving a batch of tasks, building a plan across "
            "days or weeks, weighing options against the user's goals, or reviewing a past "
            "period. False for one action or one lookup, even on the user's own reminders, "
            "lists, calendar, people or memory (set or snooze one reminder, capture, change "
            "or finish one item, ask what is on a list or when or who something is), and "
            "for greetings, thanks and general questions"
        )
    )


TURN_ROUTE_DEFAULT = TurnRoute(needs_agent=False)  # the fast tier handles tools too


def yes_probability(answer: bool, confidence: float | None, threshold: float = 0.5) -> float:
    """The probability of yes behind a thresholded answer. A decision model reports confidence
    as the distance from the threshold, 0 at the threshold and 1 at certainty; a language
    model reports none, so its answer counts as certain."""
    if confidence is None:
        return 1.0 if answer else 0.0
    return threshold + (1 - threshold) * confidence if answer else threshold * (1 - confidence)
