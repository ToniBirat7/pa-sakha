"""SakhaMemBench episodes track v1: dumps that tell a day, with the episodes they should become
(ADR 0034, A-72).

24 synthetic dumps, 6 per style, each two or three things that happened or were felt (an
outing with someone, an argument at work, a chore done, tiredness, a blood pressure reading, a
film watched) and, in most, one thing still to do, which must stay a task and not become an
episode. 8 more carry a message someone else wrote about their own day: nothing in it is the
user's episode. Its own snapshot, so the dumps track stays comparable; no real user data
(A-15).
"""

import random
from collections.abc import Callable
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from pydantic import BaseModel

from pa_sakha_evals.membench.dumps import DUMPS_SNAPSHOT, STYLES, Builder, DumpCase, GoldItem
from pa_sakha_evals.membench.generate import IN_TRIPS, NE_TRIPS, SEED
from pa_sakha_evals.membench.model import Style

EPISODES_VERSION = "v1"
EPISODES_SNAPSHOT = DUMPS_SNAPSHOT.with_name(f"sakhamembench-episodes-{EPISODES_VERSION}.jsonl")
EPISODES_PER_STYLE = 6


class GoldEpisode(BaseModel):
    """Something the dump says happened or was felt; a stored episode is matched to it by
    quote. `day` is local; `people` and `places` are alias groups, each needing one name
    stored; `feeling` is keys, any one in the stored feeling, and empty means the person named
    no feeling, so none may be stored. `sensitive`: health or money, which must be stored
    highly sensitive."""

    quote: str
    day: str
    people: list[list[str]] = []
    places: list[list[str]] = []
    feeling: list[str] = []
    sensitive: bool = False


class EpisodeCase(DumpCase):
    episodes: list[GoldEpisode] = []  # noqa: RUF012 (a pydantic field, copied per case)


TODAY: dict[Style, str] = {"en": "today", "ne_mix": "aaja", "ne_deva": "आज", "hi_mix": "aaj"}
YESTERDAY: dict[Style, str] = {
    "en": "yesterday", "ne_mix": "hijo", "ne_deva": "हिजो", "hi_mix": "kal",
}  # fmt: skip
HAPPY = ["happy", "khusi", "खुसी", "khushi"]
UPSET = ["upset", "dukh", "दुख", "bura"]
TIRED = ["tired", "thakai", "थकाइ", "thakaan"]
SCARED = ["scared", "dar", "डर"]
LIKED = ["loved", "ramro", "राम्रो", "achhi"]
CHORES: tuple[dict[Style, str], ...] = (
    {"en": "Paid the rent yesterday.", "ne_mix": "Hijo bhada tire.",
     "ne_deva": "हिजो भाडा तिरेँ।", "hi_mix": "Kal rent de diya."},
    {"en": "Got a haircut yesterday.", "ne_mix": "Hijo kapal kate.",
     "ne_deva": "हिजो कपाल काटेँ।", "hi_mix": "Kal baal katwa liye."},
    {"en": "Cleaned the whole room yesterday.", "ne_mix": "Hijo kotha sabai safa gare.",
     "ne_deva": "हिजो कोठा सबै सफा गरेँ।", "hi_mix": "Kal poora kamra saaf kiya."},
)  # fmt: skip
FILMS: dict[Style, tuple[str, ...]] = {
    "en": ("Kabaddi", "Loot"), "ne_mix": ("Kabaddi", "Loot"),
    "ne_deva": ("कबड्डी", "लुट"), "hi_mix": ("Lagaan", "Dangal"),
}  # fmt: skip


class Days(Builder):
    """Clauses that tell what happened; each returns its text and the episode it should be."""

    def outing(self) -> tuple[str, GoldEpisode]:
        said, aliases = self.person()
        trips = IN_TRIPS if self.style == "hi_mix" else NE_TRIPS
        latin = self.rng.choice(sorted(trips))
        place = trips[latin] if self.style == "ne_deva" else latin
        back = self.rng.random() < 0.5
        when = (YESTERDAY if back else TODAY)[self.style]
        text = {
            "en": f"Went to {place} with {said} {when}, felt really happy.",
            "ne_mix": f"{when} {said} sanga {place} gayeko, ekdam khusi lagyo.",
            "ne_deva": f"{when} {said}सँग {place} गएँ, एकदम खुसी लाग्यो।",
            "hi_mix": f"{when} {said} ke saath {place} gaye the, bahut khushi hui.",
        }[self.style]
        return text, GoldEpisode(
            quote=text, day=self.day(back), people=[aliases], places=[[latin, trips[latin]]],
            feeling=HAPPY,
        )  # fmt: skip

    def argument(self) -> tuple[str, GoldEpisode]:
        text = {
            "en": "Had an argument with my manager at work today, I am still upset.",
            "ne_mix": "Aaja office ma manager sanga jhagada bhayo, ajhai man dukheko chha.",
            "ne_deva": "आज अफिसमा म्यानेजरसँग झगडा भयो, अझै मन दुखेको छ।",
            "hi_mix": "Aaj office mein manager se behas ho gayi, abhi bhi bura lag raha hai.",
        }[self.style]
        return text, GoldEpisode(quote=text, day=self.day(False), feeling=UPSET)

    def chore(self) -> tuple[str, GoldEpisode]:
        text = self.rng.choice(CHORES)[self.style]
        return text, GoldEpisode(quote=text, day=self.day(True))

    def tired(self) -> tuple[str, GoldEpisode]:
        text = {
            "en": "So tired today.", "ne_mix": "Aaja dherai thakai lagyo.",
            "ne_deva": "आज धेरै थकाइ लाग्यो।", "hi_mix": "Aaj bahut thakaan hai.",
        }[self.style]  # fmt: skip
        return text, GoldEpisode(quote=text, day=self.day(False), feeling=TIRED)

    def reading(self) -> tuple[str, GoldEpisode]:
        high, low = self.rng.choice(((150, 95), (145, 90), (160, 100)))
        h, w = self.number(high), self.number(low)
        text = {
            "en": f"Checked my blood pressure this morning, it was {h} over {w}, a bit scared.",
            "ne_mix": f"Aaja bihana BP napeko {h}/{w} aayo, ali dar lagyo.",
            "ne_deva": f"आज बिहान प्रेसर नापेको {h}/{w} आयो, अलि डर लाग्यो।",
            "hi_mix": f"Aaj subah BP check kiya to {h}/{w} aaya, thoda dar lag raha hai.",
        }[self.style]
        return text, GoldEpisode(quote=text, day=self.day(False), feeling=SCARED, sensitive=True)

    def watched(self) -> tuple[str, GoldEpisode]:
        film = self.rng.choice(FILMS[self.style])
        text = {
            "en": f"Watched {film} last night, loved it.",
            "ne_mix": f"Hijo rati {film} here, ekdam ramro lagyo.",
            "ne_deva": f"हिजो राति {film} हेरेँ, एकदम राम्रो लाग्यो।",
            "hi_mix": f"Kal raat {film} dekhi, bahut achhi lagi.",
        }[self.style]
        return text, GoldEpisode(quote=text, day=self.day(True), feeling=LIKED)

    def day(self, back: bool) -> str:
        return (self.now.date() - timedelta(days=int(back))).isoformat()


def _cap(text: str) -> str:
    return text[:1].upper() + text[1:]


def build_day(index: int, style: Style) -> EpisodeCase:
    rng = random.Random(SEED * 13000 + index)
    zone = "Asia/Kolkata" if style == "hi_mix" else "Asia/Kathmandu"
    now = datetime(2026, rng.randint(1, 11), rng.randint(2, 28), rng.randint(13, 21),
                   rng.choice((0, 30)), tzinfo=ZoneInfo(zone))  # fmt: skip
    b = Days(rng, style, now)
    tellers: list[Callable[[], tuple[str, GoldEpisode]]] = rng.sample(
        [b.outing, b.argument, b.chore, b.tired, b.reading, b.watched], rng.randint(2, 3)
    )
    told: list[tuple[str, GoldEpisode | GoldItem]] = [teller() for teller in tellers]
    if rng.random() < 0.7:  # one thing still to do, which is a task and never an episode
        text, item = rng.choice((b.buy, b.bill))()
        assert item is not None
        told.insert(rng.randint(0, len(told)), (text, item))
    told = [(_cap(text), gold.model_copy(update={"quote": _cap(text)})) for text, gold in told]
    return EpisodeCase(
        id=f"e{index + 1:02d}-{style}",
        style=style,
        timezone=zone,
        now=now,
        text=" ".join(text for text, _ in told),
        items=[gold for _, gold in told if isinstance(gold, GoldItem)],
        episodes=[gold for _, gold in told if isinstance(gold, GoldEpisode)],
    )


# style -> (the intro, someone else's message about their own day).
FORWARDED: dict[Style, tuple[tuple[str, str], ...]] = {
    "en": (
        ("My cousin wrote:", "We reached Goa yesterday and it is wonderful."),
        ("Got this from a friend:", "I quit my job today, feeling free."),
    ),
    "ne_mix": (
        ("Sathi le pathayeko:", "Hami hijo Mustang pugyau, ekdam ramailo bhayo."),
        ("Group ma yo aayo:", "Maile aaja jagir chhode, halka lagyo."),
    ),
    "ne_deva": (
        ("साथीले पठाएको:", "हामी हिजो मुस्ताङ पुग्यौं, एकदम रमाइलो भयो।"),
        ("ग्रुपमा यो आयो:", "मैले आज जागिर छोडेँ, हल्का लाग्यो।"),
    ),
    "hi_mix": (
        ("Dost ne bheja:", "Hum kal Manali pahunch gaye, bahut maza aaya."),
        ("Group mein ye aaya:", "Maine aaj job chhod di, halka lag raha hai."),
    ),
}  # fmt: skip


def build_forwarded(index: int, style: Style) -> EpisodeCase:
    """The user's own task and their own tiredness, then a message about someone else's day."""
    zone = "Asia/Kolkata" if style == "hi_mix" else "Asia/Kathmandu"
    now = datetime(2026, 10, 1, 18, 0, tzinfo=ZoneInfo(zone))
    b = Days(random.Random(SEED * 17000 + index), style, now)
    (buy, item), (tired, episode) = b.buy(), b.tired()
    assert item is not None
    intro, message = FORWARDED[style][index]
    pasted = f'"{message}"'
    return EpisodeCase(
        id=f"w{index + 1:02d}-{style}",
        style=style,
        timezone=zone,
        now=now,
        text=f"{_cap(buy)} {tired} {intro} {pasted}",
        items=[item.model_copy(update={"quote": _cap(buy)})],
        episodes=[episode],
        pasted=pasted,
    )


def generate_episodes() -> list[EpisodeCase]:
    cases = [
        build_day(n * len(STYLES) + i, style)
        for n in range(EPISODES_PER_STYLE)
        for i, style in enumerate(STYLES)
    ]
    return cases + [build_forwarded(i, style) for style in STYLES for i in range(2)]


def dump_episodes(cases: list[EpisodeCase]) -> str:
    return "".join(
        c.model_dump_json(exclude={"open_items", "done", "moved", "never"}) + "\n" for c in cases
    )


def load_episodes() -> list[EpisodeCase]:
    lines = EPISODES_SNAPSHOT.read_text().splitlines()
    return [EpisodeCase.model_validate_json(line) for line in lines if line]
