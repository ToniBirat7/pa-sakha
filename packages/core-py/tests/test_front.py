"""The spoken front's card (pa_sakha_core.front)."""

from pa_sakha_core.chat import said_share
from pa_sakha_core.front import INSTRUCTIONS, KEPT_BACK, devanagari_as, kept_back, no_ids
from pa_sakha_core.search import withheld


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
