from datetime import date, timedelta

from pa_sakha_evals.membench.bs import aliases, from_bs, say, to_bs


def test_known_days_of_the_published_calendar() -> None:
    # nepalicalendar.rat32.com, checked 2026-09-30
    assert from_bs(2083, 1, 1) == date(2026, 4, 14)
    assert from_bs(2083, 6, 1) == date(2026, 9, 17)
    assert to_bs(date(2026, 9, 30)) == (2083, 6, 14)
    assert from_bs(2083, 7, 1) - from_bs(2083, 6, 1) == timedelta(days=31)


def test_every_day_round_trips_across_the_generator_years() -> None:
    day = from_bs(2080, 1, 1)
    while day < from_bs(2086, 1, 1):
        assert from_bs(*to_bs(day)) == day
        day += timedelta(days=1)


def test_how_each_style_writes_it() -> None:
    day = date(2026, 9, 30)
    assert say(day, "ne_mix") == "Asoj 14"
    assert say(day, "ne_deva") == "असोज १४ गते"
    assert aliases(day) == [["14", "१४"], ["Asoj", "Ashwin", "Ashoj", "असोज", "आश्विन"]]
