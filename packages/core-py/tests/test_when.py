from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from pa_sakha_core.memory.when import asked_window

KTM = ZoneInfo("Asia/Kathmandu")
# Tuesday 3 November 2026, 08:45 in Kathmandu.
NOW = datetime(2026, 11, 3, 3, 0, tzinfo=UTC)


def days(question: str) -> tuple[str, str] | None:
    window = asked_window(question, NOW, KTM)
    if window is None:
        return None
    start, end = window
    return start.date().isoformat(), (end - timedelta(days=1)).date().isoformat()


@pytest.mark.parametrize(
    ("question", "first", "last"),
    [
        ("What did I tell you today?", "2026-11-03", "2026-11-03"),
        ("What did I tell you yesterday?", "2026-11-02", "2026-11-02"),
        ("Hijo maile ke bhaneko thiye?", "2026-11-02", "2026-11-02"),
        ("हिजो मैले के भनेको थिएँ?", "2026-11-02", "2026-11-02"),
        ("What did I say the day before yesterday?", "2026-11-01", "2026-11-01"),
        ("Asti ke kura gareko thiyo?", "2026-11-01", "2026-11-01"),
        ("2 din agadi ke bhaneko thiye?", "2026-11-01", "2026-11-01"),
        ("३ दिन अघि के भनेँ?", "2026-10-31", "2026-10-31"),
        ("What did I say 5 days ago?", "2026-10-29", "2026-10-29"),
        ("What did I say last week?", "2026-10-25", "2026-10-31"),  # Sunday to Saturday
        ("Gaeko hapta maile ke plan gareko thiye?", "2026-10-25", "2026-10-31"),
        ("यो हप्ता मैले के के भनें?", "2026-11-01", "2026-11-03"),
        ("What did I mention on Wednesday?", "2026-10-28", "2026-10-28"),
        ("Mangalbar ke bhaneko thiye?", "2026-10-27", "2026-10-27"),  # today is Tuesday
        ("What have I told you recently?", "2026-10-27", "2026-11-03"),
    ],
)
def test_a_question_names_the_days_it_asks_about(question: str, first: str, last: str) -> None:
    assert days(question) == (first, last)


@pytest.mark.parametrize(
    "question",
    [
        "Where does Hari live?",
        "When is Sita's birthday?",  # a date asked for, not a time asked about
        "What did I say yesterday and today?",  # two days: not one window
        "What did I say last month?",  # months are not read (Bikram Sambat or Gregorian)
        "What did I say 400 days ago?",
        "Gaeko mahina ke bhayo?",
    ],
)
def test_no_window_where_none_is_named_or_it_is_in_doubt(question: str) -> None:
    assert days(question) is None


def test_the_day_is_the_persons_own() -> None:
    # 20:00 UTC on 2 November is already 3 November in Kathmandu.
    late = datetime(2026, 11, 2, 20, 0, tzinfo=UTC)
    window = asked_window("today", late, KTM)
    assert window is not None and window[0].date().isoformat() == "2026-11-03"
