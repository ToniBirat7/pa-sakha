from datetime import UTC, datetime, time
from zoneinfo import ZoneInfo

from pa_sakha_core.db.models import UserSettings
from pa_sakha_core.later import comes_back

KTM = ZoneInfo("Asia/Kathmandu")
SETTINGS = UserSettings(
    timezone="Asia/Kathmandu", morning_at=time(7, 0), evening_at=time(20, 0), weekly_day=6
)


def _at(day: int, hour: int, minute: int = 0) -> datetime:
    """October 2026 in Kathmandu: the 8th is a Thursday, the 11th a Sunday."""
    return datetime(2026, 10, day, hour, minute, tzinfo=KTM)


def test_a_question_comes_back_at_the_next_morning_or_evening() -> None:
    assert comes_back("question", 1, _at(8, 12), SETTINGS) == _at(8, 20)
    assert comes_back("approval", 1, _at(8, 21), SETTINGS) == _at(9, 7)
    assert comes_back("question", 1, _at(8, 20), SETTINGS) == _at(9, 7)  # not this moment


def test_a_fact_comes_back_at_the_next_evening() -> None:
    assert comes_back("fact", 1, _at(8, 6), SETTINGS) == _at(8, 20)
    assert comes_back("fact", 1, _at(8, 23, 30), SETTINGS) == _at(9, 20)


def test_put_off_twice_a_card_waits_for_the_weekly_review() -> None:
    assert comes_back("question", 2, _at(8, 12), SETTINGS) == _at(11, 20)
    assert comes_back("fact", 3, _at(11, 21), SETTINGS) == _at(18, 20)


def test_without_settings_the_defaults_hold_in_utc() -> None:
    noon = datetime(2026, 10, 8, 12, tzinfo=UTC)
    assert comes_back("fact", 1, noon, None) == datetime(2026, 10, 8, 21, tzinfo=UTC)
