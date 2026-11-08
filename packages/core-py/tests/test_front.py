"""The spoken front's card (pa_sakha_core.front)."""

from typing import Any

import pytest

from pa_sakha_core.chat import said_share
from pa_sakha_core.front import (
    INSTRUCTIONS,
    KEPT_BACK,
    LANDED,
    LANDED_YES,
    brain_answer,
    devanagari_as,
    kept_back,
    landed,
    no_ids,
    open_session,
    turn_status,
)
from pa_sakha_core.search import withheld


def test_a_session_opens_on_the_set_api_version(monkeypatch: pytest.MonkeyPatch) -> None:
    """ADR 0038: the Gemini API version the Live socket opens on is a setting, passed to the
    SDK's client; unset, the SDK's own stands."""
    from google import genai

    made: list[dict[str, Any]] = []

    class Live:
        def connect(self, *, model: str, config: Any) -> tuple[str, str]:
            del config
            return ("connected", model)

    class Aio:
        live = Live()

    class Client:
        aio = Aio()

        def __init__(self, **kwargs: Any) -> None:
            made.append(kwargs)

    monkeypatch.setattr(genai, "Client", Client)
    assert open_session("k", "gemini-3.8-live", "Aoede", "sys", api_version="v1alpha") == (
        "connected",
        "gemini-3.8-live",
    )
    assert open_session("k", "gemini-3.8-live", "Aoede", "sys") == ("connected", "gemini-3.8-live")
    assert made[0]["http_options"].api_version == "v1alpha"
    assert made[1]["http_options"] is None


def test_the_tools_are_blocking_unless_a_trial_asks(monkeypatch: pytest.MonkeyPatch) -> None:
    """Talk's tools are blocking (report 52, option A); the front eval's timing trial declares
    them non-blocking (option B, step 1.7)."""
    from google import genai
    from google.genai import types

    configs: list[Any] = []

    class Live:
        def connect(self, *, model: str, config: Any) -> None:
            del model
            configs.append(config)

    class Aio:
        live = Live()

    class Client:
        aio = Aio()

        def __init__(self, **kwargs: Any) -> None:
            del kwargs

    monkeypatch.setattr(genai, "Client", Client)
    open_session("k", "gemini-3.8-live", "Aoede", "sys")
    open_session("k", "gemini-3.8-live", "Aoede", "sys", non_blocking=True)
    behaviors = [{d.behavior for t in c.tools for d in t.function_declarations} for c in configs]
    assert behaviors == [{types.Behavior.BLOCKING}, {types.Behavior.NON_BLOCKING}]


def test_the_card_holds_no_figure_and_no_row_id() -> None:
    card = (
        "- Rent is Rs 25,000 a month [01a1a6bc-b6f6-7690-91d0-c804a566d327]\n"
        "- Phone 9841234567, blood pressure 130/85\n"
        "- Works on Job Pilot"
    )
    shown = kept_back(no_ids(card))
    assert "25,000" not in shown and "9841234567" not in shown and "130/85" not in shown
    assert shown.count(KEPT_BACK) == 3
    assert "01a1a6bc" not in shown and "Works on Job Pilot" in shown


def test_the_front_is_told_what_a_kept_back_figure_means() -> None:
    assert KEPT_BACK in INSTRUCTIONS


def test_a_turn_that_waits_for_a_yes_is_never_called_done() -> None:
    """ADR 0010 at the front: a turn that ended on an action waiting for approval answers
    `needs_yes` with its note, in time or landed later, and the front is told how to read it."""
    assert turn_status(held=False, needs_yes=True) == "needs_yes"
    assert turn_status(held=True, needs_yes=True) == "needs_yes"
    assert turn_status(held=True, needs_yes=False) == "held"
    assert turn_status(held=False, needs_yes=False) == "done"
    answer = brain_answer("I need your yes to send it.", "needs_yes")
    assert answer["status"] == "needs_yes" and "Never say it was done" in answer["note"]
    assert "note" not in brain_answer("Sent.")
    assert landed("Ready to send.", needs_yes=True) == f"{LANDED_YES}Ready to send.]"
    assert landed("Sent.") == f"{LANDED}Sent.]"
    assert "needs_yes:" in INSTRUCTIONS


def test_the_share_of_a_reply_said_as_written() -> None:
    reply = "Done. I will remind you to call Sita tomorrow at 9."
    assert said_share(reply, reply) == 1.0
    assert said_share(reply, "Done, I will remind you to call Sita tomorrow at nine.") == 10 / 11
    assert said_share(reply, "Okay! Anything else?") == 0.0


def test_devanagari_is_told_as_hindi_or_nepali_by_its_own_words() -> None:
    assert devanagari_as("आप 2070 साल में जन्मे थे, तो आप अभी 13 साल के हैं।") == "hindi"
    assert devanagari_as("तपाईं २०७० सालमा जन्मनुभएको हो भने अहिले १३ वर्ष हुन्छ।") == "nepali"
    assert devanagari_as("म ठिक छु, तपाईंलाई कस्तो छ?") == "nepali"
    assert devanagari_as("Okay, Sakha here.") is None
    assert devanagari_as("नमस्ते") is None


def test_a_search_never_carries_a_figure_or_the_persons_intimate_life() -> None:
    assert withheld("Nepal news today") is None
    assert withheld("Nepal budget 2026") is None  # a year is no one's figure
    assert withheld("rate cut home loan Rs 40,00,000") == "figures"
    assert withheld("call 9841234567 back") == "figures"
    assert withheld("how to get over a breakup") == "personal"
