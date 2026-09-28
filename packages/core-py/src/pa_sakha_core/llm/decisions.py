"""The typed small decisions Sakha asks the decider tier (ADR 0004, #36).

Each decision is a model of `bool`, `Literal` and bounded-number fields, so a language model
answers it as structured output and a decision model (Jev, on trial) as typed questions with
calibrated probabilities. Each has a default for when no model answers, and a labelled set in
`pa_sakha_evals.decider` that decides its threshold before any code path relies on it.
"""

from pydantic import BaseModel, Field


class TurnRoute(BaseModel):
    """Which tier should answer this message: the fast model, or the agent model for work that
    takes several steps."""

    needs_agent: bool = Field(
        description=(
            "True if answering takes several steps over the user's items, calendar or memory, "
            "such as rescheduling many tasks, planning a week, or comparing options against "
            "their goals; False for a quick answer, one capture, a greeting, or one lookup"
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
