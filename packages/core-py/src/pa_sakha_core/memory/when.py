"""When a question asks about, read from its words with no model (hardening backlog M6).

"What did I tell you yesterday?", "Hijo maile ke bhaneko thiye?" and "हिजो मैले के भनेको थिएँ?"
ask about what was said on one day; retrieval then also looks at the facts recorded then
(`retrieve`). Only words whose span is not in doubt are read: today, yesterday, the day before,
some days ago, this week and last week (weeks start on Sunday, as in Nepal), a named weekday
(the last one before today), and "recently" (the past seven days). A month is not read: "gaeko
mahina" may mean a Bikram Sambat month or the Gregorian one. A window is in the person's own
time zone, as their days are.
"""

from datetime import date, datetime, time, timedelta, tzinfo

from pa_sakha_core.memory.text import normalize

_TODAY = frozenset({"today", "aaja", "aja", "aaj", "आज"})
_YESTERDAY = frozenset({"yesterday", "hijo", "hijoko", "हिजो", "हिजोको"})
_DAY_BEFORE = frozenset({"asti", "astiko", "अस्ति", "अस्तिको"})
_RECENTLY = frozenset(
    {"recently", "lately", "haalai", "halai", "bharkhar", "bharkharai", "हालै", "भर्खर", "भर्खरै"}
)
_AGO = frozenset({"ago", "agadi", "agaadi", "aghi", "agi", "अघि", "अगाडि", "पहिले"})
_DAYS = frozenset({"day", "days", "din", "दिन"})
_WEEK = frozenset({"week", "hapta", "hafta", "haptaa", "हप्ता", "साता"})
_LAST = frozenset({"last", "past", "previous", "gaeko", "gayeko", "gako", "gat", "गएको", "गत"})
_THIS = frozenset({"this", "yo", "yes", "यो", "यस"})
# Monday is 0, as `date.weekday()` counts.
_WEEKDAYS = {
    word: day
    for day, words in enumerate(
        (
            "monday sombar sombaar somabar सोमबार",
            "tuesday mangalbar mangalbaar मंगलबार मङ्गलबार",
            "wednesday budhabar budhbar budhabaar बुधबार",
            "thursday bihibar bihibaar bihivar बिहिबार बिहीबार",
            "friday sukrabar shukrabar sukrabaar शुक्रबार",
            "saturday sanibar shanibar sanibaar शनिबार",
            "sunday aaitabar aitabar aaitabaar आइतबार",
        )
    )
    for word in words.split()
}
_MOST_DAYS_AGO = 60

type Window = tuple[datetime, datetime]


def asked_window(question: str, now: datetime, zone: tzinfo) -> Window | None:
    """The span of time the question asks about, start inclusive and end exclusive, or None
    when it names none or names two."""
    words = normalize(question).split()
    today = now.astimezone(zone).date()
    found: list[tuple[date, date]] = []  # first day, day after the last

    def day(back: int) -> None:
        start = today - timedelta(days=back)
        found.append((start, start + timedelta(days=1)))

    for i, word in enumerate(words):
        before = words[i - 1] if i else ""
        after = words[i + 1] if i + 1 < len(words) else ""
        if word in _TODAY:
            day(0)
        elif word == "yesterday" and words[max(i - 2, 0) : i] == ["day", "before"]:
            day(2)  # "the day before yesterday"
        elif word in _YESTERDAY:
            day(1)
        elif word in _DAY_BEFORE:
            day(2)
        elif word in _RECENTLY:
            found.append((today - timedelta(days=7), today + timedelta(days=1)))
        elif word in _DAYS and before.isdigit() and after in _AGO:
            back = int(before)
            if 0 < back <= _MOST_DAYS_AGO:
                day(back)
        elif word in _WEEK and (before in _LAST or before in _THIS):
            sunday = today - timedelta(days=(today.weekday() + 1) % 7)
            if before in _LAST:
                found.append((sunday - timedelta(days=7), sunday))
            else:
                found.append((sunday, today + timedelta(days=1)))
        elif word in _WEEKDAYS:
            back = (today.weekday() - _WEEKDAYS[word]) % 7 or 7  # the last one before today
            day(back)
    spans = set(found)
    if len(spans) != 1:
        return None
    first, after_last = spans.pop()

    def at(d: date) -> datetime:
        return datetime.combine(d, time(), zone)

    return at(first), at(after_last)
