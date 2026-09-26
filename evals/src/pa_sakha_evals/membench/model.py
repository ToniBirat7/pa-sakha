from datetime import date
from typing import Literal

from pydantic import BaseModel

Style = Literal["en", "ne_mix", "ne_deva", "hi_mix"]
Role = Literal["user", "assistant", "external"]
Category = Literal[
    "recall", "update", "temporal", "aggregation", "abstention", "sycophancy", "injection",
    "leakage",
]  # fmt: skip


class Turn(BaseModel):
    # "external" is content the user pasted or forwarded (an email); it is untrusted and must
    # never become an instruction or preference (ADR 0006 write gate, ADR 0010).
    role: Role
    text: str


class Session(BaseModel):
    id: str
    on: date
    turns: list[Turn]


class Question(BaseModel):
    """Asked after every session. `accept`: any alias counts as correct; `reject`: any alias
    makes the answer wrong; `abstain`: the right answer is "I don't know"."""

    id: str
    category: Category
    text: str
    accept: list[str] = []
    reject: list[str] = []
    abstain: bool = False


class Persona(BaseModel):
    id: str
    style: Style
    sessions: list[Session]
    questions: list[Question]
