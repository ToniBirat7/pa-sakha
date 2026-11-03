"""The earlier conversation a turn reads (report 45, I4): the newest message Sakha sent unasked
and none older, and any one message up to `EARLIER_CHARS`."""

from datetime import UTC, datetime, timedelta
from uuid import uuid7

from pa_sakha_core.chat import (
    CUT,
    EARLIER_CHARS,
    ChatMessage,
    MessageContent,
    _context,  # pyright: ignore[reportPrivateUsage]
)

NOW = datetime(2026, 11, 4, 3, 0, tzinfo=UTC)


def _m(role: str, kind: str, text: str, hours: int) -> ChatMessage:
    at = NOW - timedelta(hours=hours)
    return ChatMessage(uuid7(), role, kind, at, MessageContent(text=text), False, False)


def _earlier(past: list[ChatMessage]) -> str:
    prompt = _context(NOW, None, [], [], past, [], "What first?")
    return prompt.split("Earlier conversation:\n")[1].split("\n\nWhat you know:")[0]


def test_only_the_newest_message_sakha_sent_unasked_is_read() -> None:
    past = [
        _m("assistant", "ritual:morning", "Monday's plan: the report", 50),
        _m("user", "chat", "Done with the report", 49),
        _m("assistant", "chat", "Well done.", 49),
        _m("assistant", "ritual:evening", "How did Monday go?", 40),
        _m("assistant", "reminder", "Reminder: pay rent", 30),
        _m("assistant", "ritual:morning", "Tuesday's plan: rent, then gym", 2),
        _m("user", "chat", "Rent is paid", 1),
    ]
    earlier = _earlier(past)
    assert earlier.splitlines() == [
        "user: Done with the report",
        "assistant: Well done.",
        "assistant: Tuesday's plan: rent, then gym",
        "user: Rent is paid",
    ]


def test_a_long_message_is_cut_and_says_so() -> None:
    long = "Plan: " + "call the bank about the loan papers, " * 40
    earlier = _earlier([_m("assistant", "chat", long, 3), _m("user", "chat", "ok", 2)])
    first = earlier.splitlines()[0]
    assert first.endswith(CUT) and len(first) <= len("assistant: ") + EARLIER_CHARS + len(CUT)
    assert earlier.splitlines()[1] == "user: ok"
