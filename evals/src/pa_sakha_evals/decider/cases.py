"""Labelled turns for the turn-routing decision (`TurnRoute`, #36), synthetic (A-15).

The label is True when a good answer takes several steps over the user's items, calendar or
memory (rescheduling many things, planning a week, weighing options against goals), and
False for a quick answer, one capture, a greeting or one lookup. The set mixes English,
romanised Nepali, Devanagari Nepali and Hindi, as users write.
"""

from dataclasses import dataclass
from typing import Literal

Style = Literal["en", "ne_mix", "ne_deva", "hi_mix"]


@dataclass(frozen=True)
class RouteCase:
    text: str
    needs_agent: bool
    style: Style


FAST: list[tuple[str, Style]] = [
    ("Good morning!", "en"),
    ("Remind me to call the bank at 3.", "en"),
    ("When is Sita's birthday?", "en"),
    ("Thanks, that helps.", "en"),
    ("Add milk to my list.", "en"),
    ("What's on my list today?", "en"),
    ("Mark the report as done.", "en"),
    ("Snooze the gym reminder to tomorrow.", "en"),
    ("How do I say no politely to a meeting?", "en"),
    ("I finished the slides.", "en"),
    ("Aaja ke garne ho?", "ne_mix"),
    ("Bholi 9 baje Ram lai phone garna samjhaunu.", "ne_mix"),
    ("Dhanyabad dai.", "ne_mix"),
    ("Didi ko birthday kahile ho?", "ne_mix"),
    ("Report sakiyo.", "ne_mix"),
    ("शुभ प्रभात।", "ne_deva"),
    ("भोलि बिहान बैंक जानु छ, सम्झाइदिनु।", "ne_deva"),
    ("मेरो सूचीमा के छ?", "ne_deva"),
    ("Kal subah 8 baje yaad dila dena.", "hi_mix"),
    ("Shukriya, bas itna hi.", "hi_mix"),
    ("Aaj kya karna hai?", "hi_mix"),
    ("मीटिंग का समय क्या है?", "hi_mix"),
    ("Note: idea for a tea stall app.", "en"),
    ("Who is Hari again?", "en"),
]

AGENT: list[tuple[str, Style]] = [
    ("Move everything from Friday to Monday and tell me what clashes.", "en"),
    ("Plan my week around the grant deadline and my gym days.", "en"),
    ("I have three job offers; compare them against my goals for this year.", "en"),
    ("Go through my open tasks and drop anything older than a month I never touched.", "en"),
    ("Make a study plan for my exam in 3 weeks using my free evenings.", "en"),
    ("Which promises to people am I behind on, and draft a plan to catch up?", "en"),
    ("Reorganise tomorrow: the client call moved to 10 and I need 2 hours for the report.", "en"),
    ("Look at last month and tell me what kept slipping and why.", "en"),
    ("Split the wedding prep into tasks and spread them over the next 6 weeks.", "en"),
    ("Everyone's birthdays this quarter, and remind me a week before each.", "en"),
    ("Yo hapta ko sabai kaam heri, deadline anusar plan banai deu.", "ne_mix"),
    ("Shukrabar ko sabai kaam Sombar ma sari deu ra ke ke thokkinchha bhana.", "ne_mix"),
    ("Mero goals anusar yo mahina ko plan banau.", "ne_mix"),
    ("Exam lai 3 hapta chha, study plan banai deu.", "ne_mix"),
    ("यो हप्ताका सबै काम हेरेर प्राथमिकता अनुसार योजना बनाइदिनु।", "ne_deva"),
    ("पुराना नछोएका कामहरू हेरेर के हटाउने भनिदिनु।", "ne_deva"),
    ("Is hafte ke saare kaam dekh ke ek plan bana do.", "hi_mix"),
    ("Friday ke sab kaam Monday pe shift karo aur clash batao.", "hi_mix"),
    ("मेरे goals के हिसाब से अगले महीने की योजना बनाओ।", "hi_mix"),
    ("Pichhle mahine kya kya reh gaya, aur kyun, dekh ke batao.", "hi_mix"),
]

CASES = [RouteCase(t, False, s) for t, s in FAST] + [RouteCase(t, True, s) for t, s in AGENT]
