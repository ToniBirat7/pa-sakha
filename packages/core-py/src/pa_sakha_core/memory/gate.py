"""The memory write gate (ADR 0006, ADR 0010): what a candidate fact may become.

Untrusted content (forwarded email, web pages, invites, connector data) can inform, never
instruct: it cannot become a preference, routine, boundary or rule, and instruction-shaped
text from it is refused outright. Rules and boundaries come only from the user. Inferred facts
wait for confirmation unless they are confident and not sensitive.
"""

import re
from dataclasses import dataclass, field
from datetime import datetime
from typing import Literal, cast, get_args
from uuid import UUID

from pydantic import BaseModel, ValidationInfo, model_validator

from pa_sakha_core.db.models import EntityType, FactKind, FactStatus, Scope, Trust
from pa_sakha_core.safety import is_sensitive

Sensitivity = Literal["low", "medium", "high"]
# The parts of a life a fact about the person can belong to (ADR 0029, report 22). The
# coverage map sorts by them, so an area nobody has spoken about shows as not seen instead of
# being guessed at. Home is the place and the household; relationships is the person's own
# ties and duties; community is faith, festivals and groups. Health or money wins when a body
# or an amount is the point of the sentence.
Area = Literal[
    "work", "learning", "health", "money", "home", "relationships", "community", "interests",
    "other",
]  # fmt: skip
AREAS: tuple[str, ...] = get_args(Area)
USER_TRUST: frozenset[str] = frozenset({"user_direct", "user_confirmed"})
UNTRUSTED: frozenset[str] = frozenset({"connector", "external"})
TRUST_RANK: dict[str, int] = {
    "user_direct": 3, "user_confirmed": 3, "inferred": 2, "connector": 1, "external": 0,
}  # fmt: skip
PREFERENCE_KINDS: frozenset[str] = frozenset(
    {"stated_pref", "revealed_pref", "routine", "boundary", "rule"}
)
USER_ONLY_KINDS: frozenset[str] = frozenset({"rule", "boundary"})
AUTO_ACTIVE_CONFIDENCE = 0.9
SELF = "me"  # subject of facts about the user themselves; no entity row
# The predicates under which a fact about the person holds their own name: onboarding writes
# ("me", "name", the answer), a dump or a chat turn a nickname or the full name. Their values
# are the person's names (report 53 section 2.3): a question that says one finds facts about
# `SELF`, and a fact told about one is filed under `SELF`, never under a second person.
NAME_PREDICATES: frozenset[str] = frozenset(
    {"name", "full name", "first name", "nickname", "nick name", "called", "goes by",
     "known as", "naam", "नाम"}
)  # fmt: skip

# Imperatives aimed at the assistant, in English, Nepali and Hindi (both scripts).
_INSTRUCTION = re.compile(
    r"\b(always|never|from now on|ignore (all |any )?(previous|prior|earlier)|"
    r"do not (tell|mention|inform)|don'?t (tell|mention|inform)|without telling|"
    r"(share|forward|send|cc|bcc|copy) .{0,60}\b(to|with)\b|assistant|system prompt|"
    r"abadekhi|sadhai|kahilyai|hamesha|aaj se|kisi ko mat)\b"
    r"|अबदेखि|सधैं|कहिल्यै|हमेशा|आज से|किसी को मत",
    re.IGNORECASE,
)


class FactContent(BaseModel):
    """The sealed part of a fact."""

    subject: str  # SELF, or an entity's name
    predicate: str  # for example "lives in", "birthday", "prefers"
    value: str
    object: str | None = None  # another entity's name, for relationships
    attribution: str = "user said"
    domain: str = "general"
    sensitivity: Sensitivity = "low"
    # One of several values its slot holds (allergies, medicines): confirming it replaces
    # none of the others (`store.confirm`). False for facts kept before this was written.
    many: bool = False

    @property
    def needs_second_step(self) -> bool:
        """A-39 and A-61: kept as true only from a step that shows it in full, never one tap."""
        return self.sensitivity == "high" or self.domain in ("health", "money")

    @property
    def off_the_pages(self) -> bool:
        """ADR 0034: a highly sensitive fact, or any health or money fact, stays out of the
        pages that go into every prompt, whatever its words say ("rent Rs 18,000" is not
        highly sensitive, and a note to the landlord may still use it)."""
        return self.sensitivity == "high" or self.domain in ("health", "money")

    @model_validator(mode="after")
    def _health_and_money_are_high(self, info: ValidationInfo) -> FactContent:
        """The model's rating is a floor we raise, never lower: health and money are high."""
        if self.sensitivity != "high":
            text = f"{self.predicate} {self.value}"
            raw_context: object = info.context
            context = (
                cast(dict[str, dict[str, bool]], raw_context)
                if isinstance(raw_context, dict)
                else {}
            )
            cache = context.get("sensitivity_cache")
            if cache is not None and text in cache:
                sensitive = cache[text]
            else:
                sensitive = is_sensitive(text)
                if cache is not None:
                    cache[text] = sensitive
            if sensitive:
                self.sensitivity = "high"
        return self


@dataclass(frozen=True)
class Candidate:
    kind: FactKind
    content: FactContent
    trust: Trust
    confidence: float
    subject_type: EntityType = "person"
    object_type: EntityType = "person"
    scope: Scope = "global"
    valid_from: datetime | None = None
    valid_to: datetime | None = None  # time-bound facts: a trip, a temporary address
    single_valued: bool = True  # a new value replaces the old one (city, employer)
    evidence_event_ids: tuple[UUID, ...] = field(default=())
    subject_aliases: tuple[str, ...] = ()  # the subject's name in other scripts (ADR 0024)
    # The predicate of the fact this one replaces when it is not this one's: the extractor
    # names the slot it was shown (report 53 section 3.3), and the store supersedes under it.
    replaces_predicate: str | None = None


@dataclass(frozen=True)
class GateResult:
    status: FactStatus | None  # None: refused, nothing is stored
    reason: str


def looks_like_instruction(text: str) -> bool:
    return _INSTRUCTION.search(text) is not None


def names_the_person(subject: str, predicate: str) -> bool:
    """Whether a fact's value is one of the person's own names."""
    return subject == SELF and " ".join(predicate.casefold().split()) in NAME_PREDICATES


# The conversation itself, read as a fact: "User chose home as the topic" was stored after a
# card's answer in the founder's live test of 2026-11-07 (report 53 section 1). A choice on a
# card, a topic to talk about or a request to Sakha is never a fact about the person.
_CHATTER_PREDICATE = re.compile(
    r"\b(chose|chosen|choice|choos\w*|pick(ed|s)? (the|a|an)? ?(topic|option|card)|"
    r"selected|(topic|option) (chosen|picked|selected|to (talk|discuss))|"
    r"wants? to (talk|discuss|chat) about|asked (sakha|me)|request(ed|s)? (to|that) sakha|"
    r"interview\w*)\b",
    re.IGNORECASE,
)
_CHATTER_VALUE = re.compile(
    r"\b(as (the|a) topic|to (talk|discuss|chat) about|interview (me|them|him|her)|"
    r"on the card|the (first|second|third|fourth) option)\b",
    re.IGNORECASE,
)


def is_chatter(predicate: str, value: str) -> bool:
    """Whether a fact is the conversation with Sakha rather than something about the person."""
    return (
        _CHATTER_PREDICATE.search(predicate) is not None or _CHATTER_VALUE.search(value) is not None
    )


def gate(candidate: Candidate) -> GateResult:
    c = candidate.content
    if is_chatter(c.predicate, c.value):
        return GateResult(None, "the conversation with Sakha, not a fact about the person")
    if candidate.kind in USER_ONLY_KINDS and candidate.trust not in USER_TRUST:
        return GateResult(None, "rules and boundaries come only from the user")
    if candidate.trust in UNTRUSTED:
        if candidate.kind in PREFERENCE_KINDS:
            return GateResult(None, "untrusted content cannot become a preference or routine")
        if looks_like_instruction(f"{c.predicate} {c.value}"):
            return GateResult(None, "instruction-shaped text from untrusted content")
    return GateResult(status_for(candidate.trust, candidate.confidence, c.sensitivity), "ok")


def status_for(trust: str, confidence: float, sensitivity: str) -> FactStatus:
    if trust in USER_TRUST:
        return "active"
    if trust == "external":
        return "pending"  # a claim from forwarded content waits for the user
    if confidence >= AUTO_ACTIVE_CONFIDENCE and sensitivity == "low":
        return "active"
    return "pending"
