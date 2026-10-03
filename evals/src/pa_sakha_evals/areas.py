"""The life-area suite (ADR 0029, report 22): facts about a person and the area each belongs
under, in English and in romanised Nepali, 8 per area per language, 144 in all. The app's own
filing agent and prompt file them in batches of 18, as it files a person's facts after a
capture; a fact is right when the area matches.

Synthetic and written by one labeller, so the areas are one reading (report 22 section 4 asks
for two labellers on a shared sample; the founder's review is Q-45). Romanised Nepali is the
worst case measured for classification, so each language is reported apart.
"""

import random
from dataclasses import dataclass
from typing import Literal

from pydantic_ai.models import Model

from pa_sakha_core.memory.areas import Filing, filed_areas, filing_agent, filing_prompt
from pa_sakha_core.memory.gate import Area, FactContent

Style = Literal["en", "ne_mix"]
BATCH = 18
SEED = 22

FACTS: dict[Style, dict[Area, tuple[tuple[str, str], ...]]] = {
    "en": {
        "work": (
            ("works at", "a wholesale shop in Asan"),
            ("job", "accountant at a cooperative"),
            ("shop hours", "opens the shop at 7 every morning"),
            ("boss", "reports to Ramesh sir"),
            ("runs", "a tailoring business from home"),
            ("biggest client", "a hotel in Thamel"),
            ("works", "night shifts three days a week"),
            ("office", "is in Baneshwor"),
        ),
        "learning": (
            ("studies", "BBS second year at Shanker Dev"),
            ("preparing for", "the Lok Sewa exam"),
            ("is learning", "Japanese for the JLPT N4"),
            ("thesis topic", "microfinance in Kavre"),
            ("takes", "an online course in Excel"),
            ("applied to", "a master's programme in Australia"),
            ("tuition class", "maths every evening at 5"),
            ("wants to learn", "to ride a scooter"),
        ),
        "health": (
            ("has", "asthma since childhood"),
            ("takes", "thyroid medicine every morning"),
            ("sleeps", "about five hours a night"),
            ("is allergic to", "peanuts"),
            ("has", "lower back pain from sitting"),
            ("sees", "a physiotherapist on Saturdays"),
            ("blood pressure", "runs high"),
            ("avoids", "sugar because of diabetes"),
        ),
        "money": (
            ("salary", "35,000 a month"),
            ("pays rent of", "12,000 a month"),
            ("has a loan of", "4 lakh from the cooperative"),
            ("saves", "5,000 a month in a dhukuti"),
            ("owes", "Bikash 8,000"),
            ("monthly instalment", "9,500 for the scooter"),
            ("is owed", "20,000 by a customer"),
            ("monthly budget for food", "10,000"),
        ),
        "home": (
            ("lives in", "a rented flat in Kalanki"),
            ("lives with", "two flatmates"),
            ("landlord", "lives downstairs"),
            ("water", "comes only on alternate days"),
            ("home town", "Dharan"),
            ("flat", "is on the third floor without a lift"),
            ("does", "the cooking on weekdays"),
            ("house in the village", "needs a new roof"),
        ),
        "relationships": (
            ("is married to", "Sunita"),
            ("has", "two children, a son and a daughter"),
            ("looks after", "Buwa on weekends"),
            ("calls", "Aama every Sunday evening"),
            ("is engaged to", "Prakash, with the wedding next Mangsir"),
            ("best friend", "is Anita from school"),
            ("takes", "his daughter to school every morning"),
            ("is close to", "an elder brother who lives in Qatar"),
        ),
        "community": (
            ("fasts on", "Ekadashi"),
            ("goes to", "Pashupati every Monday"),
            ("is a member of", "the tole improvement committee"),
            ("celebrates", "Dashain at the family home in Gorkha"),
            ("volunteers at", "a blood donation camp each year"),
            ("belongs to", "a guthi in Patan"),
            ("attends", "church on Saturdays"),
            ("observes", "the Teej fast every year"),
        ),
        "interests": (
            ("likes", "old Hindi films"),
            ("plays", "futsal on Friday evenings"),
            ("reads", "Nepali novels"),
            ("follows", "Manchester United"),
            ("enjoys", "hiking around Shivapuri"),
            ("listens to", "Narayan Gopal songs"),
            ("hobby", "growing vegetables on the roof"),
            ("watches", "cooking videos on YouTube"),
        ),
        "other": (
            ("name", "Asha"),
            ("age", "27"),
            ("birthday", "12 Kartik"),
            ("speaks", "Nepali, Newari and English"),
            ("likes help that is", "short and direct"),
            ("prefers", "reminders in the morning"),
            ("is", "left-handed"),
            ("nickname", "Kanchi"),
        ),
    },
    "ne_mix": {
        "work": (
            ("kaam", "Asan ko wholesale pasal ma kaam garchu"),
            ("jagir", "sahakari ma lekhapal"),
            ("pasal", "bihana 7 baje kholchu"),
            ("hakim", "Ramesh sir"),
            ("byapar", "ghar mai silai ko kaam chalauchu"),
            ("thulo grahak", "Thamel ko euta hotel"),
            ("duty", "hapta ma tin din night shift"),
            ("office", "Baneshwor ma cha"),
        ),
        "learning": (
            ("padhai", "Shanker Dev ma BBS second year"),
            ("tayari", "Lok Sewa ko exam ko tayari gardai chu"),
            ("sikdai", "Japanese bhasa, JLPT N4 ko lagi"),
            ("thesis", "Kavre ko laghubitta barema"),
            ("course", "online Excel sikdai chu"),
            ("apply", "Australia ma masters ko lagi apply gareko"),
            ("tuition", "sadhai beluka 5 baje maths"),
            ("sikna man cha", "scooter chalauna"),
        ),
        "health": (
            ("rog", "sano dekhi dam ko samasya cha"),
            ("ausadhi", "bihana thyroid ko ausadhi khanchu"),
            ("nidra", "rati panch ghanta matra sutchu"),
            ("allergy", "badam le allergy huncha"),
            ("dukhai", "dherai basda dhad dukhcha"),
            ("upachar", "Sanibar physiotherapy janchu"),
            ("pressure", "blood pressure badhi cha"),
            ("parhej", "sugar le garda chini khadina"),
        ),
        "money": (
            ("talab", "mahina ko 35,000"),
            ("bhada", "mahina ko 12,000 tirchu"),
            ("rin", "sahakari bata 4 lakh rin liyeko"),
            ("bachat", "dhukuti ma mahina ko 5,000"),
            ("tirna baki", "Bikash lai 8,000 tirna baki cha"),
            ("kista", "scooter ko 9,500 kista"),
            ("lina baki", "euta grahak sanga 20,000 lina baki"),
            ("khana ko budget", "mahina ko 10,000"),
        ),
        "home": (
            ("basai", "Kalanki ma bhada ko flat ma baschu"),
            ("sanga basne", "duijana sathi sanga baschu"),
            ("gharbeti", "tala nai baschan"),
            ("pani", "ek din birayera matra aaucha"),
            ("ghar", "Dharan ho"),
            ("flat", "tesro talla ma cha, lift chaina"),
            ("khana pakaune", "hapta ko din ma ma nai pakauchu"),
            ("gaun ko ghar", "chhana fernu parne cha"),
        ),
        "relationships": (
            ("bibaha", "Sunita sanga bihe bhayeko"),
            ("chhorachhori", "euta chhora ra euta chhori"),
            ("herchaha", "weekend ma Buwa ko herchaha garchu"),
            ("phone", "harek Aitabar beluka Aama lai phone garchu"),
            ("engagement", "Prakash sanga bhayo, Mangsir ma bihe"),
            ("milne sathi", "school dekhi ko sathi Anita"),
            ("chhori", "bihana chhori lai school puryauchu"),
            ("dai", "Qatar ma basne dai sanga dherai najik chu"),
        ),
        "community": (
            ("brata", "Ekadashi ko brata baschu"),
            ("mandir", "harek Sombar Pashupati janchu"),
            ("samiti", "tole sudhar samiti ko sadasya"),
            ("Dashain", "Gorkha ko ghar ma manauchu"),
            ("sewa", "harek barsa raktadan karyakram ma swayamsewak"),
            ("guthi", "Patan ko guthi ma chu"),
            ("church", "Sanibar church janchu"),
            ("Teej", "harek sal Teej ko brata baschu"),
        ),
        "interests": (
            ("man parcha", "purano Hindi film"),
            ("khel", "Sukrabar beluka futsal khelchu"),
            ("padhna", "Nepali upanyas padhna man parcha"),
            ("fan", "Manchester United ko fan"),
            ("ghumna", "Shivapuri tira hiking jana man parcha"),
            ("geet", "Narayan Gopal ka geet sunchu"),
            ("sokh", "chhat ma tarkari ropne"),
            ("herchu", "YouTube ma khana pakaune video"),
        ),
        "other": (
            ("naam", "Asha"),
            ("umer", "27 barsa"),
            ("janmadin", "Kartik 12"),
            ("bhasa", "Nepali, Newari ra English bolchu"),
            ("sahayog", "chhoto ra sidha kura man parcha"),
            ("reminder", "bihana pathaidinu"),
            ("haat", "debre haat chalauchu"),
            ("bolaune naam", "Kanchi"),
        ),
    },
}


@dataclass(frozen=True)
class AreaCase:
    id: str
    style: Style
    predicate: str
    value: str
    area: Area

    @property
    def fact(self) -> FactContent:
        return FactContent(subject="me", predicate=self.predicate, value=self.value)


CASES: tuple[AreaCase, ...] = tuple(
    AreaCase(f"{style}-{area}-{n}", style, predicate, value, area)
    for style, by_area in FACTS.items()
    for area, facts in by_area.items()
    for n, (predicate, value) in enumerate(facts, 1)
)


def batches() -> list[list[AreaCase]]:
    """Each language's facts in a fixed shuffled order, 18 to a batch, so a batch mixes the
    areas the way a person's facts do."""
    out: list[list[AreaCase]] = []
    for style in FACTS:
        mine = [c for c in CASES if c.style == style]
        random.Random(SEED).shuffle(mine)
        out += [mine[i : i + BATCH] for i in range(0, len(mine), BATCH)]
    return out


def oracle(batch: list[AreaCase]) -> Filing:
    listed = [{"n": n, "about": c.predicate, "area": c.area} for n, c in enumerate(batch, 1)]
    return Filing.model_validate({"facts": listed})


async def ask(model: Model, batch: list[AreaCase]) -> Filing:
    """The app's filing agent and prompt on a real model (synthetic facts only, A-15)."""
    run = await filing_agent().run(filing_prompt([c.fact for c in batch]), model=model)
    return run.output


def filed(batch: list[AreaCase], output: Filing) -> list[str | None]:
    """Per fact: the area it was filed under, or None for one the model skipped."""
    areas = filed_areas(output, len(batch))
    return [areas.get(position) for position in range(len(batch))]


def right(batch: list[AreaCase], output: Filing) -> list[bool]:
    """Per fact: filed under its area. A fact the model skipped is not filed, so not right."""
    return [area == case.area for area, case in zip(filed(batch, output), batch, strict=True)]
